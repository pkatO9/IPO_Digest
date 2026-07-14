from datetime import date

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db_models import IPOSnapshot, ScoringWeight
from app.models import IPO


def normalize_name(name: str) -> str:
    return " ".join(name.split()).lower()


async def upsert_snapshots(session: AsyncSession, ipos: list[IPO], snapshot_date: date) -> None:
    """Insert today's snapshots; re-running on the same day updates in place."""
    if not ipos:
        return
    rows = [
        {
            "snapshot_date": snapshot_date,
            "ipo_name": normalize_name(ipo.name),
            "display_name": ipo.name,
            "status": ipo.status.value,
            "gmp": ipo.gmp,
            "gmp_percent": ipo.gmp_percent,
            "subscription_times": ipo.subscription_times,
            "price_band": ipo.price_band,
            "lot_size": ipo.lot_size,
            "open_date": ipo.open_date,
            "close_date": ipo.close_date,
            "boa_date": ipo.boa_date,
            "listing_date": ipo.listing_date,
            "is_sme": ipo.is_sme,
        }
        for ipo in ipos
    ]
    stmt = insert(IPOSnapshot).values(rows)
    updatable = {
        col: stmt.excluded[col]
        for col in rows[0]
        if col not in ("snapshot_date", "ipo_name")
    }
    stmt = stmt.on_conflict_do_update(
        constraint="uq_ipo_snapshots_date_name",
        set_={**updatable, "scraped_at": func.now()},
    )
    await session.execute(stmt)
    await session.commit()


async def snapshots_by_name(session: AsyncSession, snapshot_date: date) -> dict[str, IPOSnapshot]:
    """All snapshots for a day, keyed by normalized name."""
    result = await session.execute(
        select(IPOSnapshot).where(IPOSnapshot.snapshot_date == snapshot_date)
    )
    return {row.ipo_name: row for row in result.scalars()}


async def list_weights(session: AsyncSession) -> list[ScoringWeight]:
    """All scoring weights, read fresh on every call so UI edits apply
    to the very next scoring run with no restart or cache to invalidate."""
    result = await session.execute(select(ScoringWeight).order_by(ScoringWeight.criterion))
    return list(result.scalars())


async def update_weight(session: AsyncSession, criterion: str, weight: float) -> ScoringWeight | None:
    """Update one criterion's weight in place; returns None if it doesn't exist."""
    row = await session.get(ScoringWeight, criterion)
    if row is None:
        return None
    row.weight = weight
    await session.commit()
    await session.refresh(row)
    return row
