"""F-55 acceptance-4 and acceptance-6: the platform admin sees and resolves duplicated shared catalogue rows."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.common.enums import SharedCatalogue
from app.data_access.arango import collections as col
from app.domain.engines.catalogue_identity import IDENTITY_FIELD, NATURAL_KEYS
from app.domain.engines.tenant_export_engine import TenantExportEngine
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database
from tests.support.shared_catalogue import GARDEN, Parents, catalogues, parents

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the list, the reference count and the cascade are AQL"),
]

PATH = "/api/v1/admin/catalogue-duplicates"
ADMIN, LEAD = "u_admin", "u_lead"
c = SharedCatalogue
RENAMED = [name for name in c if NATURAL_KEYS[name].resolved_by == "rename"]
REMOVED = [name for name in c if NATURAL_KEYS[name].resolved_by == "remove"]


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    name = run_database_name("catalogue_duplicates_admin")
    system, db = create_database(name)
    yield db
    system.delete_database(name)


@pytest.fixture
def db(database: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    for collection in database.collections():
        if not collection["system"]:
            database.collection(collection["name"]).truncate()
    for name in NATURAL_KEYS:
        for index in database.collection(name).indexes():
            if index["fields"] == [IDENTITY_FIELD]:
                database.collection(name).delete_index(index["id"])
    bind_database(monkeypatch, database)
    memberships = [
        {"user_key": ADMIN, "tenant_key": "platform", "role": "lead", "is_active": True},
        {"user_key": LEAD, "tenant_key": GARDEN, "role": "lead", "is_active": True, "admin_scopes": ["management"]},
    ]
    database.collection(col.MEMBERSHIPS).insert_many(memberships)
    return database


@pytest.fixture
def on(db: Any) -> Parents:
    return parents(db)


@pytest.fixture
def call(db: Any) -> Any:
    from app.api.v1.router import api_router
    from app.common.auth import get_current_user
    from app.common.error_handlers import app_error_handler
    from app.common.exceptions import KamerplanterError
    from app.domain.models.user import User

    acting = {"user": ADMIN}
    app = FastAPI()
    app.include_router(api_router)
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: User(
        _key=acting["user"], email="person@example.com", display_name="Person"
    )
    client = TestClient(app)

    def request(method: str, path: str = "", *, user: str = ADMIN, **kwargs: Any) -> Any:
        acting["user"] = user
        prefix = "" if path.startswith("/api/") else PATH
        return client.request(method, f"{prefix}{path}", **kwargs)

    return request


def _duplicate(db: Any, on: Parents, catalogue: SharedCatalogue, **changed: Any) -> tuple[str, str]:
    """Two shared rows of one name, as an installation from before the rule holds them."""
    rows = db.collection(catalogue)
    first = on.lifecycle if catalogue == c.LIFECYCLE_CONFIGS else catalogues(db, on)[catalogue].create("Eins").key
    copy = {k: v for k, v in rows.get(first).items() if not k.startswith("_")}
    if "sequence_order" in copy:
        copy["sequence_order"] = 900
    second = rows.insert({**copy, "created_at": "2099-01-01T00:00:00+00:00", **changed})["_key"]
    link = {
        c.PHASE_SEQUENCE_ENTRIES: [
            (col.SEQ_HAS_ENTRY, f"{col.PHASE_SEQUENCES}/{on.sequence}", None),
            (col.ENTRY_USES_DEFINITION, None, f"{col.PHASE_DEFINITIONS}/{on.definitions[0]}"),
        ],
        c.LIFECYCLE_CONFIGS: [(col.HAS_LIFECYCLE, f"{col.SPECIES}/{on.species}", None)],
        c.GROWTH_PHASES: [(col.CONSISTS_OF, f"{col.LIFECYCLE_CONFIGS}/{on.lifecycle}", None)],
    }
    for edge, start, end in link.get(catalogue, []):
        own = f"{catalogue}/{second}"
        db.collection(edge).insert({"_from": start or own, "_to": end or own})
    return first, second


def _edges_of(db: Any, *ids: str) -> list[str]:
    return [
        f"{name}: {edge['_from']} -> {edge['_to']}"
        for name in col.EDGE_COLLECTIONS
        for edge in db.collection(name).all()
        if edge["_from"] in ids or edge["_to"] in ids
    ]


def _garden_names(catalogue: SharedCatalogue, key: str) -> list[tuple[str, dict[str, Any]]]:
    """One row of a garden per declared field that can name a row of the catalogue."""
    found: list[tuple[str, dict[str, Any]]] = []
    for collection in TenantExportEngine.exported_collections():
        for path, reference in TenantExportEngine.COLLECTION_REFERENCES.get(collection, {}).items():
            if catalogue in reference.targets:
                found.append((collection, _nested(path, key)))
    found += [
        ("plant_instances", {field: key})
        for field, reference in TenantExportEngine.FIELD_REFERENCES.items()
        if catalogue in reference.targets
    ]
    return found


def _nested(path: str, key: str) -> dict[str, Any]:
    head, _, rest = path.partition(".")
    return {head: [_nested(rest, key)] if rest else key}


def test_the_list_shows_each_duplicate_with_its_differences_and_no_garden_row(db: Any, on: Parents, call: Any) -> None:
    keys = {name: _duplicate(db, on, name, notes="anders") for name in c}
    own = catalogues(db, on)[c.CULTIVARS].create_own
    assert own is not None
    own_key = own("Eins").key

    response = call("GET")

    assert response.status_code == 200, response.text
    groups = {group["catalogue"]: group for group in response.json()}
    assert list(groups) == [name.value for name in c]
    assert len(response.json()) == len(groups)
    for name, (first, second) in keys.items():
        group = groups[name]
        assert [row["key"] for row in group["rows"]] == [first, second], name
        assert group["rows"][1]["differences"]["notes"] == "anders", name
        assert not {"created_at", IDENTITY_FIELD, "shipped_as"} & set(group["rows"][0]["differences"]), name
        assert group["resolved_by"] == ("rename" if name in RENAMED else "remove")
    assert groups["cultivars"]["label"] == "Prima communis / Eins"
    assert groups["phase_sequence_entries"]["label"] == "parent / d_one"
    shown = {name: [part["display_name"] for part in groups[name]["label_parts"]] for name in c}
    assert shown["cultivars"] == ["", ""], "what is renamed is the name itself"
    assert shown["growth_phases"][0] == "", "a species is called by its botanical name"
    assert all(shown["phase_sequence_entries"])
    assert groups["lifecycle_configs"]["rows"][0]["dependents"] == 2
    assert own_key not in [row["key"] for group in groups.values() for row in group["rows"]]


def test_only_a_platform_admin_gets_in(db: Any, on: Parents, call: Any) -> None:
    before = {}
    for name in c:
        _, key = _duplicate(db, on, name)
        before[name] = db.collection(name).get(key)
        assert call("PATCH", f"/{name}/{key}", user=LEAD, json={"name": "Neu"}).status_code == 403
        assert call("DELETE", f"/{name}/{key}", user=LEAD).status_code == 403
    assert call("GET", user=LEAD).status_code == 403
    assert {name: db.collection(name).get(row["_key"]) for name, row in before.items()} == before


@pytest.mark.parametrize("catalogue", RENAMED)
def test_a_renamed_row_leaves_the_list(db: Any, on: Parents, call: Any, catalogue: SharedCatalogue) -> None:
    first, second = _duplicate(db, on, catalogue)
    before = db.collection(catalogue).get(second)

    taken = call("PATCH", f"/{catalogue}/{second}", json={"name": " EINS "})
    renamed = call("PATCH", f"/{catalogue}/{second}", json={"name": " Zwei "})

    assert renamed.status_code == 204, renamed.text
    assert taken.status_code == 204, "a row that already has the name may keep it in another spelling"
    assert call("GET").json() == []
    after = db.collection(catalogue).get(second)
    field = NATURAL_KEYS[catalogue].name_field
    assert after[field] == "Zwei"
    ignored = {field, "updated_at", "_rev", IDENTITY_FIELD}
    assert {k: v for k, v in after.items() if k not in ignored} == {k: v for k, v in before.items() if k not in ignored}
    back = call("PATCH", f"/{catalogue}/{second}", json={"name": "eins"})
    assert back.status_code == 409, back.text
    assert "Eins" in back.json()["message"]
    assert back.json()["details"][0]["existing"].endswith("Eins")
    assert first not in back.text


@pytest.mark.parametrize("catalogue", REMOVED)
def test_a_removed_row_takes_its_links_with_it(db: Any, on: Parents, call: Any, catalogue: SharedCatalogue) -> None:
    from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
    from app.domain.models.lifecycle import GrowthPhase
    from app.domain.models.phase import NutrientProfile, PhaseTransitionRule, RequirementProfile

    first, second = _duplicate(db, on, catalogue)
    gone = [f"{catalogue}/{second}"]
    phase = second if catalogue == c.GROWTH_PHASES else None
    lifecycles = ArangoLifecycleRepository(db)
    if catalogue == c.LIFECYCLE_CONFIGS:
        phase = lifecycles.create_phase(
            GrowthPhase(name="Zwei", lifecycle_key=second, typical_duration_days=7, sequence_order=1)
        ).key
        gone.append(f"{col.GROWTH_PHASES}/{phase}")
        db.collection(col.WORKFLOW_TEMPLATES).update({"_key": on.workflow, "lifecycle_key": second})
    kept = lifecycles.create_phase(
        GrowthPhase(name="Bleibt", lifecycle_key=on.lifecycle, typical_duration_days=7, sequence_order=8)
    )
    if phase:
        for owner in (phase, kept.key or ""):
            lifecycles.create_requirement_profile(RequirementProfile(phase_key=owner))
            lifecycles.create_nutrient_profile(NutrientProfile(phase_key=owner))
        lifecycles.create_transition_rule(PhaseTransitionRule(from_phase_key=phase, to_phase_key=kept.key or ""))

    response = call("DELETE", f"/{catalogue}/{second}")

    assert response.status_code == 204, response.text
    assert db.collection(catalogue).get(second) is None
    assert db.collection(catalogue).get(first) is not None
    assert _edges_of(db, *gone) == []
    for child in (col.REQUIREMENT_PROFILES, col.NUTRIENT_PROFILES, col.PHASE_TRANSITION_RULES):
        rows = list(db.collection(child).all())
        assert [row.get("phase_key") for row in rows] == ([kept.key] if phase and "profiles" in child else []), child
    assert db.collection(col.GROWTH_PHASES).get(kept.key) is not None
    assert db.collection(col.WORKFLOW_TEMPLATES).get(on.workflow).get("lifecycle_key") is None
    assert call("GET").json() == []
    last = call("DELETE", f"/{catalogue}/{first}")
    assert last.status_code == 409, last.text
    assert last.json()["details"][0]["code"] == "catalogue_entry_not_duplicated"
    assert db.collection(catalogue).get(first) is not None


@pytest.mark.parametrize("catalogue", REMOVED)
def test_a_row_a_garden_refers_to_is_not_removed(db: Any, on: Parents, call: Any, catalogue: SharedCatalogue) -> None:
    _, second = _duplicate(db, on, catalogue)
    referring = _garden_names(catalogue, second)
    assert referring
    for collection, fields in referring:
        row = db.collection(collection).insert({"tenant_key": GARDEN, "name": "Geheimer Garten", **fields})

        refused = call("DELETE", f"/{catalogue}/{second}")

        assert refused.status_code == 409, (collection, fields, refused.text)
        assert refused.json()["details"][0]["references"] == 1
        assert "Geheim" not in refused.text and GARDEN not in refused.text
        assert db.collection(catalogue).get(second) is not None
        db.collection(collection).delete(row)

    # An edge alone holds the row as well.
    if catalogue == c.GROWTH_PHASES:
        plant = db.collection(col.PLANT_INSTANCES).insert({"tenant_key": GARDEN})["_id"]
        edge = db.collection(col.CURRENT_PHASE).insert({"_from": plant, "_to": f"{catalogue}/{second}"})
        assert call("DELETE", f"/{catalogue}/{second}").status_code == 409
        db.collection(col.CURRENT_PHASE).delete(edge)
    if catalogue == c.LIFECYCLE_CONFIGS:
        phase = db.collection(col.GROWTH_PHASES).insert({"name": "Zwei", "lifecycle_key": second})["_key"]
        db.collection(col.PLANT_INSTANCES).insert({"tenant_key": GARDEN, "current_phase_key": phase})
        assert call("DELETE", f"/{catalogue}/{second}").status_code == 409
        db.collection(col.PLANT_INSTANCES).truncate()

    assert call("DELETE", f"/{catalogue}/{second}").status_code == 204


def _duplicate_with_phase(db: Any, on: Parents, catalogue: SharedCatalogue) -> tuple[str, str]:
    """A duplicated phase or lifecycle; only the second one has the phase name ``EINS``."""
    changed = {"name": "EINS"} if catalogue == c.GROWTH_PHASES else {}
    first, second = _duplicate(db, on, catalogue, **changed)
    if catalogue == c.LIFECYCLE_CONFIGS:
        phase = db.collection(col.GROWTH_PHASES).insert({"name": "EINS", "lifecycle_key": second})["_id"]
        db.collection(col.CONSISTS_OF).insert({"_from": f"{catalogue}/{second}", "_to": phase})
    return first, second


@pytest.mark.parametrize("catalogue", [c.GROWTH_PHASES, c.LIFECYCLE_CONFIGS])
def test_own_targets_hold_the_phase_their_name_would_lose(
    db: Any, on: Parents, call: Any, catalogue: SharedCatalogue
) -> None:
    """A garden's own targets name a phase by species and exact name (REQ-003 §3a), not by its key."""
    changed = {"name": "EINS"} if catalogue == c.GROWTH_PHASES else {}
    first, second = _duplicate(db, on, catalogue, **changed)
    phases = db.collection(col.GROWTH_PHASES)
    if catalogue == c.LIFECYCLE_CONFIGS:
        phase = phases.insert({"name": "EINS", "lifecycle_key": second})["_id"]
        db.collection(col.CONSISTS_OF).insert({"_from": f"{catalogue}/{second}", "_to": phase})
    before = {name: db.collection(name).count() for name in (catalogue, col.GROWTH_PHASES, col.CONSISTS_OF)}
    targets = db.collection(col.GARDEN_PHASE_TARGETS)
    own = {"tenant_key": GARDEN, "species_key": on.species, "co2_ppm": 900}
    kept = phases.get(first)["name"] if catalogue == c.GROWTH_PHASES else "Unbekannt"
    targets.insert({**own, "phase_name": kept})
    held = targets.insert({**own, "phase_name": "EINS"})

    refused = call("DELETE", f"/{catalogue}/{second}")

    assert refused.status_code == 409, refused.text
    assert refused.json()["details"][0]["references"] == 1
    assert GARDEN not in refused.text
    assert {name: db.collection(name).count() for name in before} == before, "nothing is removed on the way"
    targets.delete(held)
    assert call("DELETE", f"/{catalogue}/{second}").status_code == 204
    assert targets.count() == 1


@pytest.mark.parametrize("catalogue", [c.GROWTH_PHASES, c.LIFECYCLE_CONFIGS])
@pytest.mark.parametrize(
    ("collection", "naming"),
    [
        (col.PHASE_CONTROL_PROFILES, lambda name: {"phase_name": name}),
        (col.CULTIVARS, lambda name: {"phase_watering_overrides": {name: 4}}),
    ],
    ids=["control profile", "watering days of an own cultivar"],
)
def test_other_rows_hold_the_phase_their_name_would_lose(
    db: Any, on: Parents, call: Any, catalogue: SharedCatalogue, collection: str, naming: Any
) -> None:
    """F-60: a control profile and an own cultivar name a phase by species and name as well."""
    first, second = _duplicate_with_phase(db, on, catalogue)
    kept = db.collection(col.GROWTH_PHASES).get(first)["name"] if catalogue == c.GROWTH_PHASES else "Unbekannt"
    rows = db.collection(collection)
    own = {"tenant_key": GARDEN, "species_key": on.species}
    # Neither holds: a name that stays, and the name on another species.
    rows.insert({**own, "name": "Bleibt", **naming(kept)})
    rows.insert({**own, "name": "Andere", "species_key": "other", **naming("EINS")})
    held = rows.insert({**own, "name": "Geheim", **naming("EINS")})

    refused = call("DELETE", f"/{catalogue}/{second}")

    assert refused.status_code == 409, refused.text
    assert refused.json()["details"][0]["references"] == 1
    assert GARDEN not in refused.text and "Geheim" not in refused.text
    assert db.collection(catalogue).get(second) is not None
    rows.delete(held)
    assert call("DELETE", f"/{catalogue}/{second}").status_code == 204


@pytest.mark.parametrize("catalogue", [c.GROWTH_PHASES, c.LIFECYCLE_CONFIGS])
def test_a_shared_cultivar_holds_the_phase_of_its_watering_days(
    db: Any, on: Parents, call: Any, catalogue: SharedCatalogue
) -> None:
    """Its watering days would be lost without a word as well, and in every garden (F-60)."""
    _, second = _duplicate_with_phase(db, on, catalogue)
    cultivars = db.collection(col.CULTIVARS)
    shared = {"tenant_key": "", "name": "Geteilt", "species_key": on.species}
    held = cultivars.insert({**shared, "phase_watering_overrides": {"EINS": 4}})

    refused = call("DELETE", f"/{catalogue}/{second}")

    assert refused.status_code == 409, refused.text
    assert refused.json()["details"][0]["references"] == 1
    cultivars.delete(held)
    assert call("DELETE", f"/{catalogue}/{second}").status_code == 204


@pytest.mark.parametrize("catalogue", [c.GROWTH_PHASES, c.LIFECYCLE_CONFIGS])
@pytest.mark.parametrize(
    "waits",
    [{"trigger_phase": "EINS"}, {"trigger_phase": "Anders", "trigger_phase_override": "EINS"}],
    ids=["template's phase", "own phase"],
)
def test_a_dormant_task_holds_the_phase_that_wakes_it(
    db: Any, on: Parents, call: Any, catalogue: SharedCatalogue, waits: dict[str, str]
) -> None:
    """A phase change wakes it by the name of the phase; without that phase it would sleep for good (F-60)."""
    _, second = _duplicate_with_phase(db, on, catalogue)
    plants = db.collection(col.PLANT_INSTANCES)
    plants.insert({"_key": "p-here", "instance_id": "here", "tenant_key": GARDEN, "species_key": on.species})
    plants.insert(
        {
            "_key": "p-gone",
            "instance_id": "gone",
            "tenant_key": GARDEN,
            "species_key": on.species,
            "removed_on": "2026-01-01",
        }
    )
    plants.insert({"_key": "p-other", "instance_id": "other", "tenant_key": GARDEN, "species_key": "other"})
    dormant = {"tenant_key": GARDEN, "status": "dormant", "entity_type": "plant_instance", "entity_key": "p-here"}
    tasks = db.collection(col.TASKS)
    # None of them waits for the phase that goes.
    tasks.insert({**dormant, **waits, "status": "pending"})
    tasks.insert({**dormant, **waits, "entity_key": "p-gone"})
    tasks.insert({**dormant, **waits, "entity_key": "p-other"})
    tasks.insert({**dormant, "trigger_phase": "EINS", "trigger_phase_override": "Anders"})
    held = tasks.insert({**dormant, **waits, "name": "Geheim"})

    refused = call("DELETE", f"/{catalogue}/{second}")

    assert refused.status_code == 409, refused.text
    assert refused.json()["details"][0]["references"] == 1
    assert "Geheim" not in refused.text
    tasks.delete(held)
    assert call("DELETE", f"/{catalogue}/{second}").status_code == 204


def test_a_row_of_a_garden_and_the_wrong_way_to_resolve_are_refused(db: Any, on: Parents, call: Any) -> None:
    table = catalogues(db, on)
    own = {name: calls.create_own("Geheim").key for name, calls in table.items() if calls.create_own}
    for name, key in own.items():
        response = call("PATCH", f"/{name}/{key}", json={"name": "Neu"})
        assert response.status_code == 404, name
        assert "Geheim" not in response.text
    _, plan = _duplicate(db, on, c.NUTRIENT_PLANS)
    _, phase = _duplicate(db, on, c.GROWTH_PHASES)

    assert call("DELETE", f"/{c.NUTRIENT_PLANS}/{plan}").status_code == 422
    assert call("PATCH", f"/{c.GROWTH_PHASES}/{phase}", json={"name": "Neu"}).status_code == 422
    assert call("PATCH", f"/{c.NUTRIENT_PLANS}/{plan}", json={"name": "  "}).status_code == 422
    assert call("PATCH", f"/{c.NUTRIENT_PLANS}/{plan}", json={"name": "Neu", "notes": "x"}).status_code == 422
    assert call("DELETE", "/species/1").status_code == 422
    assert call("DELETE", f"/{c.GROWTH_PHASES}/unknown").status_code == 404


def test_a_garden_still_cannot_change_a_shared_plan(db: Any, on: Parents, call: Any) -> None:
    from app.common.dependencies import get_nutrient_plan_service
    from app.common.exceptions import KamerplanterError

    key, _ = _duplicate(db, on, c.NUTRIENT_PLANS)
    with pytest.raises(KamerplanterError):
        get_nutrient_plan_service().update_plan(key, {"name": "Gekapert"}, tenant_key=GARDEN)
    assert db.collection(col.NUTRIENT_PLANS).get(key)["name"] == "Eins"
