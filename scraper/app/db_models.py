from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class IPOSnapshot(Base):
    """One row per IPO per calendar day scraped."""

    __tablename__ = "ipo_snapshots"
    __table_args__ = (
        UniqueConstraint("snapshot_date", "ipo_name", name="uq_ipo_snapshots_date_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    # Normalized (trimmed, lowercased, whitespace-collapsed) for day-over-day matching
    ipo_name: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    # Float, not int: real GMP values include decimals (e.g. 49.5)
    gmp: Mapped[float | None] = mapped_column(Float, nullable=True)
    gmp_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    subscription_times: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_band: Mapped[str | None] = mapped_column(Text, nullable=True)
    lot_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    open_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    close_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    boa_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    listing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_sme: Mapped[bool] = mapped_column(Boolean, nullable=False)
    scraped_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ScoringWeight(Base):
    """One row per scoring criterion from the group's weighting sheet.

    `weight` is read fresh from the DB on every scoring call (see
    app/scoring.py) so edits made through the /weights UI take effect on
    the next digest run with no restart. Weights don't need to sum to any
    particular total — scoring divides by the sum of weights that actually
    had data that day, so the numbers are relative to each other, not a
    fixed 1.0 or 100% budget.
    """

    __tablename__ = "scoring_weights"

    criterion: Mapped[str] = mapped_column(Text, primary_key=True)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    weight: Mapped[float] = mapped_column(Float, nullable=False)
    # Criteria on the original sheet with no automated data source yet
    # (RHP use-of-funds, promoter/governance, analyst opinion, ...) stay
    # configurable here for when that source gets wired up, but are
    # excluded from scoring until then — never silently scored as 0.
    has_scorer: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
