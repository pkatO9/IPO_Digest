import json
from pathlib import Path

import pytest

from app.nse import _normalize_company_name, match_symbol, parse_ipo_detail

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def ipo_detail_data() -> dict:
    with open(FIXTURES / "nse_ipo_detail_sample.json") as f:
        return json.load(f)


class TestNormalizeCompanyName:
    def test_strips_limited_suffix(self):
        assert _normalize_company_name("Laser Power & Infra Limited") == "laser power & infra"

    def test_case_and_whitespace_insensitive(self):
        assert _normalize_company_name("  Happy   Steels LTD") == "happy steels"


class TestMatchSymbol:
    NSE_IPOS = [
        {"companyName": "Laser Power & Infra Limited", "symbol": "LASERPOWER", "series": "EQ"},
        {"companyName": "Happy Steels Limited", "symbol": "HAPPY", "series": "SME"},
    ]

    def test_matches_by_normalized_name(self):
        assert match_symbol("Laser Power & Infra", self.NSE_IPOS) == ("LASERPOWER", "EQ")

    def test_matches_sme_series(self):
        assert match_symbol("Happy Steels", self.NSE_IPOS) == ("HAPPY", "SME")

    def test_no_match_returns_none_not_a_guess(self):
        assert match_symbol("Some Other Company", self.NSE_IPOS) is None

    def test_empty_nse_list_returns_none(self):
        assert match_symbol("Laser Power & Infra", []) is None


class TestClean:
    def test_strips_matching_wrapping_quotes(self):
        from app.nse import _clean

        assert _clean('"Kotak Mahindra Capital Company Limited, Axis Capital Limited"') == (
            "Kotak Mahindra Capital Company Limited, Axis Capital Limited"
        )

    def test_leaves_unmatched_quote_alone(self):
        from app.nse import _clean

        assert _clean('5" pipe') == '5" pipe'

    def test_no_quotes_unaffected(self):
        from app.nse import _clean

        assert _clean("Rs. 203 to Rs. 214 per Equity Share") == "Rs. 203 to Rs. 214 per Equity Share"


class TestParseIpoDetail:
    def test_rhp_url_extracted(self, ipo_detail_data):
        result = parse_ipo_detail("LASERPOWER", ipo_detail_data)
        assert result.rhp_url == "https://nsearchives.nseindia.com/content/ipo/RHP_LASERPOWER.zip"

    def test_lead_managers_and_registrar(self, ipo_detail_data):
        result = parse_ipo_detail("LASERPOWER", ipo_detail_data)
        assert result.lead_managers == "IIFL Capital Services Limited and ICICI Securities Limited"
        assert result.registrar == "MUFG Intime India Private Limited"

    def test_fresh_and_ofs_both_detected(self, ipo_detail_data):
        result = parse_ipo_detail("LASERPOWER", ipo_detail_data)
        assert result.has_fresh_issue is True
        assert result.has_offer_for_sale is True
        assert "Fresh Issue" in result.issue_size_text

    def test_category_subscription_multiples(self, ipo_detail_data):
        result = parse_ipo_detail("LASERPOWER", ipo_detail_data)
        assert result.qib_subscription == pytest.approx(53.605, abs=1e-3)
        assert result.nii_subscription == pytest.approx(32.868, abs=1e-3)
        assert result.retail_subscription == pytest.approx(4.701, abs=1e-3)

    def test_raw_fields_captures_everything_cleaned(self, ipo_detail_data):
        result = parse_ipo_detail("LASERPOWER", ipo_detail_data)
        assert result.raw_fields["Price Range"] == "Rs. 203 to Rs. 214 per Equity Share"
        # No leftover HTML tags in any captured value
        assert all("<" not in v for v in result.raw_fields.values())

    def test_ofs_only_issue_has_no_fresh_issue_flag(self):
        data = {
            "issueInfo": {
                "dataList": [
                    {"title": "Issue Size", "value": "Offer for Sale of up to 17,09,56,631 Equity Shares"},
                ]
            },
            "bidDetails": [],
        }
        result = parse_ipo_detail("SBIFUNDS", data)
        assert result.has_offer_for_sale is True
        assert result.has_fresh_issue is False

    def test_missing_category_row_is_none_not_zero(self):
        data = {"issueInfo": {"dataList": []}, "bidDetails": [{"category": "Something Else", "noOfTime": "5"}]}
        result = parse_ipo_detail("X", data)
        assert result.qib_subscription is None

    def test_sme_shape_without_notime_field_is_none_not_a_crash(self):
        # SME-series ipo-detail responses use noOfshareBid/noofapplication
        # instead of noOfTime — confirmed in earlier live testing. Parsing
        # must degrade to None per category, not raise.
        data = {
            "issueInfo": {"dataList": []},
            "bidDetails": [
                {"category": "Qualified Institutional Buyers(QIBs)", "noOfshareBid": "454000", "noofapplication": "2"}
            ],
        }
        result = parse_ipo_detail("HAPPY", data)
        assert result.qib_subscription is None
