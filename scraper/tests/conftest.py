import json
from datetime import date
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"

# The fixture was captured on 2026-07-13; all date-dependent assertions
# use this frozen "today" so tests never depend on the wall clock.
FROZEN_TODAY = date(2026, 7, 13)


@pytest.fixture
def report_data() -> dict:
    with open(FIXTURES / "investorgain_sample.json") as f:
        return json.load(f)
