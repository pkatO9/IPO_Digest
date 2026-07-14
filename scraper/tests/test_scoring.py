from app.db_models import ScoringWeight
from app.models import IPO, IPOStatus
from app.scoring import (
    Verdict,
    allotment_odds,
    pending_criteria,
    score_gmp,
    score_ipo,
    score_qib_subscription,
    score_size_type,
)


def weight(criterion: str, label: str, w: float, has_scorer: bool) -> ScoringWeight:
    return ScoringWeight(criterion=criterion, label=label, weight=w, has_scorer=has_scorer)


def ipo(**overrides) -> IPO:
    defaults = dict(name="Test Co", is_sme=False, status=IPOStatus.OPEN)
    return IPO(**{**defaults, **overrides})


WEIGHTS = [
    weight("gmp", "Grey Market Premium", 0.5, True),
    weight("anchor_investors", "Anchor Investors", 0.1, False),
    weight("use_of_funds", "IPO Use of Funds (RHP)", 0.1, False),
    weight("market_conditions", "Market Conditions", 0.0, False),  # zero-weighted
]


class TestScoreGmp:
    def test_none_when_no_data(self):
        assert score_gmp(ipo(gmp_percent=None)) is None

    def test_zero_percent_is_zero_score(self):
        assert score_gmp(ipo(gmp_percent=0.0)) == 0.0

    def test_fifty_percent_is_full_score(self):
        assert score_gmp(ipo(gmp_percent=50.0)) == 100.0

    def test_linear_between(self):
        assert score_gmp(ipo(gmp_percent=25.0)) == 50.0

    def test_negative_gmp_floored_at_zero(self):
        assert score_gmp(ipo(gmp_percent=-6.31)) == 0.0

    def test_above_fifty_capped_at_100(self):
        assert score_gmp(ipo(gmp_percent=119.34)) == 100.0


class TestScoreQibSubscription:
    def test_none_when_no_data(self):
        assert score_qib_subscription(ipo(qib_subscription=None)) is None

    def test_fifty_times_is_full_score(self):
        assert score_qib_subscription(ipo(qib_subscription=50.0)) == 100.0

    def test_linear_between(self):
        assert score_qib_subscription(ipo(qib_subscription=25.0)) == 50.0

    def test_above_fifty_capped_at_100(self):
        assert score_qib_subscription(ipo(qib_subscription=53.6)) == 100.0

    def test_zero_subscription_is_zero_score(self):
        assert score_qib_subscription(ipo(qib_subscription=0.0)) == 0.0


class TestScoreSizeType:
    def test_none_when_no_data(self):
        assert score_size_type(ipo(has_fresh_issue=None, has_offer_for_sale=None)) is None

    def test_pure_fresh_issue_is_full_score(self):
        assert score_size_type(ipo(has_fresh_issue=True, has_offer_for_sale=False)) == 100.0

    def test_pure_ofs_is_zero_score(self):
        assert score_size_type(ipo(has_fresh_issue=False, has_offer_for_sale=True)) == 0.0

    def test_mixed_is_midpoint(self):
        assert score_size_type(ipo(has_fresh_issue=True, has_offer_for_sale=True)) == 50.0

    def test_neither_flag_set_is_none(self):
        assert score_size_type(ipo(has_fresh_issue=False, has_offer_for_sale=False)) is None


class TestAllotmentOdds:
    def test_none_when_no_subscription_data(self):
        assert allotment_odds(ipo(subscription_times=None)) is None

    def test_oversubscribed_gives_fractional_odds(self):
        assert allotment_odds(ipo(subscription_times=4.0)) == 0.25

    def test_undersubscribed_capped_at_one(self):
        assert allotment_odds(ipo(subscription_times=0.5)) == 1.0

    def test_zero_subscription_is_none_not_divide_by_zero(self):
        assert allotment_odds(ipo(subscription_times=0.0)) is None


class TestPendingCriteria:
    def test_lists_unscored_weighted_criteria(self):
        assert pending_criteria(WEIGHTS) == ["Anchor Investors", "IPO Use of Funds (RHP)"]

    def test_zero_weighted_pending_criterion_excluded(self):
        # market_conditions has has_scorer=False but weight 0.0 -> not listed
        assert "Market Conditions" not in pending_criteria(WEIGHTS)


class TestScoreIpo:
    def test_scores_from_gmp_only(self):
        result = score_ipo(ipo(gmp_percent=50.0), WEIGHTS)
        assert result.score == 100.0
        assert result.verdict is Verdict.STRONG_APPLY
        assert result.weight_coverage == 1.0  # gmp is the only has_scorer criterion
        assert [c.criterion for c in result.contributions] == ["gmp"]
        assert result.pending_criteria == ["Anchor Investors", "IPO Use of Funds (RHP)"]
        assert result.skipped_no_data == []

    def test_unscored_when_no_criterion_has_data(self):
        result = score_ipo(ipo(gmp_percent=None), WEIGHTS)
        assert result.score is None
        assert result.verdict is Verdict.UNSCORED
        assert result.weight_coverage == 0.0
        assert result.skipped_no_data == ["Grey Market Premium"]

    def test_verdict_thresholds(self):
        assert score_ipo(ipo(gmp_percent=40.0), WEIGHTS).verdict is Verdict.STRONG_APPLY  # 80
        assert score_ipo(ipo(gmp_percent=30.0), WEIGHTS).verdict is Verdict.APPLY  # 60
        assert score_ipo(ipo(gmp_percent=17.5), WEIGHTS).verdict is Verdict.WATCH  # 35
        assert score_ipo(ipo(gmp_percent=5.0), WEIGHTS).verdict is Verdict.AVOID  # 10

    def test_zero_weight_criterion_never_contributes(self):
        # even if a scorer existed for market_conditions, weight 0 means it can't move the score
        result = score_ipo(ipo(gmp_percent=50.0), WEIGHTS)
        assert all(c.criterion != "market_conditions" for c in result.contributions)
