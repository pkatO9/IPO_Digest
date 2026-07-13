import json
import os
from datetime import date
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

FIXTURES = Path(__file__).parent / "fixtures"
SCRAPER_DIR = Path(__file__).parent.parent

# The fixture was captured on 2026-07-13; all date-dependent assertions
# use this frozen "today" so tests never depend on the wall clock.
FROZEN_TODAY = date(2026, 7, 13)


@pytest.fixture
def report_data() -> dict:
    with open(FIXTURES / "investorgain_sample.json") as f:
        return json.load(f)


@pytest.fixture(scope="session")
def database_url() -> str:
    """A real Postgres for integration tests.

    Prefers SCRAPER_TEST_DATABASE_URL (any reachable postgres, e.g. a local
    scratch cluster); falls back to a testcontainers-managed postgres:16.9,
    which requires Docker.
    """
    url = os.environ.get("SCRAPER_TEST_DATABASE_URL")
    if url:
        yield url
        return
    try:
        from testcontainers.postgres import PostgresContainer

        container = PostgresContainer("postgres:16.9", driver="asyncpg")
        container.start()
    except Exception as exc:  # docker missing, image pull failure, ...
        pytest.skip(f"set SCRAPER_TEST_DATABASE_URL or install Docker ({exc})")
    try:
        yield container.get_connection_url()
    finally:
        container.stop()


@pytest.fixture(scope="session")
def migrated_database_url(database_url: str) -> str:
    """Run Alembic migrations against the test DB (also tests the migration)."""
    os.environ["SCRAPER_DATABASE_URL"] = database_url
    cfg = Config(str(SCRAPER_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(SCRAPER_DIR / "migrations"))
    command.upgrade(cfg, "head")
    return database_url


def _seed_weights() -> dict[str, float]:
    """criterion -> weight from the 0003 migration's seed data, loaded
    straight from that file (its name isn't a valid module name for a
    plain import) so tests can reset scoring_weights after tests that
    edit it via the /weights endpoint, the same way ipo_snapshots is
    truncated below."""
    import importlib.util

    path = SCRAPER_DIR / "migrations" / "versions" / "0003_create_scoring_weights.py"
    spec = importlib.util.spec_from_file_location("_scoring_weights_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return {criterion: w for criterion, _label, w, _has_scorer in migration.SEED_ROWS}


@pytest.fixture
async def db_session(migrated_database_url: str):
    engine = create_async_engine(migrated_database_url)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with maker() as session:
            yield session
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("TRUNCATE ipo_snapshots"))
            for criterion, w in _seed_weights().items():
                await conn.execute(
                    text("UPDATE scoring_weights SET weight = :w WHERE criterion = :c"),
                    {"w": w, "c": criterion},
                )
        await engine.dispose()
