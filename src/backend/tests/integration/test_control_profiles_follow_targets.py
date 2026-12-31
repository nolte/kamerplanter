"""F-60 (#3460): a control profile takes its targets from the garden - routes, services and AQL on a real ArangoDB.

What only the database decides is here: that linking a profile takes the stored targets out of the row, that a row from
before the rule is not touched, and that a profile whose species or phase went away breaks no list.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.actuators.tenant_router import router as actuators_router
from app.api.v1.phase_targets.tenant_router import router as targets_router
from app.common.auth import get_current_user
from app.common.enums import TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.domain.models.membership import Membership
from app.domain.models.user import User
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the link, the row and the targets are read by AQL"),
]

_USER = User.model_validate({"_key": "u-lead", "email": "lead@example.com", "display_name": "Lead"})
_TENANT, _OTHER = "t-garden", "t-other"
_SLUGS = {_TENANT: "garden", _OTHER: "other"}
_CLEARED = (
    "species",
    "lifecycle_configs",
    "growth_phases",
    "requirement_profiles",
    "has_lifecycle",
    "consists_of",
    "requires_profile",
    "tenant_has_access",
    "garden_phase_targets",
    "phase_control_profiles",
    "location_profile",
)
_LINK = {"species_key": "tomato", "phase_name": "vegetative"}
_TARGETS = {
    "target_photoperiod_hours": 18.0,
    "target_light_ppfd": 600,
    "target_temperature_day_c": 26.0,
    "target_temperature_night_c": 20.0,
    "target_humidity_day_percent": 65,
    "target_humidity_night_percent": 70,
    "target_vpd_kpa": 1.0,
    "co2_enrichment_ppm": 800,
}
#: A row as the version before F-60 stored it.
_OLD_ROW = {
    "_key": "old",
    "tenant_key": _TENANT,
    "name": "Indoor veg",
    **_TARGETS,
    "target_light_dimmer_percent": 75.0,
    "co2_only_during_lights_on": True,
    "photoperiod_is_critical": False,
    "irrigation_frequency_per_day": 3,
    "transition_days": 7,
    "is_template": True,
    "notes": "Mine",
    "created_at": "2026-05-01T00:00:00+00:00",
    "updated_at": "2026-05-01T00:00:00+00:00",
}


@pytest.fixture(scope="module")
def database():  # type: ignore[no-untyped-def]
    name = run_database_name("control_profiles")
    with pytest.MonkeyPatch.context() as patch:
        system, database = create_database(name)
        bind_database(patch, database)
        database.collection("users").insert(
            {"_key": _USER.key, "email": _USER.email, "display_name": "Lead", "is_active": True}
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
                Membership(user_key=_USER.key or "", tenant_key=key, role=TenantRole.LEAD, is_active=True)
            )
            database.collection("sites").insert(
                {"_key": f"site-{slug}", "tenant_key": key, "name": slug, "type": "indoor"}
            )
            database.collection("locations").insert(
                {"_key": f"tent-{slug}", "site_key": f"site-{slug}", "name": "Tent", "area_m2": 1.0}
            )
        yield database
        system.delete_database(name)


@pytest.fixture
def db(database: Any) -> Any:
    for name in _CLEARED:
        database.collection(name).truncate()
    _species(database, "tomato")
    return database


@pytest.fixture(scope="module")
def client(database: Any) -> TestClient:
    app = FastAPI()
    app.include_router(actuators_router, prefix="/api/v1/t/{tenant_slug}")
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
    db.collection("has_lifecycle").insert({"_from": f"species/{key}", "_to": f"lifecycle_configs/lc-{key}"})
    _phase(db, key, "vegetative", 1)


def _phase(db: Any, species: str, name: str, order: int, **profile: Any) -> None:
    key = f"{species}-{name}"
    db.collection("growth_phases").insert(
        {
            "_key": key,
            "name": name,
            "lifecycle_key": f"lc-{species}",
            "typical_duration_days": 30,
            "sequence_order": order,
        }
    )
    db.collection("requirement_profiles").insert(
        {"_key": key, "phase_key": key, "photoperiod_hours": 18.0, "vpd_target_kpa": 1.1, "co2_ppm": 400, **profile}
    )
    db.collection("consists_of").insert({"_from": f"lifecycle_configs/lc-{species}", "_to": f"growth_phases/{key}"})
    db.collection("requires_profile").insert({"_from": f"growth_phases/{key}", "_to": f"requirement_profiles/{key}"})


def _call(client: TestClient, method: str, path: str = "", *, tenant: str = _TENANT, **kwargs: Any) -> Any:
    return client.request(method, f"/api/v1/t/{_SLUGS[tenant]}/phase-control-profiles{path}", **kwargs)


def _created(client: TestClient, **fields: Any) -> dict[str, Any]:
    response = _call(client, "POST", json={"name": "Veg", **_LINK, **fields})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def _set(client: TestClient, values: dict[str, Any]) -> None:
    response = client.patch(
        "/api/v1/t/garden/species/tomato/phase-targets/phase", params={"phase_name": "vegetative"}, json=values
    )
    assert response.status_code == 200, response.text


def _row(db: Any, key: str) -> dict[str, Any]:
    return {k: v for k, v in db.collection("phase_control_profiles").get(key).items() if k not in ("_id", "_rev")}


def _key(profile: dict[str, Any]) -> str:
    return str(profile.get("_key") or profile["key"])


def test_a_linked_profile_states_what_the_garden_wants_now(db: Any, client: TestClient) -> None:
    created = _created(client, transition_days=7, target_light_dimmer_percent=80)
    assert (created["is_linked"], created["problems"]) == (True, [])
    assert (created["target_photoperiod_hours"], created["target_vpd_kpa"]) == (18.0, 1.1)
    assert (created["co2_enrichment_ppm"], created["transition_days"]) == (400, 7)

    _set(client, {"photoperiod_hours": 16.0, "no_vpd_target": True})

    found = _call(client, "GET", f"/{_key(created)}").json()
    assert (found["target_photoperiod_hours"], found["target_vpd_kpa"], found["problems"]) == (16.0, None, [])
    assert _call(client, "GET").json() == [found]
    assert not _TARGETS.keys() & _row(db, _key(created)).keys(), "no second set of targets is stored"


def test_a_profile_from_before_stays_as_it_is(db: Any, client: TestClient) -> None:
    db.collection("phase_control_profiles").insert(_OLD_ROW)

    found = _call(client, "GET", "/old").json()

    assert (found["is_linked"], found["species_key"], found["problems"]) == (False, None, [])
    assert {name: found[name] for name in _TARGETS} == _TARGETS
    assert _call(client, "GET").json() == [found]
    applied = _call(client, "POST", "/old/apply", json={"location_key": "tent-garden"})
    assert applied.status_code == 200, applied.text
    assert _row(db, "old") == _OLD_ROW, "reading and applying write nothing to the row"

    # What a script does that reads the profile, changes a target and sends everything back.
    updated = _call(client, "PUT", "/old", json={**found, "target_light_ppfd": 700, "notes": None})
    assert updated.status_code == 200, updated.text
    assert _row(db, "old") | {"updated_at": ""} == {**_OLD_ROW, "target_light_ppfd": 700, "updated_at": ""}
    assert _call(client, "DELETE", "/old").status_code == 204
    assert _call(client, "GET").json() == []


def test_linking_takes_the_stored_targets_out_of_the_row(db: Any, client: TestClient) -> None:
    db.collection("phase_control_profiles").insert(_OLD_ROW)

    linked = _call(client, "PUT", "/old", json=_LINK)

    assert linked.status_code == 200, linked.text
    device = {name: value for name, value in _OLD_ROW.items() if name not in _TARGETS}
    assert _row(db, "old") | {"updated_at": ""} == {**device, **_LINK, "updated_at": ""}
    found = _call(client, "GET", "/old").json()
    assert found == linked.json()
    assert (found["is_linked"], found["target_vpd_kpa"], found["target_light_dimmer_percent"]) == (True, 1.1, 75.0)
    assert _call(client, "GET").json() == [found]


@pytest.mark.parametrize("value", [None, "given"])
@pytest.mark.parametrize("name", list(_TARGETS))
def test_a_linked_profile_refuses_every_target(db: Any, client: TestClient, name: str, value: str | None) -> None:
    key = _key(_created(client))
    before = _row(db, key)

    refused = _call(client, "PUT", f"/{key}", json={name: _TARGETS[name] if value else None, "name": "New"})

    assert refused.status_code == 422, refused.text
    assert [detail["field"] for detail in refused.json()["details"]] == [name]
    assert "phase-targets" in refused.json()["message"]
    assert _row(db, key) == before


@pytest.mark.parametrize("name", list(_LINK))
def test_the_link_is_not_removed(db: Any, client: TestClient, name: str) -> None:
    key = _key(_created(client))
    refused = _call(client, "PUT", f"/{key}", json={name: None, "name": "New"})
    assert refused.status_code == 422, refused.text
    assert _row(db, key)["name"] == "Veg"


@pytest.mark.parametrize("name", list(_LINK))
def test_half_a_link_is_refused_for_a_profile_from_before(db: Any, client: TestClient, name: str) -> None:
    db.collection("phase_control_profiles").insert(_OLD_ROW)
    refused = _call(client, "PUT", "/old", json={name: _LINK[name]})
    assert refused.status_code == 422, refused.text
    assert _row(db, "old") == _OLD_ROW


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        (_TARGETS, {*_LINK, *_TARGETS}),  # what scripts send today
        ({"phase_name": "vegetative"}, {"species_key"}),
        ({"species_key": "tomato"}, {"phase_name"}),
        ({}, {*_LINK}),
        ({**_LINK, "target_light_ppfd": None}, {"target_light_ppfd"}),
        ({**_LINK, "target_temperature_night_c": -3}, {"target_temperature_night_c"}),
    ],
)
def test_a_new_profile_names_species_and_phase(
    db: Any, client: TestClient, body: dict[str, Any], fields: set[str]
) -> None:
    refused = _call(client, "POST", json={"name": "Veg", **body})
    assert refused.status_code == 422, refused.text
    assert {detail["field"] for detail in refused.json()["details"]} == fields
    assert "phase-targets" in refused.json()["message"]
    assert db.collection("phase_control_profiles").count() == 0


def test_a_target_the_profile_does_not_accept(db: Any, client: TestClient) -> None:
    _phase(db, "tomato", "rest", 2, temperature_day_c=5.0, temperature_night_c=0.0)
    refused = _call(client, "POST", json={"name": "Rest", **_LINK, "phase_name": "rest"})
    assert refused.status_code == 422, refused.text
    assert [(d["field"], d["value"]) for d in refused.json()["details"]] == [("target_temperature_night_c", 0.0)]
    assert db.collection("phase_control_profiles").count() == 0


@pytest.mark.parametrize("cause", ["target", "phase", "grant", "species"])
def test_a_profile_that_broke_later_breaks_no_list(db: Any, client: TestClient, cause: str) -> None:
    _phase(db, "tomato", "flowering", 2)
    _species(db, "borrowed", tenant=_OTHER)
    grant = db.collection("tenant_has_access").insert({"_from": f"tenants/{_TENANT}", "_to": "species/borrowed"})
    _set(client, {"photoperiod_hours": 16.0})
    link = {"species_key": "borrowed"} if cause in ("grant", "species") else {}
    broken = _key(_created(client, name="A", **link))
    _created(client, name="B", phase_name="flowering")
    expected: tuple[str, float | None]
    if cause == "target":
        db.collection("requirement_profiles").update(
            {"_key": "tomato-vegetative", "temperature_day_c": 33.0, "temperature_night_c": 20.0}
        )
        expected = ("day_too_warm", 16.0)
    elif cause == "phase":
        # The garden's own values for the phase stay stored; they must not apply.
        db.collection("growth_phases").update({"_key": "tomato-vegetative", "name": "growing"})
        expected = ("phase_not_found", None)
    else:
        db.collection("tenant_has_access").delete(grant["_key"])
        if cause == "species":
            db.collection("species").delete("borrowed")
        expected = ("species_not_available", None)

    listed = _call(client, "GET")

    assert listed.status_code == 200, listed.text
    first, second = listed.json()
    assert (first["problems"][0]["code"], first["target_photoperiod_hours"]) == expected
    assert (second["problems"], second["target_photoperiod_hours"]) == ([], 18.0)
    assert _call(client, "GET", f"/{broken}").json() == first
    assert _call(client, "POST", f"/{broken}/apply", json={"location_key": "tent-garden"}).status_code == 422
    assert db.collection("location_profile").count() == 0
    fixed = _call(client, "PUT", f"/{broken}", json={**_LINK, "phase_name": "flowering"})
    assert (fixed.status_code, fixed.json()["problems"]) == (200, [])
    assert _call(client, "DELETE", f"/{broken}").status_code == 204


def test_foreign_species_phases_and_profiles_are_not_found(db: Any, client: TestClient) -> None:
    _species(db, "secret", tenant=_OTHER)
    key = _key(_created(client))
    before = _row(db, key)
    for link in ({"species_key": "secret"}, {"species_key": "unknown"}, {"phase_name": "ripening"}):
        assert _call(client, "POST", json={"name": "x", **_LINK, **link}).status_code == 404, link
        assert _call(client, "PUT", f"/{key}", json=link).status_code == 404, link
    assert _call(client, "GET", f"/{key}", tenant=_OTHER).status_code == 404
    assert _call(client, "PUT", f"/{key}", tenant=_OTHER, json={"name": "x"}).status_code == 404
    assert _call(client, "PUT", f"/{key}", tenant=_OTHER, json=_LINK).status_code == 404
    applied = _call(client, "POST", f"/{key}/apply", tenant=_OTHER, json={"location_key": "tent-other"})
    assert applied.status_code == 404
    assert _call(client, "DELETE", f"/{key}", tenant=_OTHER).status_code == 404
    assert _call(client, "GET", tenant=_OTHER).json() == []
    assert db.collection("phase_control_profiles").count() == 1
    assert _row(db, key) == before


def test_every_device_setting_can_be_changed(db: Any, client: TestClient) -> None:
    key = _key(_created(client))
    settings = {
        "target_light_dimmer_percent": 50.0,
        "co2_only_during_lights_on": False,
        "co2_min_ppfd_threshold": 200,
        "target_dli_mol": 38.0,
        "photoperiod_is_critical": True,
        "dif_target_c": 6.0,
        "irrigation_frequency_per_day": 3,
        "irrigation_duration_seconds": 180,
        "transition_days": 7,
        "is_template": True,
        "notes": "n",
    }
    updated = _call(client, "PUT", f"/{key}", json=settings)
    assert updated.status_code == 200, updated.text
    row = _row(db, key)
    assert {name: row[name] for name in settings} == settings
