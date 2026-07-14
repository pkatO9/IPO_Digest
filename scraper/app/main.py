import logging
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.config import get_settings
from app.db import get_session
from app.digest import build_digest
from app.fetcher import scrape_ipos, today_ist
from app.logging_config import setup_logging
from app.nse import NSEFetchError, fetch_current_ipos
from app.parser import ScraperParseError
from app.repository import list_weights, update_weight
from app.schemas import DigestResponse, WeightOut, WeightUpdate

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger(__name__)

app = FastAPI(title="ipo-scraper", version=__version__)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/digest")
async def digest(session: AsyncSession = Depends(get_session)) -> DigestResponse:
    """Scrape, persist today's snapshot, and return trend-annotated groups.

    Zero active IPOs is valid data (200 with empty groups); a scrape or
    parse failure is a 502 so n8n's error branch can react to it.
    """
    today = today_ist()
    try:
        ipos = await scrape_ipos(today)
    except ScraperParseError as exc:
        logger.error("scrape failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail={"error": "scrape_parse_error", "message": str(exc)},
        ) from exc
    except httpx.HTTPError as exc:
        logger.error("fetch failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail={"error": "upstream_fetch_error", "message": str(exc)},
        ) from exc

    # NSE enrichment is best-effort — GMP (investorgain) is the load-bearing
    # source; if NSE is down or blocks us, degrade to no NSE data rather
    # than fail the whole digest.
    try:
        nse_ipos = await fetch_current_ipos()
    except (httpx.HTTPError, NSEFetchError) as exc:
        logger.warning("NSE ipo-current-issue fetch failed, continuing without NSE data: %s", exc)
        nse_ipos = None

    return await build_digest(session, ipos, today, nse_ipos)


@app.get("/weights")
async def get_weights(session: AsyncSession = Depends(get_session)) -> list[WeightOut]:
    return [WeightOut.model_validate(w) for w in await list_weights(session)]


@app.put("/weights/{criterion}")
async def put_weight(
    criterion: str, body: WeightUpdate, session: AsyncSession = Depends(get_session)
) -> WeightOut:
    """Update one criterion's weight. Takes effect on the very next /digest
    call — weights are read fresh from the DB each time, nothing to restart."""
    row = await update_weight(session, criterion, body.weight)
    if row is None:
        raise HTTPException(status_code=404, detail=f"unknown criterion: {criterion!r}")
    return WeightOut.model_validate(row)


_WEIGHTS_UI_HTML = (Path(__file__).parent / "weights_ui.html").read_text()


@app.get("/weights/ui", response_class=HTMLResponse)
def weights_ui() -> str:
    """A deliberately dependency-free page (no build step, no npm) — talks
    to the /weights JSON API above with plain fetch()."""
    return _WEIGHTS_UI_HTML


_DASHBOARD_HTML = (Path(__file__).parent / "dashboard.html").read_text()


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard() -> str:
    """Everything /digest returns, laid out for a human to scan at a glance
    instead of opening investorgain/NSE/the RHP separately — see CRITERIA_SPEC.md
    in the repo root for which fields are still manual/not automated."""
    return _DASHBOARD_HTML
