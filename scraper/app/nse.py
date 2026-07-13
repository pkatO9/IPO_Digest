"""Fetch official IPO data straight from NSE — calendar, category-wise
subscription, issue structure (fresh issue vs. offer-for-sale), lead
managers/registrar, and the Red Herring Prospectus link.

This complements investorgain (GMP, day-over-day trend) with data NSE
publishes itself and investorgain doesn't carry: the RHP link, official
lead managers/registrar, and (when bidding is live) a category-wise
QIB/NII/Retail breakdown more granular than investorgain's single multiple.

NSE's site occasionally gates its /api/* endpoints on a session cookie;
visiting the homepage once per client picks one up even from a non-200
response (matches the pattern used by the `nse-bse-api` npm package a
teammate found in earlier research). In testing this environment often
doesn't even need it, but it's cheap insurance.

The `issueInfo` payload is a list of free-text (title, value) pairs whose
wording varies a lot between IPOs ("Fresh Issue... and Offer for Sale...",
or just one of the two, or neither) — rather than force a fragile regex
into an exact rupee figure, this keeps the field as cleaned text
(`raw_fields`, for the dashboard to show verbatim) and only derives the two
things that are safe to parse reliably: whether "Fresh Issue" and/or
"Offer for Sale" appear in it at all.
"""

import logging
import re
import warnings

import httpx
from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.models import NSEIpoDetail

logger = logging.getLogger(__name__)

# issueInfo values are sometimes plain URL strings (the RHP link, etc.) fed
# through BeautifulSoup just to reuse one cleaning path with the <a> tag
# values — expected, not a mistake, so silence bs4's "did you mean to fetch
# this URL" warning for it.
warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

BASE = "https://www.nseindia.com"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}
TIMEOUT = httpx.Timeout(15.0)


class NSEFetchError(Exception):
    """The NSE API didn't return the shape we expect. Same "fail loud, don't
    fabricate" rule as app.parser.ScraperParseError — raised instead of
    silently returning nothing."""


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(headers=HEADERS, timeout=TIMEOUT, follow_redirects=True)


async def _warm_up(client: httpx.AsyncClient) -> None:
    try:
        await client.get(BASE)
    except httpx.HTTPError:
        pass  # best-effort cookie warm-up; not fatal if NSE doesn't require it


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type(httpx.HTTPError),
    reraise=True,
)
async def fetch_current_ipos() -> list[dict]:
    """companyName/symbol/series/status for every mainboard+SME IPO NSE
    currently lists as active — used to match investorgain's IPOs to an
    NSE symbol+series (needed for fetch_ipo_detail)."""
    async with _client() as client:
        await _warm_up(client)
        response = await client.get(f"{BASE}/api/ipo-current-issue")
        response.raise_for_status()
        data = response.json()
    if not isinstance(data, list):
        raise NSEFetchError(f"unexpected ipo-current-issue response shape: {type(data)}")
    return data


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type(httpx.HTTPError),
    reraise=True,
)
async def fetch_ipo_detail_raw(symbol: str, series: str) -> dict:
    async with _client() as client:
        await _warm_up(client)
        response = await client.get(f"{BASE}/api/ipo-detail", params={"symbol": symbol, "series": series})
        response.raise_for_status()
        data = response.json()
    if not isinstance(data, dict) or "issueInfo" not in data:
        raise NSEFetchError(f"unexpected ipo-detail response shape for {symbol}: {type(data)}")
    return data


def _clean(html_or_text: str) -> str:
    text = BeautifulSoup(str(html_or_text), "html.parser").get_text(" ", strip=True)
    # NSE wraps some values in literal double quotes as part of the string
    # itself (not JSON quoting — confirmed by inspecting raw responses),
    # e.g. `"Kotak Mahindra Capital Company Limited, ..."` — strip one
    # matching pair, not just any quote character in the text.
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        text = text[1:-1].strip()
    return text


def _extract_link(html_or_text: str) -> str | None:
    """Some issueInfo values are a plain URL string (e.g. the RHP link),
    others are an <a href=...> tag (e.g. the e-form link) — handle both."""
    soup = BeautifulSoup(str(html_or_text), "html.parser")
    link = soup.find("a")
    if link and link.get("href"):
        return link["href"]
    text = _clean(html_or_text)
    return text if text.startswith("http") else None


# category strings as they appear in bidDetails for mainboard (EQ) IPOs.
# SME-series responses use a different shape entirely (no noOfTime field at
# all) — these categories simply won't match there, which is intentional:
# see the module docstring's "fail loud, don't fabricate" note.
_QIB_CATEGORY = "Qualified Institutional Buyers(QIBs)"
_NII_CATEGORY = "Non Institutional Investors"
_RETAIL_CATEGORY = "Retail Individual Investors(RIIs)"


def _category_multiple(bid_details: list[dict], category: str) -> float | None:
    row = next((b for b in bid_details if b.get("category") == category), None)
    if row is None:
        return None
    raw = row.get("noOfTime")
    if raw in (None, ""):
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def parse_ipo_detail(symbol: str, data: dict) -> NSEIpoDetail:
    raw_fields: dict[str, str] = {}
    rhp_url: str | None = None
    lead_managers: str | None = None
    registrar: str | None = None
    issue_size_text: str | None = None

    for item in data.get("issueInfo", {}).get("dataList", []):
        title = item.get("title")
        value = item.get("value")
        if not title or value in (None, ""):
            continue
        cleaned = _clean(value)
        if not cleaned:
            continue
        raw_fields[title] = cleaned
        if title == "Red Herring Prospectus":
            rhp_url = _extract_link(value)
        elif title == "Book Running Lead Managers":
            lead_managers = cleaned
        elif title == "Name of the Registrar":
            registrar = cleaned
        elif title == "Issue Size":
            issue_size_text = cleaned

    bid_details = data.get("bidDetails", [])
    if not isinstance(bid_details, list):
        bid_details = []

    return NSEIpoDetail(
        symbol=symbol,
        issue_size_text=issue_size_text,
        has_fresh_issue=bool(issue_size_text and re.search(r"fresh issue", issue_size_text, re.I)),
        has_offer_for_sale=bool(issue_size_text and re.search(r"offer for sale", issue_size_text, re.I)),
        lead_managers=lead_managers,
        registrar=registrar,
        rhp_url=rhp_url,
        qib_subscription=_category_multiple(bid_details, _QIB_CATEGORY),
        nii_subscription=_category_multiple(bid_details, _NII_CATEGORY),
        retail_subscription=_category_multiple(bid_details, _RETAIL_CATEGORY),
        raw_fields=raw_fields,
    )


def _normalize_company_name(name: str) -> str:
    name = re.sub(r"\b(limited|ltd\.?)\b", "", name, flags=re.IGNORECASE)
    return " ".join(name.split()).lower()


def match_symbol(ipo_name: str, nse_ipos: list[dict]) -> tuple[str, str] | None:
    """Best-effort match from an investorgain display name to an NSE
    (symbol, series) pair, by normalized company name. Returns None rather
    than guessing when nothing matches closely enough — a wrong match would
    silently attach one company's data to another."""
    target = _normalize_company_name(ipo_name)
    for row in nse_ipos:
        company = row.get("companyName", "")
        if _normalize_company_name(company) == target:
            return row.get("symbol"), row.get("series", "EQ")
    return None


async def fetch_ipo_detail_for(ipo_name: str, nse_ipos: list[dict]) -> NSEIpoDetail | None:
    """None means "no NSE data for this IPO" (not listed there yet, name
    didn't match, or the fetch failed) — callers should treat that the same
    as any other missing data source, not as an error."""
    match = match_symbol(ipo_name, nse_ipos)
    if match is None:
        return None
    symbol, series = match
    try:
        raw = await fetch_ipo_detail_raw(symbol, series)
    except (httpx.HTTPError, NSEFetchError) as exc:
        logger.warning("NSE ipo-detail fetch failed for %r (%s/%s): %s", ipo_name, symbol, series, exc)
        return None
    return parse_ipo_detail(symbol, raw)
