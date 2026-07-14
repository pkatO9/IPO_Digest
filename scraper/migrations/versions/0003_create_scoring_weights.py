"""create scoring_weights, seeded from the group's weighting sheet

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-13

Weights are copied as-is from IPO Main Research Point.xlsx. They don't sum
to 1.0 (the sheet's raw weights sum to 1.10) — that's fine, scoring divides
by the sum of weights that actually had data that day, so the numbers only
need to be *relative* to each other, not a fixed budget.

Only `gmp` ships with a real scorer today (has_scorer=True); every other
row is copied over from the sheet for visibility/future wiring but is
excluded from the computed score until its data source (NSE, RHP, analyst
sites, ...) is built — see RESEARCH_ADDENDUM.md for what each one needs.
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

scoring_weights = sa.table(
    "scoring_weights",
    sa.column("criterion", sa.Text),
    sa.column("label", sa.Text),
    sa.column("weight", sa.Float),
    sa.column("has_scorer", sa.Boolean),
)

# (criterion, label, weight, has_scorer)
SEED_ROWS = [
    ("gmp", "Grey Market Premium", 0.5, True),
    ("anchor_investors", "Anchor Investors", 0.1, False),
    ("use_of_funds", "IPO Use of Funds (RHP)", 0.1, False),
    ("promoter_governance", "Promoter & Governance", 0.1, False),
    ("media_broker_research", "Media, Broker & Independent Research", 0.1, False),
    ("valuation_vs_peers", "Valuation vs Peers", 0.05, False),
    ("business_quality", "Business Quality", 0.05, False),
    ("financial_growth", "Financial Growth", 0.05, False),
    ("industry_outlook", "Industry Outlook", 0.05, False),
    # Blank/non-numeric weight on the original sheet — kept at 0 so they
    # never silently contribute; see class docstring in db_models.py.
    ("size_type", "Size / Type (SME vs Mainboard)", 0.0, False),
    ("qib_subscription", "QIB Subscription", 0.0, False),
    # Sheet described this as a compound flag ("GMP 50%+ AND NII low AND ..."),
    # not a linear weight — kept at 0 pending a decision on how it should
    # affect the score (see PLAN.md open questions).
    ("subscription_pattern", "Retail/HNI/QIB Subscription Pattern", 0.0, False),
    # Sheet marked this "Outlook" rather than a number — reads as a
    # multiplier on the final score, not another additive weight; kept
    # at 0 until that's implemented and a data source is wired up.
    ("market_conditions", "Market Conditions (Nifty/VIX/FII flows)", 0.0, False),
]


def upgrade() -> None:
    op.create_table(
        "scoring_weights",
        sa.Column("criterion", sa.Text(), primary_key=True),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("has_scorer", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.bulk_insert(scoring_weights, [
        {"criterion": c, "label": label, "weight": w, "has_scorer": s}
        for c, label, w, s in SEED_ROWS
    ])


def downgrade() -> None:
    op.drop_table("scoring_weights")
