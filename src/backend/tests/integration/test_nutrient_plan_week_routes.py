"""One week for plants, runs and the calendar, through the real routes and ArangoDB (#3399, #3401).

Real router, services, repositories and AQL; only :func:`get_current_tenant` is overridden. The plan is
stored twice: with adjacent weeks, and with the shared boundary weeks installations still hold.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.common.exceptions import KamerplanterError
from app.data_access.arango import collections as col
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the plan week is measured through the real repositories"),
]

_DB_NAME = run_database_name("nutrient_plan_week_routes")
TENANT = "tenant-a"
PREFIX = "/api/v1/t/anna"
ADJACENT = [("seedling", 1, 2), ("vegetative", 3, 6), ("flowering", 7, 12)]
SHARED = [("seedling", 1, 3), ("vegetative", 3, 7), ("flowering", 7, 12)]
PLANS = {"adjacent": (TENANT, ADJACENT), "shared": (TENANT, SHARED), "foreign": ("tenant-b", ADJACENT)}


@pytest.fixture(scope="module")
def database():
    system, db = create_database(_DB_NAME)
    yield db
    system.delete_database(_DB_NAME)


@pytest.fixture
def db(database, monkeypatch):
    for name in database.collections():
        if not name["system"]:
            database.collection(name["name"]).truncate()
    bind_database(monkeypatch, database)
    for key, (tenant, weeks) in PLANS.items():
        database.collection(col.NUTRIENT_PLANS).insert({"_key": key, "tenant_key": tenant, "name": key})
        database.collection(col.NUTRIENT_PLAN_PHASE_ENTRIES).insert_many(
            [
                {
                    "_key": f"{key}-{phase}",
                    "plan_key": key,
                    "phase_name": phase,
                    "sequence_order": sequence,
                    "week_start": start,
                    "week_end": end,
                    "delivery_channels": [{"channel_id": phase, "label": phase, "application_method": "drench"}],
                }
                for sequence, (phase, start, end) in enumerate(weeks, 1)
            ]
        )
    database.collection(col.GROWTH_PHASES).insert_many(
        [
            {"_key": f"gp-{name}", "name": name, "sequence_order": sequence, "typical_duration_days": 28}
            for sequence, name in enumerate(("seedling", "vegetative", "flowering", "bolting"), 1)
        ]
    )
    return database


@pytest.fixture
def client(db):
    from app.api.v1.calendar.tenant_router import router as calendar_router
    from app.api.v1.nutrient_plans.tenant_router import router as plans_router
    from app.api.v1.plant_instances.tenant_router import router as plants_router
    from app.api.v1.planting_runs.tenant_router import router as runs_router
    from app.common.auth import get_current_tenant
    from app.common.enums import TenantRole
    from app.domain.models.tenant_context import TenantContext

    app = FastAPI()
    for router in (plants_router, runs_router, plans_router, calendar_router):
        app.include_router(router, prefix="/api/v1/t/{tenant_slug}")

    @app.exception_handler(KamerplanterError)
    async def _handler(request: Request, exc: KamerplanterError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error_code": exc.error_code})

    app.dependency_overrides[get_current_tenant] = lambda: TenantContext(
        tenant_key=TENANT, tenant_slug="anna", user_key="user-1", role=TenantRole.LEAD
    )
    with TestClient(app) as test_client:
        yield test_client


def _ago(days: int) -> datetime:
    return datetime.now(UTC) - timedelta(days=days)


def _plant(
    db, key: str, phase: str, *, phase_days: int, planted_days: int, plan: str | None = "adjacent", history: bool = True
) -> None:
    """A plant in ``phase`` for ``phase_days``. With ``history`` its own fields still name the previous phase."""
    db.collection(col.PLANT_INSTANCES).insert(
        {
            "_key": key,
            "tenant_key": TENANT,
            "instance_id": key,
            "species_key": "sp",
            "planted_on": _ago(planted_days).date().isoformat(),
            "current_phase_key": f"gp-{phase}",
            "current_phase_started_at": _ago(planted_days if history else phase_days).isoformat(),
        }
    )
    if history:
        db.collection(col.PHASE_HISTORIES).insert(
            {
                "_key": f"h-{key}",
                "plant_instance_key": key,
                "phase_key": f"gp-{phase}",
                "phase_name": phase,
                "entered_at": _ago(phase_days).isoformat(),
            }
        )
        db.collection(col.PHASE_HISTORY_EDGE).insert(
            {"_from": f"{col.PLANT_INSTANCES}/{key}", "_to": f"{col.PHASE_HISTORIES}/h-{key}"}
        )
    if plan:
        db.collection(col.FOLLOWS_PLAN).insert(
            {"_from": f"{col.PLANT_INSTANCES}/{key}", "_to": f"{col.NUTRIENT_PLANS}/{plan}"}
        )


def _dosages(client: TestClient, key: str, **params) -> dict:
    response = client.get(f"{PREFIX}/plant-instances/{key}/current-dosages", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _week(answer: dict) -> tuple:
    return answer["phase_name"], answer["plan_week"], answer["matched_by"], answer["overrun_weeks"]


@pytest.mark.parametrize("plan", ["adjacent", "shared"])
@pytest.mark.parametrize("history", [True, False])
def test_the_week_is_counted_from_the_phase_not_from_planting(client, db, plan: str, history: bool) -> None:
    """Planted 60 days ago (week 9 = flowering), in the vegetative phase for 8 days."""
    _plant(db, "p1", "vegetative", phase_days=8, planted_days=60, plan=plan, history=history)

    answer = _dosages(client, "p1")

    assert _week(answer) == ("vegetative", 4, "phase", 0)
    assert answer["entry_key"] == f"{plan}-vegetative"
    assert answer["phase_overrun"] is False
    assert [c["channel_id"] for c in answer["channels"]] == ["vegetative"]
    assert "message" not in answer


def test_active_channels_answer_the_same_week(client, db) -> None:
    _plant(db, "p1", "vegetative", phase_days=8, planted_days=60)

    channels = client.get(f"{PREFIX}/plant-instances/p1/active-channels").json()

    assert [_week(c) for c in channels] == [_week(_dosages(client, "p1"))]


@pytest.mark.parametrize("plan", ["adjacent", "shared"])
def test_a_phase_past_its_last_week_keeps_its_entry_and_says_so(client, db, plan: str) -> None:
    """Four weeks planned, in the sixth: the flowering entry must not be served."""
    _plant(db, "p1", "vegetative", phase_days=36, planted_days=50, plan=plan)

    answer = _dosages(client, "p1")

    assert _week(answer) == ("vegetative", 8, "phase", 2)
    assert answer["phase_overrun"] is True


def test_an_explicit_week_is_a_week_of_the_plan(client, db) -> None:
    _plant(db, "p1", "vegetative", phase_days=0, planted_days=0)

    assert _week(_dosages(client, "p1", current_week=5)) == ("vegetative", 5, "phase", 0)
    assert _week(_dosages(client, "p1", current_week=8)) == ("vegetative", 8, "phase", 2)
    assert _week(_dosages(client, "p1", current_week=1)) == ("seedling", 1, "week", 0)
    channels = client.get(f"{PREFIX}/plant-instances/p1/active-channels", params={"current_week": 8}).json()
    assert [_week(c) for c in channels] == [("vegetative", 8, "phase", 2)]
    assert client.get(f"{PREFIX}/plant-instances/p1/current-dosages?current_week=0").status_code == 422


@pytest.mark.parametrize("phase", ["seedling", "vegetative", "flowering", "bolting"])
def test_a_stored_plan_with_shared_weeks_answers_every_week_like_the_adjacent_one(client, db, phase: str) -> None:
    _plant(db, "p-adjacent", phase, phase_days=0, planted_days=0, plan="adjacent")
    _plant(db, "p-shared", phase, phase_days=0, planted_days=0, plan="shared")

    for week in range(1, 13):
        adjacent, shared = (_dosages(client, key, current_week=week) for key in ("p-adjacent", "p-shared"))
        assert _week(shared) == _week(adjacent)


def test_a_phase_the_plan_does_not_name_counts_from_planting(client, db) -> None:
    _plant(db, "p1", "bolting", phase_days=1, planted_days=30)

    assert _week(_dosages(client, "p1")) == ("vegetative", 5, "week", 0)


def test_the_empty_answer_names_its_reason(client, db) -> None:
    _plant(db, "no-plan", "vegetative", phase_days=1, planted_days=1, plan=None)
    _plant(db, "no-entry", "bolting", phase_days=1, planted_days=200)

    message = "No plan or matching entry found"
    assert _dosages(client, "no-plan") == {"message": message, "reason": "no_plan"}
    assert _dosages(client, "no-entry") == {"message": message, "reason": "no_matching_entry"}


def test_another_plan_can_be_evaluated_but_never_a_foreign_one(client, db) -> None:
    """The plant page shows the species' default plan of a plant that follows none."""
    _plant(db, "p1", "vegetative", phase_days=8, planted_days=60, plan=None)

    assert _week(_dosages(client, "p1", plan_key="adjacent")) == ("vegetative", 4, "phase", 0)
    assert _dosages(client, "p1", plan_key="foreign")["reason"] == "no_plan"
    assert _dosages(client, "p1", plan_key="missing")["reason"] == "no_plan"


def _run(db, key: str, plants: list[str], *, started_days: int) -> None:
    db.collection(col.PLANTING_RUNS).insert(
        {
            "_key": key,
            "tenant_key": TENANT,
            "name": key,
            "run_type": "monoculture",
            "status": "active",
            "started_at": _ago(started_days).isoformat(),
        }
    )
    db.collection(col.RUN_CONTAINS).insert_many(
        [
            {"_from": f"{col.PLANTING_RUNS}/{key}", "_to": f"{col.PLANT_INSTANCES}/{p}", "detached_at": None}
            for p in plants
        ]
    )


def _follow(client: TestClient, run: str, plan: str) -> None:
    response = client.post(f"{PREFIX}/planting-runs/{run}/nutrient-plan", json={"plan_key": plan})
    assert response.status_code == 201, response.text


def test_a_run_answers_the_week_of_its_plants(client, db) -> None:
    """Started 60 days ago; two plants entered the phase 8 days ago, a straggler 40 days ago."""
    for key, days in (("p1", 8), ("p2", 8), ("p3", 40)):
        _plant(db, key, "vegetative", phase_days=days, planted_days=60, plan=None)
    _plant(db, "p4", "seedling", phase_days=60, planted_days=60, plan=None)
    _run(db, "r1", ["p1", "p2", "p3", "p4"], started_days=60)
    _follow(client, "r1", "adjacent")

    channels = client.get(f"{PREFIX}/planting-runs/r1/active-channels").json()

    assert [_week(c) for c in channels] == [("vegetative", 4, "phase", 0)]


def test_an_explicit_run_week_past_the_phase_is_flagged(client, db) -> None:
    _plant(db, "p1", "vegetative", phase_days=8, planted_days=60, plan=None)
    _run(db, "r1", ["p1"], started_days=60)
    _follow(client, "r1", "adjacent")

    channels = client.get(f"{PREFIX}/planting-runs/r1/active-channels", params={"current_week": 9}).json()

    assert [_week(c) for c in channels] == [("vegetative", 9, "phase", 3)]


def test_the_calendar_forecast_shows_the_same_entry(client, db) -> None:
    _plant(db, "p1", "vegetative", phase_days=36, planted_days=50)
    db.collection(col.CARE_PROFILES).insert(
        {"_key": "cp1", "plant_key": "p1", "tenant_key": TENANT, "watering_interval_days": 3}
    )
    today = datetime.now(UTC).date()

    response = client.get(
        f"{PREFIX}/calendar/events",
        params={"start": today.isoformat(), "end": (today + timedelta(days=10)).isoformat()},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    events = body["events"] if isinstance(body, dict) else body
    forecasts = [e["metadata"] for e in events if e["source"] == "watering_forecast"]
    assert forecasts
    assert {_week(m) for m in forecasts} == {_week(_dosages(client, "p1"))}


def test_the_validator_route_accepts_adjacent_weeks_and_reports_a_shared_one(client, db) -> None:
    adjacent = client.get(f"{PREFIX}/nutrient-plans/adjacent/validate").json()["completeness"]
    shared = client.get(f"{PREFIX}/nutrient-plans/shared/validate").json()["completeness"]

    assert (adjacent["complete"], adjacent["issues"]) == (True, [])
    assert shared["complete"] is False
    assert [i.split(":")[0] for i in shared["issues"]] == ["Shared boundary week W3", "Shared boundary week W7"]


def test_a_stored_plan_with_shared_weeks_stays_editable(client, db) -> None:
    """The validator reports, it does not gate: the owner repairs the plan one entry at a time."""
    for phase, end in (("seedling", 2), ("vegetative", 6)):
        response = client.put(f"{PREFIX}/nutrient-plans/shared/entries/shared-{phase}", json={"week_end": end})
        assert response.status_code == 200, response.text

    assert client.get(f"{PREFIX}/nutrient-plans/shared/validate").json()["completeness"]["issues"] == []
