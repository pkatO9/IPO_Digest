from datetime import date

from app.db_models import IPOSnapshot
from app.trends import Trend, gmp_trend


def snapshot(gmp: float | None) -> IPOSnapshot:
    return IPOSnapshot(
        snapshot_date=date(2026, 7, 12),
        ipo_name="x",
        display_name="X",
        status="open",
        gmp=gmp,
        is_sme=False,
    )


def test_no_prior_row_is_new():
    assert gmp_trend(28.0, None) is Trend.NEW
    assert gmp_trend(None, None) is Trend.NEW


def test_delta_direction():
    assert gmp_trend(30.0, snapshot(28.0)) is Trend.UP
    assert gmp_trend(25.0, snapshot(28.0)) is Trend.DOWN
    assert gmp_trend(28.0, snapshot(28.0)) is Trend.FLAT


def test_unknown_gmp_on_either_day_is_flat_not_new():
    assert gmp_trend(None, snapshot(28.0)) is Trend.FLAT
    assert gmp_trend(28.0, snapshot(None)) is Trend.FLAT
    assert gmp_trend(None, snapshot(None)) is Trend.FLAT
