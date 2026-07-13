"""Date-based subscription-day classification.

Computed from open/close dates rather than the site's status text, so it
stays correct even if the site mislabels a row, and it is testable with
fixed dates.
"""

from datetime import date

from app.models import IPOStatus


def status_from_dates(open_date: date | None, close_date: date | None, today: date) -> IPOStatus:
    if open_date is None or close_date is None:
        return IPOStatus.CLOSED
    if today < open_date:
        return IPOStatus.UPCOMING
    if today > close_date:
        return IPOStatus.CLOSED
    if today == close_date:
        return IPOStatus.CLOSING_TODAY
    return IPOStatus.OPEN


def subscription_day_label(open_date: date | None, close_date: date | None, today: date) -> str:
    """Human-readable position in the subscription window.

    "Upcoming", "Day 1", "Day 2", ..., "Closing Today", or "Closed".
    The close date always reads "Closing Today", never "Day N".
    """
    status = status_from_dates(open_date, close_date, today)
    if status is IPOStatus.UPCOMING:
        return "Upcoming"
    if status is IPOStatus.CLOSED:
        return "Closed"
    if status is IPOStatus.CLOSING_TODAY:
        return "Closing Today"
    return f"Day {(today - open_date).days + 1}"
