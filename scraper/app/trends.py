from enum import Enum

from app.db_models import IPOSnapshot


class Trend(str, Enum):
    UP = "up"
    DOWN = "down"
    FLAT = "flat"
    NEW = "new"


def gmp_trend(today_gmp: float | None, prior: IPOSnapshot | None) -> Trend:
    """Day-over-day GMP movement.

    "new" strictly means no prior-day row exists. When a prior row exists
    but either day's GMP is unknown ("--" on the site), the delta cannot
    be computed and the trend reads "flat".
    """
    if prior is None:
        return Trend.NEW
    if today_gmp is None or prior.gmp is None:
        return Trend.FLAT
    if today_gmp > prior.gmp:
        return Trend.UP
    if today_gmp < prior.gmp:
        return Trend.DOWN
    return Trend.FLAT
