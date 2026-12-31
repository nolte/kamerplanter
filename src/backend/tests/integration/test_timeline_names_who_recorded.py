"""REQ-055 PS-EVT-007, F-27 — what a person records through a route carries that person on the timeline.

Each way is driven through its real route, service and database; only the authentication is replaced. A document put
into the database by the test would hide a route that forgets its caller.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient

from app.api.v1.care_events.tenant_router import router as care_events_router
from app.api.v1.care_reminders.router import router as care_reminders_router
from app.api.v1.feeding_events.tenant_router import router as feeding_router
from app.api.v1.harvest.tenant_router import router as harvest_router
from app.api.v1.ipm.tenant_router import router as ipm_router
from app.api.v1.plant_instances.diary_router import router as diary_router
from app.api.v1.plant_instances.tenant_router import router as plants_router
from app.api.v1.plant_instances.timeline_router import router as timeline_router
from app.api.v1.propagation.tenant_router import router as propagation_router
from app.api.v1.tasks.tenant_router import router as tasks_router
from app.api.v1.watering_events.tenant_router import router as watering_events_router
from app.api.v1.watering_logs.tenant_router import router as watering_logs_router
from app.common.auth import ACTIVE_TENANT_HEADER, get_current_user
from app.common.datetimes import today_utc
from app.common.dependencies import bind_plant_event_recorder
from app.common.enums import TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.arango.erasure_executor import ArangoErasureExecutor
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.data_access.arango.personal_data_repository import ArangoPersonalDataRepository
from app.domain.engines.data_export_engine import DataExportEngine
from app.domain.engines.erasure_engine import ANONYMIZED_MARKER, ErasureEngine
from app.domain.models.membership import Membership
from app.domain.models.user import User
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the timeline is read from what the routes stored"),
]

TENANT, GARDEN = "t-garden", "/api/v1/t/garden"
_USERS = {
    role: User.model_validate({"_key": f"u-{role}", "email": f"{role}@example.com", "display_name": role.title()})
    for role in ("lead", "grower", "leaver")
}


_ROLES = {"lead": TenantRole.LEAD, "grower": TenantRole.GROWER, "leaver": TenantRole.GROWER}


@pytest.fixture(scope="module")
def db() -> Iterator[Any]:
    name = run_database_name("timeline_names_who_recorded")
    with pytest.MonkeyPatch.context() as patch:
        system, database = create_database(name)
        bind_database(patch, database)
        bind_plant_event_recorder(database)
        put = _putter(database)
        put("tenants", TENANT, name="Garden", slug="garden", tenant_type="personal", owner_user_key="u-lead")
        for role, user in _USERS.items():
            put("users", user.key, email=user.email, display_name=user.display_name, is_active=True)
            ArangoMembershipRepository(database).create(
                Membership(user_key=user.key or "", tenant_key=TENANT, role=_ROLES[role], is_active=True)
            )
        put("species", "sp", scientific_name="Lactuca sativa", common_names=["Lettuce"], genus="Lactuca")
        put("sites", "site", tenant_key=TENANT, name="Home", type="outdoor")
        put("locations", "bed", site_key="site", name="Bed", location_type="bed", area_m2=4)
        put("nutrient_plans", "plan", tenant_key=TENANT, name="Plan")
        put("fertilizers", "fert", tenant_key=TENANT, product_name="Grow", brand="B", fertilizer_type="base")
        put("treatments", "treat", name="Soap", treatment_type="biological", safety_interval_days=0)
        yield database
        system.delete_database(name)


def _putter(database: Any) -> Callable[..., None]:
    def put(collection: str, key: str | None, **fields: Any) -> None:
        database.collection(collection).insert({"_key": key, "status": "active", **fields})

    return put


@pytest.fixture(scope="module")
def client(db: Any) -> TestClient:
    app = FastAPI()
    app.include_router(care_reminders_router, prefix="/api/v1")
    for router in (
        timeline_router,
        diary_router,
        plants_router,
        care_events_router,
        feeding_router,
        harvest_router,
        ipm_router,
        propagation_router,
        tasks_router,
        watering_events_router,
        watering_logs_router,
    ):
        app.include_router(router, prefix="/api/v1/t/{tenant_slug}")
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda x_role=Header(default="grower"): _USERS[x_role]
    return TestClient(app, headers={ACTIVE_TENANT_HEADER: "garden"})


class Garden:
    """One plant (in the bed unless said otherwise) in a run of its own, and what a way needs beside it."""

    def __init__(self, client: TestClient, db: Any, plant: str) -> None:
        self.client, self.put, self.plant, self.run = client, _putter(db), plant, f"run-{plant}"
        self.put(
            "plant_instances",
            plant,
            tenant_key=TENANT,
            instance_id=plant.upper(),
            species_key="sp",
            planted_on="2026-05-01",
            removed_on=None,
            location_key=None if plant.endswith("nobed") else "bed",
            site_key="site",
        )
        self.put("planting_runs", self.run, tenant_key=TENANT, name=self.run, run_type="monoculture")
        edge = {"_from": f"planting_runs/{self.run}", "_to": f"plant_instances/{plant}"}
        db.collection("run_contains").insert(edge)
        if plant.endswith("plan"):
            follows = {"_from": f"planting_runs/{self.run}", "_to": "nutrient_plans/plan"}
            db.collection("run_follows_plan").insert(follows)

    def post(self, path: str, **body: Any) -> None:
        response = self.client.post(path if path.startswith("/api") else f"{GARDEN}{path}", json=body)
        assert response.status_code in (200, 201), response.text

    def complete(self, category: str, *, bed: bool = False, **body: Any) -> None:
        key = f"task-{self.plant}"
        entity = (
            {"entity_type": "location", "entity_key": "bed", "location_key": "bed"}
            if bed
            else {"entity_type": "plant_instance", "entity_key": self.plant}
        )
        due = f"{today_utc().isoformat()}T00:00:00Z"
        self.put("tasks", key, tenant_key=TENANT, category=category, due_date=due, **entity, **self._named(body))
        self.post(f"/tasks/{key}/complete", **body)

    @staticmethod
    def _named(body: dict[str, Any]) -> dict[str, Any]:
        return {"name": body.pop("name", "Work"), "reminder_type": body.pop("reminder_type", None), "status": "pending"}

    def timeline(self) -> list[tuple[str, str, str | None]]:
        response = self.client.get(f"{GARDEN}/plant-instances/{self.plant}/timeline", headers={"x-role": "lead"})
        assert response.status_code == 200, response.text
        return [(row["event_type"], row["origin"], row["actor"]["name"]) for row in response.json()["items"]]


def _confirm(kind: str) -> Callable[[Garden], None]:
    return lambda g: g.post(f"/api/v1/care-reminders/plants/{g.plant}/confirm", reminder_type=kind)


#: Way -> (what a person does, the kind of event it is).
WAYS: dict[str, tuple[Callable[[Garden], None], str]] = {
    "watering-log": (lambda g: g.post("/watering-logs", plant_keys=[g.plant], volume_liters=1), "watered"),
    "watering-log-fertilizer": (
        lambda g: g.post(
            "/watering-logs",
            plant_keys=[g.plant],
            volume_liters=1,
            fertilizers_used=[{"fertilizer_key": "fert", "ml_per_liter": 2}],
        ),
        "fertilized",
    ),
    "watering-log-confirm": (
        lambda g: g.post("/watering-logs/confirm", run_key=g.run, task_key="2026-05-04", volume_liters=1),
        "watered",
    ),
    "watering-log-quick": (
        lambda g: g.post("/watering-logs/quick-confirm", run_key=g.run, task_key="2026-05-04"),
        "watered",
    ),
    "watering-event": (lambda g: g.post("/watering-events", plant_keys=[g.plant], volume_liters=1), "watered"),
    "watering-event-confirm": (
        lambda g: g.post("/watering-events/confirm", run_key=g.run, task_key="2026-05-04", volume_liters=1),
        "watered",
    ),
    "watering-event-quick": (
        lambda g: g.post("/watering-events/quick-confirm", run_key=g.run, task_key="2026-05-04"),
        "watered",
    ),
    #: A run with a nutrient plan: the confirmation writes a feeding of its own for every plant.
    "watering-event-confirm-plan": (
        lambda g: g.post("/watering-events/confirm", run_key=g.run, task_key="2026-05-04", volume_liters=1),
        "fertilized",
    ),
    "feeding-event": (
        lambda g: g.post("/feeding-events", plant_key=g.plant, volume_applied_liters=1),
        "fertilized",
    ),
    "reminder-watering": (_confirm("watering"), "watered"),
    "reminder-watering-nobed": (_confirm("watering"), "watered"),
    "reminder-fertilizing-nobed": (_confirm("fertilizing"), "fertilized"),
    "care-task-nobed": (
        lambda g: g.complete("care_reminder", name="Lettuce — watering", reminder_type="watering"),
        "watered",
    ),
    "bed-task-watering": (
        lambda g: g.complete("watering", bed=True, plant_keys=[g.plant], quantity=2, unit="l"),
        "watered",
    ),
    "bed-task-feeding": (
        lambda g: g.complete("feeding", bed=True, plant_keys=[g.plant], quantity=2, unit="l", product_label="Tea"),
        "fertilized",
    ),
    "care-log-feeding": (
        lambda g: g.post(
            "/care-events",
            location_key="bed",
            plant_keys=[g.plant],
            category="feeding",
            summary="Tea",
            performed_at=f"{today_utc().isoformat()}T00:00:00Z",
            quantity=2,
            unit="l",
            product_label="Tea",
        ),
        "fertilized",
    ),
    "reminder-repotting": (_confirm("repotting"), "repotted"),
    "diary": (
        lambda g: g.post(f"/plant-instances/{g.plant}/diary", entry_type="observation", text="Fine."),
        "journal_entry",
    ),
    "harvest": (lambda g: g.post(f"/harvest/plants/{g.plant}/batches", harvest_type="partial"), "harvested"),
    "inspection": (lambda g: g.post(f"/ipm/plants/{g.plant}/inspections", pressure_level="low"), "pest_detected"),
    "treatment": (
        lambda g: g.post(f"/ipm/plants/{g.plant}/treatment-applications", treatment_key="treat"),
        "treatment_applied",
    ),
}


@pytest.mark.parametrize("way", WAYS)
def test_what_a_person_records_carries_that_person(client: TestClient, db: Any, way: str) -> None:
    garden = Garden(client, db, way)
    db.collection("care_profiles").insert({"_key": f"cp-{way}", "plant_key": way, "care_style": "tropical"})
    record, event_type = WAYS[way]
    record(garden)
    shown = garden.timeline()
    assert event_type in {kind for kind, _, _ in shown}
    assert {(origin, name) for _, origin, name in shown} == {("user", "Grower")}, shown


#: What still cannot say who it was (REQ-055 PS-EVT-007): the source document has no field for it.
UNNAMED: dict[str, tuple[Callable[[Garden], None], tuple[str, str, str | None]]] = {
    "unnamed-repotting-nobed": (_confirm("repotting"), ("repotted", "unknown", None)),
    "unnamed-propagation": (
        lambda g: g.post("/propagation/events", method="cutting", parent_plant_keys=[g.plant]),
        ("propagated", "unknown", None),
    ),
    "unnamed-removal": (lambda g: g.post(f"/plant-instances/{g.plant}/remove"), ("removed", "unknown", None)),
}


@pytest.mark.parametrize("way", UNNAMED)
def test_what_names_nobody_reads_as_unknown(client: TestClient, db: Any, way: str) -> None:
    garden = Garden(client, db, way)
    db.collection("care_profiles").insert({"_key": f"cp-{way}", "plant_key": way, "care_style": "tropical"})
    record, expected = UNNAMED[way]
    record(garden)
    assert garden.timeline() == [expected]


@pytest.mark.parametrize("path", ["/watering-logs", "/watering-events"])
def test_a_typed_name_is_the_one_who_did_it(client: TestClient, db: Any, path: str) -> None:
    """ "Performed by: Lisa" is about Lisa, not about the account that wrote it down."""
    garden = Garden(client, db, f"typed{path.replace('/', '-')}")
    garden.post(path, plant_keys=[garden.plant], volume_liters=1, performed_by=f" Lisa {'x' * 100}")
    ((_, origin, name),) = garden.timeline()
    assert (origin, name) == ("user", f"Lisa {'x' * 100}"[:80])
    source = db.collection(path.strip("/").replace("-", "_"))
    (stored,) = [row for row in source if garden.plant in row["plant_keys"]]
    assert stored.get("performed_by_user_key") is None


@pytest.mark.parametrize("path", ["/watering-logs", "/watering-events"])
def test_a_blank_name_leaves_the_account(client: TestClient, db: Any, path: str) -> None:
    garden = Garden(client, db, f"blank{path.replace('/', '-')}")
    garden.post(path, plant_keys=[garden.plant], volume_liters=1, performed_by="  ")
    assert {(origin, name) for _, origin, name in garden.timeline()} == {("user", "Grower")}


@pytest.mark.parametrize("path", ["/watering-logs", "/watering-events", "/feeding-events"])
def test_a_body_does_not_choose_the_person(client: TestClient, db: Any, path: str) -> None:
    garden = Garden(client, db, f"claimed{path.replace('/', '-')}")
    volume = {"volume_applied_liters": 1, "plant_key": garden.plant} if "feeding" in path else {"volume_liters": 1}
    garden.post(path, plant_keys=[garden.plant], performed_by_user_key="u-lead", **volume)
    assert {(origin, name) for _, origin, name in garden.timeline()} == {("user", "Grower")}


def test_access_and_account_deletion_cover_the_person_on_the_record(client: TestClient, db: Any) -> None:
    """REQ-025: the record is in the export of the one who made it, and outlives the account without naming it."""
    garden = Garden(client, db, "erased")
    keyed = ("watering_logs", "watering_events", "feeding_events")
    as_leaver = {"x-role": "leaver"}
    for path, body in (
        ("/watering-logs", {"plant_keys": ["erased"], "volume_liters": 7}),
        ("/watering-events", {"plant_keys": ["erased"], "volume_liters": 7}),
        ("/feeding-events", {"plant_key": "erased", "volume_applied_liters": 7}),
    ):
        assert client.post(f"{GARDEN}{path}", json=body, headers=as_leaver).status_code == 201
    assert {name for _, _, name in garden.timeline()} == {"Leaver"}

    def exported(collection: str, user_key: str) -> list[dict[str, Any]]:
        sources = DataExportEngine().build_export_manifest(user_key)
        (source,) = (s for s in sources if (s.collection, s.filter_field) == (collection, "performed_by_user_key"))
        return ArangoPersonalDataRepository(db).collect_for_user(source, user_key, [TENANT])

    for collection in keyed:
        (row,) = exported(collection, "u-leaver")
        assert row.get("volume_liters", row.get("volume_applied_liters")) == 7
        assert "u-leaver" not in str(row)
        assert exported(collection, "u-lead") == []

    ArangoErasureExecutor(db).run_erasure_plan(
        ErasureEngine().build_erasure_plan("u-leaver"), tombstone="anon_" + "0" * 16
    )
    for collection in keyed:
        rows = [row for row in db.collection(collection).all() if "erased" in str(row)]
        assert [row["performed_by_user_key"] for row in rows] == [ANONYMIZED_MARKER], collection
    assert {name for _, _, name in garden.timeline()} == {None}
