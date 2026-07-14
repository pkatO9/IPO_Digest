"""Weighted apply/avoid scoring, built from the group's own weighting sheet
(see PLAN.md / RESEARCH_ADDENDUM.md in the repo root for the full context).

Only criteria with both a registered scorer (SCORERS) and real data for a
given IPO contribute to its score. Everything else on the original sheet
(anchor investors, RHP use-of-funds, promoter/governance, analyst opinion,
...) is kept in the `scoring_weights` table for visibility and future
wiring, but is never silently scored as 0 — a criterion with no data source
is excluded from the weighted average entirely, not counted against the IPO.

Weights don't need to sum to 1.0 or 100: the score is a weighted average
over whatever criteria actually had data, so the total just needs each
weight to be *relative* to the others.
"""

from dataclasses import dataclass, field
from enum import Enum

from app.db_models import ScoringWeight
from app.models import IPO


class Verdict(str, Enum):
    STRONG_APPLY = "strong_apply"
    APPLY = "apply"
    WATCH = "watch"
    AVOID = "avoid"
    UNSCORED = "unscored"  # no criterion had both a scorer and data for this IPO


def score_gmp(ipo: IPO) -> float | None:
    """0-100 from GMP%, not the raw rupee value — percent is what's
    comparable across IPOs at different price bands. Linear from 0% -> 0
    to 50% -> 100 (the sheet's own language calls 50%+ "exceptionally
    strong"), floored at 0 so a negative GMP doesn't go negative, capped
    at 100 rather than rewarding runaway premiums further.

    This threshold (50% -> full marks) is an arbitrary but documented
    starting point — tune it from the /weights UI's "Adjust scoring
    logic" note, or just edit this function, once you've seen a season
    of real IPOs and have a feel for what GMP% actually predicts.
    """
    if ipo.gmp_percent is None:
        return None
    return max(0.0, min(100.0, (ipo.gmp_percent / 50.0) * 100.0))


def score_qib_subscription(ipo: IPO) -> float | None:
    """0-100 from the QIB (institutional) subscription multiple — same
    linear-to-a-cap shape as score_gmp, since institutional demand is the
    sheet's own "extensive due diligence" proxy (see PLAN.md §2, row 6).
    50x+ -> full marks is an arbitrary starting cap, same caveat as GMP's.
    """
    if ipo.qib_subscription is None:
        return None
    return max(0.0, min(100.0, (ipo.qib_subscription / 50.0) * 100.0))


def score_size_type(ipo: IPO) -> float | None:
    """Coarse 0/50/100 from whether the issue is fresh capital, a pure
    sell-down (offer-for-sale), or a mix — fresh issue means the money goes
    into the company, OFS means existing holders are cashing out, which the
    sheet's Promoter & Governance row flags as worth scrutiny on its own.

    This is deliberately coarse (no exact split %) because NSE's Issue Size
    field is free text with no reliable numeric structure across IPOs — see
    app/nse.py's docstring. Treat this as a rough signal, not a precise one.
    """
    if ipo.has_fresh_issue is None and ipo.has_offer_for_sale is None:
        return None
    if ipo.has_fresh_issue and ipo.has_offer_for_sale:
        return 50.0
    if ipo.has_fresh_issue:
        return 100.0
    if ipo.has_offer_for_sale:
        return 0.0
    return None


# criterion -> fn(IPO) -> score 0-100, or None if this specific IPO lacks
# the data that criterion needs. Add an entry here + has_scorer=True on the
# matching scoring_weights row (via a migration) as new sources get wired up.
SCORERS: dict[str, callable] = {
    "gmp": score_gmp,
    "qib_subscription": score_qib_subscription,
    "size_type": score_size_type,
}


def allotment_odds(ipo: IPO) -> float | None:
    """~Probability of actual allotment if you apply, given the subscription
    multiple (odds fall as oversubscription rises). Informational only —
    deliberately not part of the weighted score, since it answers "will I
    get shares", not "is this IPO good"."""
    if not ipo.subscription_times or ipo.subscription_times <= 0:
        return None
    return round(min(1.0, 1.0 / ipo.subscription_times), 3)


@dataclass
class CriterionScore:
    criterion: str
    label: str
    weight: float
    score: float  # 0-100


@dataclass
class ScoreResult:
    score: float | None  # 0-100 weighted average; None if nothing was scorable
    verdict: Verdict
    weight_coverage: float  # fraction of has_scorer weight actually used, 0-1
    contributions: list[CriterionScore] = field(default_factory=list)
    # has_scorer=False on the weights table: not automated yet at all
    pending_criteria: list[str] = field(default_factory=list)
    # has_scorer=True but this particular IPO had no data (e.g. too new for GMP)
    skipped_no_data: list[str] = field(default_factory=list)


def _verdict_from_score(score: float) -> Verdict:
    # Arbitrary starting thresholds, same spirit as score_gmp's 50% cap —
    # revisit once real IPOs give a feel for what these numbers should be.
    if score >= 70:
        return Verdict.STRONG_APPLY
    if score >= 50:
        return Verdict.APPLY
    if score >= 30:
        return Verdict.WATCH
    return Verdict.AVOID


def pending_criteria(weights: list[ScoringWeight]) -> list[str]:
    """Labels of weighted criteria with no registered scorer at all yet —
    same for every IPO in a run, since it only depends on the weights
    table, not per-IPO data."""
    return [w.label for w in weights if w.weight > 0 and (not w.has_scorer or w.criterion not in SCORERS)]


def score_ipo(ipo: IPO, weights: list[ScoringWeight]) -> ScoreResult:
    contributions: list[CriterionScore] = []
    pending: list[str] = pending_criteria(weights)
    skipped: list[str] = []

    for w in weights:
        if w.weight <= 0:
            continue  # zero-weighted criteria never contribute either way
        if not w.has_scorer or w.criterion not in SCORERS:
            continue  # already captured in `pending` above
        value = SCORERS[w.criterion](ipo)
        if value is None:
            skipped.append(w.label)
            continue
        contributions.append(
            CriterionScore(criterion=w.criterion, label=w.label, weight=w.weight, score=value)
        )

    if not contributions:
        return ScoreResult(
            score=None,
            verdict=Verdict.UNSCORED,
            weight_coverage=0.0,
            pending_criteria=pending,
            skipped_no_data=skipped,
        )

    total_scorable_weight = sum(w.weight for w in weights if w.has_scorer and w.weight > 0)
    used_weight = sum(c.weight for c in contributions)
    weighted_sum = sum(c.weight * c.score for c in contributions)
    score = weighted_sum / used_weight

    return ScoreResult(
        score=round(score, 1),
        verdict=_verdict_from_score(score),
        weight_coverage=round(used_weight / total_scorable_weight, 2) if total_scorable_weight > 0 else 0.0,
        contributions=contributions,
        pending_criteria=pending,
        skipped_no_data=skipped,
    )
