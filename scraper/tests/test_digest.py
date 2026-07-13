"""Integration tests: real Postgres, real parser output — only the network
fetch is faked (via fetch_report monkeypatching in the endpoint tests)."""

import logging
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import func, select

from app.db import get_session
from app.db_models import IPOSnapshot
from app.digest import build_digest
from app.main import app
from app.models import IPO
from app.parser import parse_report
from app.repository import upsert_snapshots
from app.trends import Trend
from tests.conftest import FROZEN_TODAY


def mainboard_ipos(report_data: dict, today: date) -> list[IPO]:
    return [ipo for ipo in parse_report(report_data, today=today) if not ipo.is_sme]


def digest_ipo(digest, name: str):
    for group in digest.groups:
        for ipo in group.ipos:
            if ipo.name == name:
                return ipo
    raise AssertionError(f"{name} not in digest")


async def snapshot_count(db_session, snapshot_date: date) -> int:
    return await db_session.scalar(
        select(func.count())
        .select_from(IPOSnapshot)
        .where(IPOSnapshot.snapshot_date == snapshot_date)
    )


async def test_first_scrape_all_new(db_session, report_data):
    ipos = mainboard_ipos(report_data, FROZEN_TODAY)
    digest = await build_digest(db_session, ipos, FROZEN_TODAY)

    assert digest.date == FROZEN_TODAY
    # On 2026-07-13 exactly one mainboard IPO is inside its window
    assert [g.label for g in digest.groups] == ["Closing Today"]
    laser = digest_ipo(digest, "Laser Power & Infra")
    assert laser.trend is Trend.NEW
    assert laser.gmp == 28.0
    assert laser.subscription_times == 2.96
    # All scraped mainboard IPOs were persisted, not just active ones
    assert await snapshot_count(db_session, FROZEN_TODAY) == 10


async def test_second_day_trends(db_session, report_data):
    today = date(2026, 7, 15)
    yesterday = today - timedelta(days=1)
    ipos = mainboard_ipos(report_data, today)

    # Simulate yesterday's scrape with different GMPs:
    # SBI 80 -> 91 today (up), Alpine 3 -> 2 today (down), Laser 28 -> 28 (flat)
    tweaks = {"SBI Funds Management": 80.0, "Alpine Texworld": 3.0}
    prior = [ipo.model_copy(update={"gmp": tweaks.get(ipo.name, ipo.gmp)}) for ipo in ipos]
    await upsert_snapshots(db_session, prior, yesterday)

    digest = await build_digest(db_session, ipos, today)

    # Alpine and SBI opened Jul 14 and close Jul 16 -> Day 2 on the 15th
    assert [g.label for g in digest.groups] == ["Day 2"]
    assert digest_ipo(digest, "SBI Funds Management").trend is Trend.UP
    assert digest_ipo(digest, "Alpine Texworld").trend is Trend.DOWN


async def test_second_day_flat_when_gmp_unchanged(db_session, report_data):
    today = date(2026, 7, 15)
    ipos = mainboard_ipos(report_data, today)
    await upsert_snapshots(db_session, ipos, today - timedelta(days=1))

    digest = await build_digest(db_session, ipos, today)
    assert digest_ipo(digest, "SBI Funds Management").trend is Trend.FLAT
    assert digest_ipo(digest, "Alpine Texworld").trend is Trend.FLAT


async def test_upsert_same_day_is_idempotent(db_session, report_data):
    ipos = mainboard_ipos(report_data, FROZEN_TODAY)
    await upsert_snapshots(db_session, ipos, FROZEN_TODAY)

    rerun = [
        ipo.model_copy(update={"gmp": 99.0}) if ipo.name == "Laser Power & Infra" else ipo
        for ipo in ipos
    ]
    await upsert_snapshots(db_session, rerun, FROZEN_TODAY)

    assert await snapshot_count(db_session, FROZEN_TODAY) == 10
    row = await db_session.scalar(
        select(IPOSnapshot).where(
            IPOSnapshot.snapshot_date == FROZEN_TODAY,
            IPOSnapshot.ipo_name == "laser power & infra",
        )
    )
    assert row.gmp == 99.0
    assert row.display_name == "Laser Power & Infra"


async def test_missing_prior_row_logs_warning(db_session, report_data, caplog):
    today = date(2026, 7, 15)
    ipos = mainboard_ipos(report_data, today)
    # Yesterday's scrape is missing Alpine (open 2026-07-14, so it should be there)
    prior = [ipo for ipo in ipos if ipo.name != "Alpine Texworld"]
    await upsert_snapshots(db_session, prior, today - timedelta(days=1))

    with caplog.at_level(logging.WARNING, logger="app.digest"):
        digest = await build_digest(db_session, ipos, today)

    assert digest_ipo(digest, "Alpine Texworld").trend is Trend.NEW
    assert any(
        "Alpine Texworld" in r.getMessage() and "name-matching gap" in r.getMessage()
        for r in caplog.records
    )


async def test_zero_active_ipos_is_valid_empty_digest(db_session, report_data):
    # Well after every IPO in the fixture has closed
    today = date(2026, 8, 30)
    digest = await build_digest(db_session, mainboard_ipos(report_data, today), today)
    assert digest.groups == []
    # Snapshots still persisted for the day
    assert await snapshot_count(db_session, today) == 10


@pytest.fixture
async def client(db_session):
    app.dependency_overrides[get_session] = lambda: db_session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def test_digest_endpoint_happy_path(client, db_session, report_data, monkeypatch):
    async def fake_fetch(today):
        return report_data

    monkeypatch.setattr("app.fetcher.fetch_report", fake_fetch)
    response = await client.get("/digest")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"date", "groups"}
    # Snapshots persisted under the real (IST) run date
    assert await snapshot_count(db_session, date.fromisoformat(body["date"])) == 10


async def test_scrape_parse_error_returns_502(client, monkeypatch):
    async def fake_fetch(today):
        return {"msg": -1, "error": "No params data found."}

    monkeypatch.setattr("app.fetcher.fetch_report", fake_fetch)
    response = await client.get("/digest")

    assert response.status_code == 502
    detail = response.json()["detail"]
    assert detail["error"] == "scrape_parse_error"
    assert "unexpected API response" in detail["message"]
