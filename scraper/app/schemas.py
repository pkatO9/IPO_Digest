from datetime import date

from pydantic import BaseModel

from app.models import IPOStatus
from app.trends import Trend


class DigestIPO(BaseModel):
    name: str
    status: IPOStatus
    gmp: float | None
    gmp_percent: float | None
    trend: Trend
    detail_url: str | None
    subscription_times: float | None
    price_band: str | None
    lot_size: int | None
    issue_size: str | None
    open_date: date | None
    close_date: date | None
    listing_date: date | None


class DigestGroup(BaseModel):
    label: str
    ipos: list[DigestIPO]


class DigestResponse(BaseModel):
    date: date
    groups: list[DigestGroup]
