"""Build the daily digest: persist today's scrape, compute day-over-day
GMP trends against yesterday's snapshots, and group the currently-active
IPOs by their position in the subscription window."""

import logging
from datetime import date, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.classification import subscription_day_label
from app.models import IPO
from app.nse import fetch_ipo_detail_for
from app.repository import list_weights, normalize_name, snapshots_by_name, upsert_snapshots
from app.schemas import DigestGroup, DigestIPO, DigestResponse
from app.scoring import allotment_odds, pending_criteria, score_ipo
from app.trends import gmp_trend

logger = logging.getLogger(__name__)

# Upcoming IPOs are shown this many days ahead of their open date
UPCOMING_WINDOW_DAYS = 7


def _is_active(label: str) -> bool:
    # Active = inside the subscription window, judged purely by dates so it
    # never disagrees with the label we group by.
    return label.startswith("Day ") or label == "Closing Today"


def _group_sort_key(label: str) -> tuple[int, int]:
    # Day 1, Day 2, ..., Closing Today, Upcoming
    if label.startswith("Day "):
        return (0, int(label.removeprefix("Day ")))
    if label == "Closing Today":
        return (1, 0)
    return (2, 0)


async def _enrich_from_nse(ipo: IPO, nse_ipos: list[dict] | None) -> IPO:
    """Best-effort: attach NSE's official data (RHP link, lead managers,
    registrar, category-wise subscription, fresh/OFS) to an IPO. Returns
    the IPO unchanged if nse_ipos wasn't supplied, no NSE listing matched,
    or the fetch failed — same "missing, not fabricated" rule as everything
    else (see app/nse.py's fetch_ipo_detail_for)."""
    if nse_ipos is None:
        return ipo
    detail = await fetch_ipo_detail_for(ipo.name, nse_ipos)
    if detail is None:
        return ipo
    return ipo.model_copy(
        update={
            "qib_subscription": detail.qib_subscription,
            "nii_subscription": detail.nii_subscription,
            "retail_subscription": detail.retail_subscription,
            "has_fresh_issue": detail.has_fresh_issue,
            "has_offer_for_sale": detail.has_offer_for_sale,
            "lead_managers": detail.lead_managers,
            "registrar": detail.registrar,
            "rhp_url": detail.rhp_url,
            "nse_raw_fields": detail.raw_fields,
        }
    )


async def build_digest(
    session: AsyncSession, ipos: list[IPO], today: date, nse_ipos: list[dict] | None = None
) -> DigestResponse:
    await upsert_snapshots(session, ipos, today)
    prior = await snapshots_by_name(session, today - timedelta(days=1))
    weights = await list_weights(session)

    groups: dict[str, list[DigestIPO]] = {}
    for ipo in ipos:
        prior_row = prior.get(normalize_name(ipo.name))
        trend = gmp_trend(ipo.gmp, prior_row)
        if prior_row is None and ipo.open_date is not None and ipo.open_date < today:
            # Was on the site yesterday but didn't match any prior-day row:
            # either the first-ever scrape, or a name-matching gap to fix.
            logger.warning(
                "no prior-day snapshot for %r (open %s) — possible name-matching gap",
                ipo.name,
                ipo.open_date,
            )
        label = subscription_day_label(ipo.open_date, ipo.close_date, today)
        upcoming_soon = (
            label == "Upcoming"
            and ipo.open_date is not None
            and (ipo.open_date - today).days <= UPCOMING_WINDOW_DAYS
        )
        if not (_is_active(label) or upcoming_soon):
            continue
        # Only enrich IPOs we're actually about to show — no point spending
        # NSE API calls on ones the digest filters out anyway.
        ipo = await _enrich_from_nse(ipo, nse_ipos)
        result = score_ipo(ipo, weights)
        groups.setdefault(label, []).append(
            DigestIPO(
                name=ipo.name,
                status=ipo.status,
                gmp=ipo.gmp,
                gmp_percent=ipo.gmp_percent,
                trend=trend,
                detail_url=ipo.detail_url,
                subscription_times=ipo.subscription_times,
                allotment_odds=allotment_odds(ipo),
                price_band=ipo.price_band,
                lot_size=ipo.lot_size,
                issue_size=ipo.issue_size,
                open_date=ipo.open_date,
                close_date=ipo.close_date,
                listing_date=ipo.listing_date,
                qib_subscription=ipo.qib_subscription,
                nii_subscription=ipo.nii_subscription,
                retail_subscription=ipo.retail_subscription,
                has_fresh_issue=ipo.has_fresh_issue,
                has_offer_for_sale=ipo.has_offer_for_sale,
                lead_managers=ipo.lead_managers,
                registrar=ipo.registrar,
                rhp_url=ipo.rhp_url,
                nse_raw_fields=ipo.nse_raw_fields,
                score=result.score,
                verdict=result.verdict,
                weight_coverage=result.weight_coverage,
                skipped_no_data=result.skipped_no_data,
            )
        )

    def ipo_sort_key(label: str):
        if label == "Upcoming":  # soonest open first
            return lambda i: (i.open_date, i.name)
        return lambda i: i.name

    return DigestResponse(
        date=today,
        groups=[
            DigestGroup(label=label, ipos=sorted(groups[label], key=ipo_sort_key(label)))
            for label in sorted(groups, key=_group_sort_key)
        ],
        pending_criteria=pending_criteria(weights),
    )
