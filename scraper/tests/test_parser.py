import copy
from datetime import date

import pytest

from app.models import IPO, IPOStatus
from app.parser import ScraperParseError, parse_display_date, parse_report
from tests.conftest import FROZEN_TODAY


def by_name(ipos: list[IPO], name: str) -> IPO:
    return next(ipo for ipo in ipos if ipo.name == name)


def test_row_count(report_data):
    ipos = parse_report(report_data, today=FROZEN_TODAY)
    assert len(ipos) == 30


def test_upcoming_sme_row_fields(report_data):
    ipo = by_name(parse_report(report_data, today=FROZEN_TODAY), "Sotefin Bharat")
    assert ipo.is_sme is True
    assert ipo.status is IPOStatus.UPCOMING
    assert ipo.gmp is None  # site shows "--", must not become 0
    assert ipo.gmp_percent is None  # no GMP -> no percent, even though feed says "0.00"
    assert ipo.subscription_times is None  # site shows "-"
    assert ipo.detail_url == "https://www.investorgain.com/gmp/sotefin-bharat-ipo/2088/"
    assert ipo.price_band == "187"
    assert ipo.lot_size == 600
    assert ipo.issue_size == "₹89.76 Cr"
    assert ipo.open_date == date(2026, 7, 16)
    assert ipo.close_date == date(2026, 7, 20)
    assert ipo.boa_date == date(2026, 7, 21)
    assert ipo.listing_date == date(2026, 7, 23)


def test_mainboard_closing_today_row_fields(report_data):
    ipo = by_name(parse_report(report_data, today=FROZEN_TODAY), "Laser Power & Infra")
    assert ipo.is_sme is False
    assert ipo.status is IPOStatus.CLOSING_TODAY
    assert ipo.gmp == 28.0
    assert ipo.gmp_percent == 13.08
    assert ipo.subscription_times == 2.96
    assert ipo.open_date == date(2026, 7, 9)
    assert ipo.close_date == date(2026, 7, 13)


def test_negative_gmp_preserved(report_data):
    ipo = by_name(parse_report(report_data, today=FROZEN_TODAY), "Waterways Leisure Tourism")
    assert ipo.gmp == -51.0
    assert ipo.gmp_percent == -6.31


def test_missing_gmp_is_none_even_with_subscription(report_data):
    # Vinit Mobile has a real subscription number but "--" GMP
    ipo = by_name(parse_report(report_data, today=FROZEN_TODAY), "Vinit Mobile")
    assert ipo.gmp is None
    # Site prints a fake "(0.00%)" alongside "--"; must not be trusted as real
    assert ipo.gmp_percent is None
    assert ipo.subscription_times == 1.62


def test_high_subscription_multiple(report_data):
    ipo = by_name(parse_report(report_data, today=FROZEN_TODAY), "IC Electricals")
    assert ipo.subscription_times == 420.09


def test_sme_filtering(report_data):
    ipos = parse_report(report_data, today=FROZEN_TODAY)
    mainboard = [ipo for ipo in ipos if not ipo.is_sme]
    assert len(mainboard) == 10
    assert all(not ipo.is_sme for ipo in mainboard)
    assert {ipo.name for ipo in mainboard} >= {
        "SBI Funds Management",
        "Laser Power & Infra",
        "Turtlemint Fintech Solutions",
    }


def test_status_badges_mapped(report_data):
    ipos = parse_report(report_data, today=FROZEN_TODAY)
    assert by_name(ipos, "Alpine Texworld").status is IPOStatus.UPCOMING
    assert by_name(ipos, "Devson Catalyst").status is IPOStatus.CLOSING_TODAY
    assert by_name(ipos, "Kusumgar").status is IPOStatus.CLOSED
    # No badge at all (already listed/older) -> derived from dates
    assert by_name(ipos, "Knack Packaging").status is IPOStatus.CLOSED


def test_zero_rows_raises(report_data):
    data = copy.deepcopy(report_data)
    data["reportTableData"] = []
    with pytest.raises(ScraperParseError, match="zero rows"):
        parse_report(data, today=FROZEN_TODAY)


def test_error_response_raises():
    with pytest.raises(ScraperParseError, match="unexpected API response"):
        parse_report({"msg": -1, "error": "No params data found."}, today=FROZEN_TODAY)


def test_missing_columns_raises(report_data):
    data = copy.deepcopy(report_data)
    for row in data["reportTableData"]:
        del row["GMP"]
        del row["Sub"]
    with pytest.raises(ScraperParseError, match="expected columns missing"):
        parse_report(data, today=FROZEN_TODAY)


def test_display_date_fallback_without_iso_keys(report_data):
    # Strip the ISO sort dates to force parsing of "16-Jul"-style values
    data = copy.deepcopy(report_data)
    for row in data["reportTableData"]:
        for key in ("~Srt_Open", "~Srt_Close", "~Srt_BoA_Dt", "~Str_Listing"):
            row.pop(key, None)
    ipo = by_name(parse_report(data, today=FROZEN_TODAY), "Sotefin Bharat")
    assert ipo.open_date == date(2026, 7, 16)
    assert ipo.close_date == date(2026, 7, 20)
    # Date cells with a trailing GMP annotation ('9-Jul<br><small>GMP: 24</small>')
    laser = by_name(parse_report(data, today=FROZEN_TODAY), "Laser Power & Infra")
    assert laser.open_date == date(2026, 7, 9)
    assert laser.close_date == date(2026, 7, 13)


class TestParseDisplayDate:
    def test_same_month(self):
        assert parse_display_date("16-Jul", date(2026, 7, 13)) == date(2026, 7, 16)

    def test_december_seen_from_january(self):
        assert parse_display_date("30-Dec", date(2026, 1, 3)) == date(2025, 12, 30)

    def test_january_seen_from_december(self):
        assert parse_display_date("2-Jan", date(2025, 12, 29)) == date(2026, 1, 2)

    def test_garbage_raises(self):
        with pytest.raises(ScraperParseError):
            parse_display_date("soon", date(2026, 7, 13))
