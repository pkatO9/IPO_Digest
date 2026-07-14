from datetime import date
from enum import Enum

from pydantic import BaseModel


class IPOStatus(str, Enum):
    UPCOMING = "upcoming"
    OPEN = "open"
    CLOSING_TODAY = "closing_today"
    CLOSED = "closed"


class IPO(BaseModel):
    name: str
    is_sme: bool
    status: IPOStatus
    price_band: str | None = None
    # Grey market premium in rupees. None when the site reports "--"
    # (no grey-market activity) — deliberately distinct from a real 0.
    gmp: float | None = None
    # GMP as % of cap price (estimated listing gain) — comparable across
    # price bands, unlike the rupee value; used for scoring.
    # None whenever gmp is None.
    gmp_percent: float | None = None
    # IPO detail page on investorgain (GMP history, RHP link, subscription)
    detail_url: str | None = None
    subscription_times: float | None = None
    lot_size: int | None = None
    open_date: date | None = None
    close_date: date | None = None
    boa_date: date | None = None
    listing_date: date | None = None
    issue_size: str | None = None

    # NSE-sourced enrichment (app.nse) — populated at digest time, not
    # persisted to ipo_snapshots (see app/digest.py). None means "no NSE
    # data for this IPO yet", same as any other not-yet-fetched field.
    qib_subscription: float | None = None
    nii_subscription: float | None = None
    retail_subscription: float | None = None
    has_fresh_issue: bool | None = None
    has_offer_for_sale: bool | None = None
    lead_managers: str | None = None
    registrar: str | None = None
    rhp_url: str | None = None
    nse_raw_fields: dict[str, str] | None = None


class NSEIpoDetail(BaseModel):
    """Parsed output of app.nse.parse_ipo_detail — see that module for the
    fetch/parse logic and why several fields stay as free text."""

    symbol: str
    issue_size_text: str | None = None
    has_fresh_issue: bool = False
    has_offer_for_sale: bool = False
    lead_managers: str | None = None
    registrar: str | None = None
    rhp_url: str | None = None
    qib_subscription: float | None = None
    nii_subscription: float | None = None
    retail_subscription: float | None = None
    raw_fields: dict[str, str] = {}
