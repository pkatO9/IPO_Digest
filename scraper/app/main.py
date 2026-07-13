import logging

import httpx
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.config import get_settings
from app.db import get_session
from app.digest import build_digest
from app.fetcher import scrape_ipos, today_ist
from app.logging_config import setup_logging
from app.parser import ScraperParseError
from app.schemas import DigestResponse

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
    return await build_digest(session, ipos, today)
