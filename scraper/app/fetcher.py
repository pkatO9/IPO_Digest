"""Fetch the live-GMP report from investorgain.

The public page (investorgain.com/report/live-ipo-gmp/331/) is a Next.js
app that loads its table from this JSON endpoint, so we call the endpoint
directly. Fetching and parsing are separate functions so the parser is
unit-testable without network access.
"""

import asyncio
import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.models import IPO
from app.parser import ScraperParseError, parse_report
from app.repository import normalize_name

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")

REPORT_ID = 331  # "IPO GMP Live" report
DATA_URL = (
    "https://webnodejs.investorgain.com/cloud/v2/report/data-read/"
    "{report_id}/1/{month}/{year}/0/0/all"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.investorgain.com/report/live-ipo-gmp/331/",
    "Origin": "https://www.investorgain.com",
}

TIMEOUT = httpx.Timeout(15.0)


def today_ist() -> date:
    return datetime.now(IST).date()


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type(httpx.HTTPError),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)
async def fetch_report(today: date) -> dict:
    """Fetch the raw report JSON for the month containing `today`."""
    url = DATA_URL.format(report_id=REPORT_ID, month=today.month, year=today.year)
    async with httpx.AsyncClient(headers=HEADERS, timeout=TIMEOUT) as client:
        response = await client.get(url, params={"search": ""})
        response.raise_for_status()
        return response.json()


def _first_of_next_month(d: date) -> date:
    return (d.replace(day=1) + timedelta(days=32)).replace(day=1)


def merge_ipos(primary: list[IPO], extra: list[IPO]) -> list[IPO]:
    """Combine two report parses, dropping extra rows whose (normalized)
    name already appears in the primary report."""
    seen = {normalize_name(ipo.name) for ipo in primary}
    return primary + [ipo for ipo in extra if normalize_name(ipo.name) not in seen]


async def scrape_ipos(today: date | None = None, include_sme: bool = False) -> list[IPO]:
    """Fetch and parse the report; mainboard IPOs only unless include_sme.

    The report endpoint is month-scoped, so near a month boundary IPOs
    opening early next month only appear in next month's report — fetch
    both and merge. Only the current month is load-bearing: a missing or
    empty next-month report degrades to a warning, never a failure.
    """
    today = today or today_ist()
    current, following = await asyncio.gather(
        fetch_report(today),
        fetch_report(_first_of_next_month(today)),
        return_exceptions=True,
    )
    if isinstance(current, BaseException):
        raise current
    ipos = parse_report(current, today=today)

    if isinstance(following, BaseException):
        logger.warning("next-month report fetch failed, skipping: %s", following)
    else:
        try:
            ipos = merge_ipos(ipos, parse_report(following, today=today, allow_empty=True))
        except ScraperParseError as exc:
            logger.warning("next-month report unparseable, skipping: %s", exc)

    if not include_sme:
        ipos = [ipo for ipo in ipos if not ipo.is_sme]
    logger.info("scraped %d IPOs (include_sme=%s)", len(ipos), include_sme)
    return ipos
