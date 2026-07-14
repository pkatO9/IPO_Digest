"""Build the daily digest: persist today's scrape, compute day-over-day
GMP trends against yesterday's snapshots, and group the currently-active
IPOs by their position in the subscription window."""

import logging
from datetime import date, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.classification import subscription_day_label
from app.models import IPO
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


async def build_digest(session: AsyncSession, ipos: list[IPO], today: date) -> DigestResponse:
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
