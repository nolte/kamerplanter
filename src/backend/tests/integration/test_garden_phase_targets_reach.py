"""REQ-003 §3a (F-58, #3460): a garden's own targets reach the plants - routes, services and AQL on a real ArangoDB.

The rule itself is covered in ``tests/unit/domain/engines/test_phase_target_resolver.py``. What only the database
decides is here: which plants an own value reaches, that the garden planner states the same light hours, that two
members writing at once keep both values, and what goes with a deleted species.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.phase_targets.tenant_router import router as targets_router
from app.api.v1.phases.router import router as phases_router
from app.common.auth import ACTIVE_TENANT_HEADER, get_current_user
from app.common.dependencies import get_species_service, get_watering_service
from app.common.enums import PhotoperiodSource, TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.arango.garden_phase_target_repository import ArangoGardenPhaseTargetRepository
from app.data_access.arango.garden_plan_repository import ArangoGardenPlanRepository
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.domain.models.garden_phase_targets import TARGET_FIELDS
from app.domain.models.membership import Membership
from app.domain.models.user import User
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the lookup is AQL over the catalogue graph"),
]

_USER = User.model_validate({"_key": "u-grower", "email": "grower@example.com", "display_name": "Grower"})
_TENANT, _OTHER = "t-garden", "t-other"
_SLUGS = {_TENANT: "garden", _OTHER: "other"}
_CLEARED = (
    "species",
    "lifecycle_configs",
    "growth_phases",
    "requirement_profiles",
    "phase_definitions",
    "phase_sequences",
    "phase_sequence_entries",
    "has_lifecycle",
    "has_phase_sequence",
    "consists_of",
    "requires_profile",
    "tenant_has_access",
    "plant_instances",
    "garden_phase_targets",
)


@pytest.fixture(scope="module")
def database():  # type: ignore[no-untyped-def]
    name = run_database_name("garden_phase_targets")
    with pytest.MonkeyPatch.context() as patch:
        system, database = create_database(name)
        bind_database(patch, database)
        database.collection("users").insert(
            {"_key": _USER.key, "email": _USER.email, "display_name": "Grower", "is_active": True}
        )
        for key, slug in _SLUGS.items():
            database.collection("tenants").insert(
                {
                    "_key": key,
                    "name": slug,
                    "slug": slug,
                    "tenant_type": "organization",
                    "status": "active",
                    "max_members": 10,
                    "owner_user_key": _USER.key,
                }
            )
            ArangoMembershipRepository(database).create(
                Membership(user_key=_USER.key or "", tenant_key=key, role=TenantRole.GROWER, is_active=True)
            )
        yield database
        system.delete_database(name)


@pytest.fixture
def db(database: Any) -> Any:
    """Tomato and pepper share one phase sequence; each has a growth phase ``vegetative`` with 18 h light."""
    for name in _CLEARED:
        database.collection(name).truncate()
    database.collection("phase_sequences").insert({"_key": "seq", "name": "shared", "is_system": True})
    database.collection("phase_definitions").insert(
        {"_key": "def-veg", "name": "vegetative", "typical_duration_days": 30}
    )
    database.collection("phase_sequence_entries").insert(
        {"_key": "e-veg", "phase_sequence_key": "seq", "phase_definition_key": "def-veg", "sequence_order": 1}
    )
    for species in ("tomato", "pepper"):
        _species(database, species)
    return database


@pytest.fixture(scope="module")
def client(database: Any) -> TestClient:
    app = FastAPI()
    app.include_router(phases_router, prefix="/api/v1")
    app.include_router(targets_router, prefix="/api/v1/t/{tenant_slug}")
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: _USER
    return TestClient(app)


def _species(db: Any, key: str, *, tenant: str = "") -> None:
    db.collection("species").insert(
        {
            "_key": key,
            "scientific_name": f"Planta {key}",
            "scientific_name_normalized": f"planta {key}",
            "tenant_key": tenant,
        }
    )
    db.collection("lifecycle_configs").insert({"_key": f"lc-{key}", "species_key": key})
    db.collection("growth_phases").insert(
        {
            "_key": f"gp-{key}",
            "name": "vegetative",
            "lifecycle_key": f"lc-{key}",
            "typical_duration_days": 30,
            "sequence_order": 1,
        }
    )
    db.collection("requirement_profiles").insert(
        {
            "_key": f"rp-{key}",
            "phase_key": f"gp-{key}",
            "photoperiod_hours": 18.0,
            "photoperiod_source": "generated",
            "irrigation_volume_ml_per_plant": 777,
        }
    )
    for edges, source, target in (
        ("has_lifecycle", f"species/{key}", f"lifecycle_configs/lc-{key}"),
        ("consists_of", f"lifecycle_configs/lc-{key}", f"growth_phases/gp-{key}"),
        ("requires_profile", f"growth_phases/gp-{key}", f"requirement_profiles/rp-{key}"),
        ("has_phase_sequence", f"species/{key}", "phase_sequences/seq"),
    ):
        db.collection(edges).insert({"_from": source, "_to": target})


def _plant(db: Any, key: str, species: str, phase_key: str, *, tenant: str = _TENANT) -> str:
    db.collection("plant_instances").insert(
        {
            "_key": key,
            "instance_id": key,
            "tenant_key": tenant,
            "species_key": species,
            "location_key": f"bed-{tenant}",
            "planted_on": "2026-05-01",
            "removed_on": None,
            "current_phase_key": phase_key,
        }
    )
    return key


def _set(client: TestClient, values: dict[str, Any], *, species: str = "tomato", tenant: str = _TENANT):
    response = client.patch(
        f"/api/v1/t/{_SLUGS[tenant]}/species/{species}/phase-targets/phase",
        params={"phase_name": "vegetative"},
        json=values,
    )
    assert response.status_code == 200, response.text
    return response.json()


def _hours(client: TestClient, db: Any, plant: str, *, tenant: str = _TENANT) -> tuple[float, str]:
    """``(hours, origin)`` on the plant page; the profile beside it and the planner must state the same."""
    response = client.get(
        f"/api/v1/plant-instances/{plant}/phases/current/targets", headers={ACTIVE_TENANT_HEADER: _SLUGS[tenant]}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    target = body["climate"]["targets"]["photoperiod_hours"]
    if body["requirement_profile"] is not None:
        assert body["requirement_profile"]["photoperiod_hours"] == target["value"]
    rows = ArangoGardenPlanRepository(db).load_location_photoperiods(f"bed-{tenant}", tenant_key=tenant)
    (row,) = [row for row in rows if row.plant_key == plant]
    assert row.photoperiod_hours == target["value"], "the planner and the page disagree"
    if target["source"] == "garden":
        assert row.photoperiod_source is PhotoperiodSource.SOURCED
    return target["value"], target["source"]


def test_an_own_value_reaches_every_plant_of_the_species_in_the_phase_and_no_other(client: TestClient, db: Any) -> None:
    on_sequence = _plant(db, "p-seq", "tomato", "e-veg")
    on_growth_phase = _plant(db, "p-legacy", "tomato", "gp-tomato")
    other_species = _plant(db, "p-pepper", "pepper", "e-veg")
    other_garden = _plant(db, "p-other", "tomato", "e-veg", tenant=_OTHER)
    catalogue = db.collection("requirement_profiles").get("rp-tomato")

    _set(client, {"photoperiod_hours": 16})

    assert _hours(client, db, on_sequence) == (16, "garden")
    assert _hours(client, db, on_growth_phase) == (16, "garden")
    assert _hours(client, db, other_species) == (18, "catalogue")
    assert _hours(client, db, other_garden, tenant=_OTHER) == (18, "catalogue")
    assert db.collection("requirement_profiles").get("rp-tomato") == catalogue, "the catalogue changed"


def test_a_reset_returns_to_the_current_catalogue_value_and_removes_the_record(client: TestClient, db: Any) -> None:
    plant = _plant(db, "p1", "tomato", "e-veg")
    _set(client, {"photoperiod_hours": 16, "co2_ppm": 900})
    db.collection("requirement_profiles").update({"_key": "rp-tomato", "photoperiod_hours": 17.0})

    _set(client, {"photoperiod_hours": None})
    assert _hours(client, db, plant) == (17, "catalogue")
    (stored,) = db.collection("garden_phase_targets").all()
    assert "photoperiod_hours" not in stored
    assert stored["co2_ppm"] == 900

    _set(client, {"co2_ppm": None})
    assert db.collection("garden_phase_targets").count() == 0


def test_an_own_value_applies_without_a_catalogue_value(client: TestClient, db: Any) -> None:
    plant = _plant(db, "p1", "tomato", "e-veg")
    db.collection("requires_profile").truncate()
    _set(client, {"photoperiod_hours": 14})

    assert _hours(client, db, plant) == (14, "garden")


def test_a_renamed_phase_leaves_the_value_listed_without_effect_and_removable(client: TestClient, db: Any) -> None:
    plant = _plant(db, "p1", "tomato", "e-veg")
    _set(client, {"photoperiod_hours": 16})
    db.collection("phase_definitions").update({"_key": "def-veg", "name": "leafy"})
    db.collection("growth_phases").update({"_key": "gp-tomato", "name": "leafy"})

    assert _hours(client, db, plant) == (18, "catalogue")
    (orphan,) = client.get("/api/v1/t/garden/species/tomato/phase-targets").json()["phases"]
    assert (orphan["phase_name"], orphan["phase_exists"]) == ("vegetative", False)

    _set(client, {"photoperiod_hours": None})
    assert client.get("/api/v1/t/garden/species/tomato/phase-targets").json() == {"phases": []}


def test_a_species_that_is_no_longer_granted_loses_the_own_value_too(client: TestClient, db: Any) -> None:
    _species(db, "secret", tenant=_OTHER)
    grant = db.collection("tenant_has_access").insert({"_from": f"tenants/{_TENANT}", "_to": "species/secret"})
    plant = _plant(db, "p1", "secret", "e-veg")
    _set(client, {"photoperiod_hours": 16}, species="secret")
    assert _hours(client, db, plant) == (16, "garden")

    db.collection("tenant_has_access").delete(grant["_key"])

    assert _hours(client, db, plant) == (None, "none")
    assert client.get("/api/v1/t/garden/species/secret/phase-targets").status_code == 404


def test_values_of_a_species_that_is_no_longer_granted_can_be_reset_but_not_set(client: TestClient, db: Any) -> None:
    _species(db, "secret", tenant=_OTHER)
    grant = db.collection("tenant_has_access").insert({"_from": f"tenants/{_TENANT}", "_to": "species/secret"})
    _set(client, {"photoperiod_hours": 16}, species="secret")
    db.collection("tenant_has_access").delete(grant["_key"])

    url = "/api/v1/t/garden/species/secret/phase-targets/phase"
    refused = client.patch(url, params={"phase_name": "vegetative"}, json={"photoperiod_hours": 15})
    assert refused.status_code == 404
    answer = _set(client, {"photoperiod_hours": None}, species="secret")

    assert answer["has_catalogue_profile"] is False, "the reset showed the other garden's catalogue values"
    assert db.collection("garden_phase_targets").count() == 0


def test_a_species_bound_to_another_sequence_leaves_the_value_of_the_old_phase_without_effect(
    client: TestClient, db: Any
) -> None:
    db.collection("consists_of").delete_match({"_from": "lifecycle_configs/lc-tomato"})
    plant = _plant(db, "p1", "tomato", "e-veg")
    _set(client, {"photoperiod_hours": 16})
    assert _hours(client, db, plant) == (16, "garden")

    db.collection("phase_sequences").insert({"_key": "seq-2", "name": "other", "is_system": True})
    db.collection("phase_definitions").insert({"_key": "def-leaf", "name": "leafy", "typical_duration_days": 30})
    db.collection("phase_sequence_entries").insert(
        {"_key": "e-leaf", "phase_sequence_key": "seq-2", "phase_definition_key": "def-leaf", "sequence_order": 1}
    )
    db.collection("has_phase_sequence").update_match({"_from": "species/tomato"}, {"_to": "phase_sequences/seq-2"})

    assert _hours(client, db, plant) == (None, "none")


def test_two_members_writing_at_once_keep_both_values(database: Any, db: Any) -> None:
    repo = ArangoGardenPhaseTargetRepository(database)
    changes: list[dict[str, Any]] = [{"photoperiod_hours": 16.0}, {"co2_ppm": 900}, {"humidity_day_percent": 60}]
    start = Barrier(len(changes))

    def write(change: dict[str, Any]) -> None:
        start.wait()
        repo.change("tomato", "vegetative", change, tenant_key=_TENANT)

    with ThreadPoolExecutor(len(changes)) as pool:
        list(pool.map(write, changes))

    (stored,) = repo.list_for_species("tomato", tenant_key=_TENANT)
    assert (stored.photoperiod_hours, stored.co2_ppm, stored.humidity_day_percent) == (16.0, 900, 60)


_BROKEN = {
    "below its limit": {"vpd_target_kpa": -1},
    "not a number": {"co2_ppm": "much"},
    "two statements about the VPD": {"vpd_target_kpa": 1.1, "no_vpd_target": True},
}


def _break(db: Any, values: dict[str, Any]) -> None:
    db.collection("garden_phase_targets").update_match({"species_key": "tomato"}, values)


@pytest.mark.parametrize("broken", _BROKEN.values(), ids=_BROKEN.keys())
@pytest.mark.parametrize("names_the_field", [True, False], ids=["same field", "other field"])
def test_an_unreadable_record_is_repaired_by_a_new_value(
    client: TestClient, db: Any, broken: dict[str, Any], names_the_field: bool
) -> None:
    """F-60: stored by hand or by an older version. What was valid stays; what was not is set again or reset."""
    _set(client, {"photoperiod_hours": 16})
    db.collection("garden_phase_targets").update_match({"species_key": "tomato"}, broken)
    url = "/api/v1/t/garden/species/tomato/phase-targets"
    field = next(iter(broken))

    shown = client.get(f"{url}/phase", params={"phase_name": "vegetative"})
    listed = client.get(url)
    assert (shown.status_code, listed.status_code) == (200, 200)
    assert shown.json()["targets"]["photoperiod_hours"]["value"] == 16
    assert shown.json()["targets"][field]["source"] != "garden"

    change = {field: 1} if names_the_field else {"humidity_day_percent": 55}
    _set(client, change)

    (row,) = db.collection("garden_phase_targets").all()
    own = {name: row[name] for name in row if name in (*TARGET_FIELDS, "no_vpd_target")}
    assert own == {"photoperiod_hours": 16, **change}
    assert _hours(client, db, _plant(db, "p1", "tomato", "gp-tomato")) == (16, "garden")


@pytest.mark.parametrize("broken", _BROKEN.values(), ids=_BROKEN.keys())
def test_the_plant_page_opens_with_an_unreadable_record_and_saving_repairs_it(
    client: TestClient, db: Any, broken: dict[str, Any]
) -> None:
    """The dialog that sets the value again is opened from that page, so the page must not fail over the record."""
    plant = _plant(db, "p1", "tomato", "gp-tomato")
    _set(client, {"photoperiod_hours": 16})
    _break(db, broken)

    assert _hours(client, db, plant) == (16, "garden")
    _set(client, {"humidity_day_percent": 55})

    (row,) = db.collection("garden_phase_targets").all()
    assert not broken.keys() & row.keys()
    assert _hours(client, db, plant) == (16, "garden")


def test_the_page_and_the_planner_agree_on_light_hours_that_are_not_valid(client: TestClient, db: Any) -> None:
    plant = _plant(db, "p1", "tomato", "gp-tomato")
    _set(client, {"photoperiod_hours": 16})
    _break(db, {"photoperiod_hours": 99})
    assert _hours(client, db, plant) == (18, "catalogue")


@pytest.mark.parametrize(
    "change",
    [{"humidity_day_percent": 55}, {"humidity_day_percent": None}, {"temperature_night_c": 31}],
    ids=["sets another field", "resets another field", "sets the night"],
)
def test_a_reset_that_leaves_a_night_warmer_than_the_day_is_refused(
    client: TestClient, db: Any, change: dict[str, Any]
) -> None:
    """Own day 99 is not valid; without it the catalogue's 25 stands beside the own night of 30."""
    db.collection("requirement_profiles").update({"_key": "rp-tomato", "temperature_day_c": 25.0})
    _set(client, {"temperature_day_c": 32, "temperature_night_c": 30})
    _break(db, {"temperature_day_c": 99})
    (before,) = db.collection("garden_phase_targets").all()
    url = "/api/v1/t/garden/species/tomato/phase-targets/phase"

    refused = client.patch(url, params={"phase_name": "vegetative"}, json=change)

    assert refused.status_code == 422, refused.text
    (detail,) = refused.json()["details"]
    night = change.get("temperature_night_c", 30)
    assert (detail["code"], detail["value"], detail["reference_value"]) == ("NIGHT_NOT_COOLER", night, 25)
    assert detail["reason"] == f"The night ({night} °C, garden) must be cooler than the day (25 °C, catalogue)."
    assert db.collection("garden_phase_targets").all().next() == before

    _set(client, {**change, "temperature_night_c": 18})
    (row,) = db.collection("garden_phase_targets").all()
    assert (row.get("temperature_day_c"), row["temperature_night_c"]) == (None, 18)


def test_a_reset_removes_an_unreadable_record(client: TestClient, db: Any) -> None:
    _set(client, {"vpd_target_kpa": 1.2})
    db.collection("garden_phase_targets").update_match({"species_key": "tomato"}, {"vpd_target_kpa": -1})
    _set(client, {"photoperiod_hours": None})
    assert db.collection("garden_phase_targets").count() == 0


def test_a_repair_keeps_the_value_another_member_sets_meanwhile(database: Any, db: Any, monkeypatch) -> None:
    repo = ArangoGardenPhaseTargetRepository(database)
    repo.change("tomato", "vegetative", {"vpd_target_kpa": 1.2}, tenant_key=_TENANT)
    records = db.collection("garden_phase_targets")
    records.update_match({"species_key": "tomato"}, {"vpd_target_kpa": -1})
    write = repo._write

    def then_another_member_repairs(*args: Any) -> dict[str, Any]:
        row = write(*args)
        if row["vpd_target_kpa"] == -1:
            records.update({"_key": row["_key"], "vpd_target_kpa": 0.9})
        return row

    monkeypatch.setattr(repo, "_write", then_another_member_repairs)
    stored = repo.change("tomato", "vegetative", {"co2_ppm": 900}, tenant_key=_TENANT)

    assert stored is not None
    assert (stored.vpd_target_kpa, stored.co2_ppm) == (0.9, 900)


def test_the_repository_refuses_a_field_that_is_no_target(database: Any, db: Any) -> None:
    with pytest.raises(ValueError, match="tenant_key"):
        ArangoGardenPhaseTargetRepository(database).change(
            "tomato", "vegetative", {"tenant_key": _OTHER}, tenant_key=_TENANT
        )


def test_the_own_targets_of_a_deleted_species_go_with_it(client: TestClient, db: Any) -> None:
    _species(db, "mine", tenant=_TENANT)
    _set(client, {"photoperiod_hours": 16}, species="mine")
    _set(client, {"photoperiod_hours": 15})

    get_species_service().delete_species(
        "mine", tenant_key=_TENANT, caller_role=TenantRole.LEAD, is_platform_admin=False
    )

    assert [row["species_key"] for row in db.collection("garden_phase_targets").all()] == ["tomato"]


def test_the_watering_suggestion_still_reads_the_catalogues_volume(client: TestClient, db: Any) -> None:
    _plant(db, "p1", "tomato", "gp-tomato")
    before = get_watering_service().suggest_volume("p1", tenant_key=_TENANT)
    _set(client, {"photoperiod_hours": 16})
    after = get_watering_service().suggest_volume("p1", tenant_key=_TENANT)

    assert (before.volume_ml, before.source) == (777, "phase_requirement_profile")
    assert after == before


@pytest.mark.parametrize(
    "broken",
    [*_BROKEN.values(), {"temperature_day_c": 99}, {"humidity_day_percent": -5}, {"photoperiod_hours": 99}],
    ids=[*_BROKEN.keys(), "day temperature", "day humidity", "light hours"],
)
def test_an_unreadable_own_value_never_gives_more_water(client: TestClient, db: Any, broken: dict[str, Any]) -> None:
    """The volume is the catalogue's, and no own value has a part in it: not more than with a hot, dry own climate,
    and not more than without own values."""
    _plant(db, "p1", "tomato", "gp-tomato")
    without_own = get_watering_service().suggest_volume("p1", tenant_key=_TENANT)
    _set(client, {"temperature_day_c": 34, "humidity_day_percent": 30})
    with_valid = get_watering_service().suggest_volume("p1", tenant_key=_TENANT)
    _break(db, broken)

    suggested = get_watering_service().suggest_volume("p1", tenant_key=_TENANT)

    assert suggested.volume_ml <= min(without_own.volume_ml, with_valid.volume_ml) == 777
    assert suggested.source == "phase_requirement_profile"
