"""Parse investorgain's live-GMP report payload into typed IPO objects.

The report endpoint returns JSON where each row is a dict of column name to
value; several values are small HTML fragments (the Name cell carries the
IPO link plus SME/status badges, the GMP cell wraps the premium in <b>).
BeautifulSoup extracts text from those fragments.

Rows carry both display dates without a year ("16-Jul") and, usually,
ISO sort dates ("~Srt_Open": "2026-07-16"). ISO dates are preferred; the
display form is a fallback with year inference around the Dec/Jan boundary.
"""

import re
from datetime import date

from bs4 import BeautifulSoup

from app.classification import status_from_dates
from app.models import IPO, IPOStatus


class ScraperParseError(Exception):
    """The page/payload structure does not match expectations.

    Raised instead of returning an empty list so that "the site changed
    its format" is distinguishable from "there is genuinely no data".
    """


# Columns every row must carry; a miss means the report format changed.
EXPECTED_COLUMNS = frozenset({"Name", "GMP", "Sub", "Open", "Close"})

STATUS_BADGES = {
    "U": IPOStatus.UPCOMING,
    "O": IPOStatus.OPEN,
    "CT": IPOStatus.CLOSING_TODAY,
    "C": IPOStatus.CLOSED,
}

_MISSING_VALUES = {"", "-", "--"}

_MONTHS = {
    abbr: i
    for i, abbr in enumerate(
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        start=1,
    )
}


def _text(html: str) -> str:
    return BeautifulSoup(html, "html.parser").get_text(" ", strip=True)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    text = _text(str(value)).strip()
    return None if text in _MISSING_VALUES else text


def _parse_name(row: dict) -> tuple[str, bool, IPOStatus | None]:
    """Extract (name, is_sme, badge status) from the Name cell."""
    cell = BeautifulSoup(str(row.get("Name", "")), "html.parser")
    link = cell.find("a")
    name = (link.get_text(strip=True) if link else None) or row.get("~ipo_name")
    if not name:
        raise ScraperParseError(f"row has no parseable IPO name: {row.get('Name')!r}")

    badges = [b.get_text(strip=True) for b in cell.find_all("span", class_="badge")]

    category = row.get("~IPO_Category")
    if category:
        is_sme = category.upper() == "SME"
    else:
        is_sme = any("SME" in b.upper() for b in badges)

    badge_status = next(
        (STATUS_BADGES[b] for b in badges if b in STATUS_BADGES), None
    )
    return name, is_sme, badge_status


_GMP_PERCENT_RE = re.compile(r"\(\s*(-?[\d,]+(?:\.\d+)?)\s*%\s*\)")


def _parse_gmp(row: dict) -> tuple[float | None, float | None]:
    """GMP cell looks like '&#8377;<b>28</b> (13.08%)...'; '--' means no data.

    Returns (rupee_value, percent). The percentage is what's comparable
    across IPOs at different price bands (a flat rupee GMP means very
    different things on a ₹200 stock vs. a ₹2,000 one) — the site always
    renders a percentage, even a fake "(0.00%)" when the rupee GMP itself
    is "--", so percent is only trusted when the rupee value parses to a
    real number.
    """
    raw_cell = str(row.get("GMP", ""))
    cell = BeautifulSoup(raw_cell, "html.parser")
    bold = cell.find("b")
    raw = bold.get_text(strip=True) if bold else _text(raw_cell)
    if raw in _MISSING_VALUES:
        return None, None
    try:
        value = float(raw.replace(",", ""))
    except ValueError as exc:
        raise ScraperParseError(f"unparseable GMP value: {raw!r}") from exc

    match = _GMP_PERCENT_RE.search(_text(raw_cell))
    percent = float(match.group(1).replace(",", "")) if match else None
    return value, percent


def _parse_subscription(row: dict) -> float | None:
    raw = _clean(row.get("Sub"))
    if raw is None:
        return None
    match = re.fullmatch(r"([\d,]+(?:\.\d+)?)x?", raw)
    if not match:
        raise ScraperParseError(f"unparseable subscription value: {raw!r}")
    return float(match.group(1).replace(",", ""))


def parse_display_date(raw: str, today: date) -> date:
    """Parse a day-month string like '16-Jul' that omits the year.

    Picks the candidate year (last, current, or next) whose date lands
    closest to `today`, which handles the December/January boundary in
    both directions.
    """
    match = re.fullmatch(r"(\d{1,2})-([A-Za-z]{3})", raw.strip())
    month = _MONTHS.get(match.group(2).title()) if match else None
    if month is None:
        raise ScraperParseError(f"unparseable date: {raw!r}")
    day = int(match.group(1))

    candidates = []
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            candidates.append(date(year, month, day))
        except ValueError:
            continue  # e.g. 29-Feb in a non-leap year
    if not candidates:
        raise ScraperParseError(f"date {raw!r} not valid in any nearby year")
    return min(candidates, key=lambda d: abs(d - today))


def _parse_date(row: dict, display_key: str, iso_key: str, today: date) -> date | None:
    iso = _clean(row.get(iso_key))
    if iso:
        try:
            return date.fromisoformat(iso)
        except ValueError:
            pass  # fall back to the display column
    display = _clean(row.get(display_key))
    if display is None:
        return None
    # Cells may append a GMP annotation after the date, e.g.
    # '9-Jul<br><small><b>GMP: 24</b></small>' -> "9-Jul GMP: 24"
    return parse_display_date(display.split()[0], today)


def _parse_lot_size(row: dict) -> int | None:
    raw = _clean(row.get("Lot"))
    if raw is None:
        return None
    try:
        return int(raw.replace(",", ""))
    except ValueError as exc:
        raise ScraperParseError(f"unparseable lot size: {raw!r}") from exc


def _price_band(row: dict) -> str | None:
    # The column header embeds the rupee sign: "Price (₹)"
    key = next((k for k in row if k.startswith("Price")), None)
    return _clean(row.get(key)) if key else None


def _parse_row(row: dict, today: date) -> IPO:
    name, is_sme, badge_status = _parse_name(row)
    open_date = _parse_date(row, "Open", "~Srt_Open", today)
    close_date = _parse_date(row, "Close", "~Srt_Close", today)
    status = badge_status or status_from_dates(open_date, close_date, today)
    gmp, gmp_percent = _parse_gmp(row)
    return IPO(
        name=name,
        is_sme=is_sme,
        status=status,
        price_band=_price_band(row),
        gmp=gmp,
        gmp_percent=gmp_percent,
        subscription_times=_parse_subscription(row),
        lot_size=_parse_lot_size(row),
        open_date=open_date,
        close_date=close_date,
        boa_date=_parse_date(row, "BoA Dt", "~Srt_BoA_Dt", today),
        # the feed really does spell this sort key "~Str_", unlike the others
        listing_date=_parse_date(row, "Listing", "~Str_Listing", today),
        issue_size=_clean(row.get("IPO Size")),
    )


def parse_report(data: dict, today: date, allow_empty: bool = False) -> list[IPO]:
    """Parse the full data-read payload into IPO objects (SME included).

    allow_empty is for reports that may legitimately have no data yet
    (e.g. next month's): error responses and zero rows return [] instead
    of raising. The current month's report should never use it.
    """
    if not isinstance(data, dict) or data.get("msg") != 1:
        if allow_empty:
            return []
        raise ScraperParseError(
            f"unexpected API response (msg={data.get('msg') if isinstance(data, dict) else data!r})"
        )
    rows = data.get("reportTableData")
    if not isinstance(rows, list) or not rows:
        if allow_empty:
            return []
        raise ScraperParseError("report contains zero rows — site format may have changed")

    missing = EXPECTED_COLUMNS - rows[0].keys()
    if missing:
        raise ScraperParseError(f"expected columns missing from report: {sorted(missing)}")

    return [_parse_row(row, today) for row in rows]
