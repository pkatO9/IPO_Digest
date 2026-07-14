"""mark qib_subscription and size_type as having real scorers

Revision ID: 0004
Revises: 0003
Create Date: 2026-07-14

QIB subscription and Size/Type (fresh issue vs. offer-for-sale) now have
real scorers (app/scoring.py, fed by the new NSE integration in app/nse.py).
Weight is deliberately left at 0.0 — has_scorer=True makes them *capable*
of contributing, but the team should decide the actual weight themselves
via /weights/ui rather than have a default picked for them here.
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

scoring_weights = sa.table(
    "scoring_weights",
    sa.column("criterion", sa.Text),
    sa.column("has_scorer", sa.Boolean),
)


def upgrade() -> None:
    op.execute(
        scoring_weights.update()
        .where(scoring_weights.c.criterion.in_(["qib_subscription", "size_type"]))
        .values(has_scorer=True)
    )


def downgrade() -> None:
    op.execute(
        scoring_weights.update()
        .where(scoring_weights.c.criterion.in_(["qib_subscription", "size_type"]))
        .values(has_scorer=False)
    )
