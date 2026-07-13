from datetime import date

import pytest

from app.classification import status_from_dates, subscription_day_label
from app.models import IPOStatus

# A typical 5-day window: opens Thu Jul 9, closes Mon Jul 13
OPEN = date(2026, 7, 9)
CLOSE = date(2026, 7, 13)


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2026, 7, 8), "Upcoming"),
        (date(2026, 7, 9), "Day 1"),
        (date(2026, 7, 10), "Day 2"),
        (date(2026, 7, 12), "Day 4"),
        (date(2026, 7, 13), "Closing Today"),
        (date(2026, 7, 14), "Closed"),
    ],
)
def test_subscription_day_label(today, expected):
    assert subscription_day_label(OPEN, CLOSE, today) == expected


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2026, 7, 8), IPOStatus.UPCOMING),
        (date(2026, 7, 9), IPOStatus.OPEN),
        (date(2026, 7, 12), IPOStatus.OPEN),
        (date(2026, 7, 13), IPOStatus.CLOSING_TODAY),
        (date(2026, 7, 14), IPOStatus.CLOSED),
    ],
)
def test_status_from_dates(today, expected):
    assert status_from_dates(OPEN, CLOSE, today) == expected


def test_single_day_issue_is_closing_today_on_its_only_day():
    day = date(2026, 7, 9)
    assert status_from_dates(day, day, day) is IPOStatus.CLOSING_TODAY
    assert subscription_day_label(day, day, day) == "Closing Today"


def test_missing_dates_classified_closed():
    assert status_from_dates(None, None, date(2026, 7, 13)) is IPOStatus.CLOSED
    assert subscription_day_label(date(2026, 7, 9), None, date(2026, 7, 13)) == "Closed"
