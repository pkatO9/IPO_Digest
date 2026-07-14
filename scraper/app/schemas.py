from datetime import date

from pydantic import BaseModel

from app.models import IPOStatus
from app.scoring import Verdict
from app.trends import Trend


class DigestIPO(BaseModel):
    name: str
    status: IPOStatus
    gmp: float | None
    gmp_percent: float | None
    trend: Trend
    detail_url: str | None
    subscription_times: float | None
    # ~probability of allotment if you apply, from subscription_times; not
    # part of `score` (that's IPO quality, this is "will I get shares")
    allotment_odds: float | None
    price_band: str | None
    lot_size: int | None
    issue_size: str | None
    open_date: date | None
    close_date: date | None
    listing_date: date | None
    # NSE-sourced (app.nse) — None when no NSE listing matched this IPO
    qib_subscription: float | None
    nii_subscription: float | None
    retail_subscription: float | None
    has_fresh_issue: bool | None
    has_offer_for_sale: bool | None
    lead_managers: str | None
    registrar: str | None
    rhp_url: str | None
    # every NSE issueInfo field, cleaned but unparsed, for the dashboard's
    # "raw NSE data" panel — see app/nse.py's docstring on why some fields
    # (financial figures buried in free text) aren't parsed into their own field
    nse_raw_fields: dict[str, str] | None
    # None when no scoring criterion had both a scorer and data for this IPO
    score: float | None
    verdict: Verdict
    weight_coverage: float
    # criteria with a scorer but no data for this specific IPO (e.g. too new for GMP)
    skipped_no_data: list[str]


class DigestGroup(BaseModel):
    label: str
    ipos: list[DigestIPO]


class DigestResponse(BaseModel):
    date: date
    groups: list[DigestGroup]
    # Criteria from the weighting sheet with no automated scorer at all yet
    # (same for every IPO in a run, since it only depends on the weights
    # table, not per-IPO data) — see RESEARCH_ADDENDUM.md for what each needs.
    pending_criteria: list[str]


class WeightOut(BaseModel):
    model_config = {"from_attributes": True}

    criterion: str
    label: str
    weight: float
    has_scorer: bool


class WeightUpdate(BaseModel):
    weight: float
