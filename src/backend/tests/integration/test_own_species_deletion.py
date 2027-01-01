"""F-62 (#3393, REQ-001 §3) - a garden's own species goes with everything it grows by, in one step.

The rows below a species name no garden. Left behind they belonged to nobody: no archive carried them and no garden's
deletion found them.
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date
from typing import Any

import pytest
import structlog

from app.common.enums import PlantingRunType, TenantRole
from app.common.exceptions import ForbiddenError, NotFoundError, SpeciesInUseError, WriteConflictError
from app.data_access.arango import own_species_deletion, species_use
from app.data_access.arango.garden_phase_target_repository import ArangoGardenPhaseTargetRepository
from app.data_access.arango.graph_repository import ArangoGraphRepository
from app.data_access.arango.nutrient_plan_repository import ArangoNutrientPlanRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.planting_reservation_repository import ArangoPlantingReservationRepository
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.data_access.arango.species_tree import NAMED_BY_FIELD
from app.data_access.arango.species_use import SPECIES_FIELDS, holding_species
from app.data_access.arango.transactions import stream_transaction
from app.domain.models.nutrient_plan import NutrientPlan
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.planting_reservation import MixedRunsWrite, MixedRunWrite, QuickPlantedPlant, QuickPlantWrite
from app.domain.models.planting_run import PlantDraft, PlantingRun, PlantingRunEntry
from app.domain.services.species_service import SpeciesService
from tests.integration.test_tenant_archive_own_species import _BELOW, _everything, _gone, _grow
from tests.integration.test_tenant_archive_shared_rows_stay import _POINTERS, _shared_species
from tests.integration.test_tenant_export_roundtrip import A, B, _seed_tenant, source  # noqa: F401 - a fixture
from tests.support.species_rows import naming

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the deletion is AQL over a real server"),
]


def _delete(db: Any, key: str, *, role: TenantRole = TenantRole.LEAD, admin: bool = False) -> bool:
    service = SpeciesService(
        ArangoSpeciesRepository(db), ArangoGraphRepository(db), garden_targets=ArangoGardenPhaseTargetRepository(db)
    )
    return service.delete_species(key, tenant_key=A, caller_role=role, is_platform_admin=admin)


def _own(db: Any) -> dict[str, str]:
    """An own species with its whole tree that nothing in the garden uses."""
    seeded = _seed_tenant(db, A)
    db.collection("species").insert(
        {
            "_key": "unused",
            "tenant_key": A,
            "scientific_name": "Nemini usui",
            "scientific_name_normalized": "nemini usui",
        }
    )
    return seeded | _grow(db, "unused") | {"species": "unused"}


def test_an_own_species_goes_with_everything_it_grows_by(source) -> None:  # noqa: F811
    _shared_species(source)
    before = _everything(source)
    _own(source)
    source.collection("garden_phase_targets").insert(
        {"tenant_key": A, "species_key": "unused", "phase_name": "vegetative", "photoperiod_hours": 16}
    )
    seeded = _everything(source)
    assert all(seeded[kind].keys() - before[kind].keys() for kind in _BELOW)

    assert _delete(source, "unused") is True

    after = _everything(source)
    assert {kind: after[kind] for kind in _BELOW} == {kind: before[kind] for kind in _BELOW}
    assert not source.collection("species").has("unused")
    targets = {row["species_key"] for row in source.collection("garden_phase_targets")}
    assert targets, "the garden's targets for its other species"
    assert "unused" not in targets
    left = {
        name: after[name].keys() - before[name].keys()
        for name in ("has_lifecycle", "consists_of", "next_phase", "governed_by", "requires_profile", "uses_nutrients")
    }
    assert not any(left.values()), left


@pytest.mark.parametrize("stamp", ["", A, B], ids=["shared", "own-garden", "another-garden"])
@pytest.mark.parametrize(("edge", "start", "kind"), _POINTERS)
def test_what_something_else_points_at_stays_and_is_named(source, edge, start, kind, stamp) -> None:  # noqa: F811
    own = _own(source)
    source.collection(start).insert(
        {
            "_key": "outside",
            "tenant_key": stamp,
            "scientific_name": "Extra hortum",
            "scientific_name_normalized": "extra",
        }
    )
    source.collection(edge).insert({"_from": f"{start}/outside", "_to": f"{kind}/{own[kind]}"})

    with structlog.testing.capture_logs() as logs:
        assert _delete(source, "unused") is True

    assert source.collection(kind).has(own[kind])
    assert not source.collection("species").has("unused")
    (named,) = [entry for entry in logs if entry["event"] == "species.deleted_rows_kept"]
    assert own[kind] in named["kept"][kind]


@pytest.mark.parametrize(("holder", "field", "kind"), NAMED_BY_FIELD)
def test_a_row_that_names_one_by_its_field_keeps_it(source, holder, field, kind) -> None:  # noqa: F811
    """No edge leads from a plant to the phase it stands in: the app writes the field alone."""
    own = _own(source)
    source.collection(holder).insert({"_key": "outside", "tenant_key": A, **naming(field, own[kind])})

    assert _delete(source, "unused") is True

    assert source.collection(kind).has(own[kind])


def test_a_kept_phase_keeps_what_hangs_on_it(source) -> None:  # noqa: F811
    own = _own(source)
    source.collection("plant_instances").update({"_key": own["plant"], "current_phase_key": own["growth_phases"]})

    _delete(source, "unused")

    for kind in ("requirement_profiles", "nutrient_profiles", "phase_transition_rules"):
        assert source.collection(kind).has(own[kind]), kind
    assert not source.collection("lifecycle_configs").has(own["lifecycle_configs"])
    assert not source.collection("harvest_indicators").has(own["harvest_indicators"])


def test_a_failure_part_way_deletes_nothing(source, monkeypatch) -> None:  # noqa: F811
    _own(source)
    before = _everything(source)
    remove, calls = own_species_deletion.remove_edges, []

    def fails_late(*args: Any) -> None:
        calls.append(args)
        if len(calls) == 12:
            raise RuntimeError("the connection is gone")
        remove(*args)

    monkeypatch.setattr(own_species_deletion, "remove_edges", fails_late)
    with pytest.raises(RuntimeError):
        _delete(source, "unused")
    assert _everything(source) == before


def test_a_shared_species_keeps_its_phases(source) -> None:  # noqa: F811
    """Other gardens' plants may stand in them; the platform admin's deletion stays what it was."""
    _shared_species(source)
    before = _everything(source)

    with pytest.raises(ForbiddenError):
        _delete(source, "sp-shared")
    assert _delete(source, "sp-shared", admin=True) is True

    assert _gone(before, _everything(source)) == {"species": {"sp-shared"}}


# ── while something names the species, it stays (#3505) ────────────────

_BLOCKING = sorted(place for place, field in SPECIES_FIELDS.items() if field.decision == "blocks")
_STAYING = sorted(place for place, field in SPECIES_FIELDS.items() if field.decision == "stays")


def _names_it(db: Any, collection: str, path: str, tenant: str) -> str:
    row = {"tenant_key": tenant, "name": "user", "instance_id": "user", **naming(path, "unused")}
    return str(db.collection(collection).insert(row)["_key"])


def _refusal(db: Any) -> dict[str, Any]:
    before = _everything(db)
    with pytest.raises(SpeciesInUseError) as refused:
        _delete(db, "unused")
    assert refused.value.status_code == 409
    assert _everything(db) == before, "a refusal changes nothing"
    (detail,) = refused.value.details
    assert detail["code"] == "catalogue_entry_in_use"
    return detail


@pytest.mark.parametrize("tenant", [A, B, ""], ids=["own-garden", "another-garden", "shared"])
def test_every_row_that_names_the_species_refuses_its_deletion(source, tenant) -> None:  # noqa: F811
    """One after the other in one database; only what belongs to the garden itself is named, by its kind."""
    _own(source)
    generic = {"field": "key", "reason": "it is still in use", "code": "catalogue_entry_in_use"}
    for collection, path in _BLOCKING:
        key = _names_it(source, collection, path, tenant)
        detail = _refusal(source)
        kind = SPECIES_FIELDS[collection, path].kind
        expected = {**generic, "reason": f"still used by: {kind}", "used_by": [kind]} if tenant == A else generic
        assert detail == expected, (collection, path)
        source.collection(collection).delete(key)
    assert _delete(source, "unused") is True


def test_only_the_kinds_of_the_own_garden_are_told(source) -> None:  # noqa: F811
    _own(source)
    for collection, tenant in (("plant_instances", A), ("planting_run_entries", A), ("succession_plans", B)):
        _names_it(source, collection, "species_key", tenant)
    assert _refusal(source)["used_by"] == ["planting_runs", "plants"]


def test_what_stays_does_not_stand_in_the_way(source) -> None:  # noqa: F811
    _own(source)
    rows = {collection: _names_it(source, collection, path, "") for collection, path in _STAYING}
    before = {name: source.collection(name).get(key) for name, key in rows.items()}
    assert _delete(source, "unused") is True
    assert {name: source.collection(name).get(key) for name, key in rows.items()} == before


def test_a_past_recognition_forgets_the_species_and_keeps_the_rest(source) -> None:  # noqa: F811
    _own(source)
    suggestions = [
        {"scientific_name": "Nemini usui", "score": 0.9, "matched_species_key": "unused"},
        {"scientific_name": "Alia", "score": 0.1, "matched_species_key": "sp-global"},
    ]
    key = source.collection("identification_requests").insert({"tenant_key": B, "results": suggestions})["_key"]
    assert _delete(source, "unused") is True
    left = source.collection("identification_requests").get(key)["results"]
    assert left == [{**suggestions[0], "matched_species_key": None}, suggestions[1]]


def test_what_is_asked_for_in_large_collections_has_an_index(source) -> None:  # noqa: F811
    for collection in ("plant_instances", "planting_run_entries", "care_events"):
        (path,) = [path for name, path in _BLOCKING if name == collection]
        assert any(index["fields"] == [path] for index in source.collection(collection).indexes()), collection


def test_a_shared_species_is_deleted_as_before(source) -> None:  # noqa: F811
    shared = _shared_species(source)
    source.collection("plant_instances").insert({"tenant_key": B, "instance_id": "p", "species_key": "sp-shared"})
    assert _delete(source, "sp-shared", admin=True) is True
    assert source.collection("growth_phases").has(shared["growth_phases"])


# ── a plant created at the same moment ─────────────────────────────────


def _plant(number: int = 1) -> PlantInstance:
    return PlantInstance(tenant_key=A, instance_id=f"late-{number}", species_key="unused", planted_on=date(2026, 5, 1))


def _run_with_plants(db: Any) -> Any:
    runs = ArangoPlantingRunRepository(db)
    run = runs.create(PlantingRun(tenant_key=A, name="late", run_type=PlantingRunType.MONOCULTURE, planned_quantity=1))
    return runs.start_with_plants(
        run.key or "",
        run,
        {"name"},
        revision=runs.revision(run.key or ""),
        plants=[PlantDraft(plant=_plant(), history=None)],
    )


def _quick(db: Any) -> Any:
    run = PlantingRun(tenant_key=A, name="late", run_type=PlantingRunType.MONOCULTURE, planned_quantity=1)
    entry = PlantingRunEntry(tenant_key=A, species_key="unused", quantity=1, id_prefix="TOM")
    drafts = [QuickPlantedPlant(plant=_plant(), slot_index=None, history=None)]
    write = QuickPlantWrite(location_key=_bed(db), run=run, entry=entry, slots=[], plants=drafts, run_history=None)
    return ArangoPlantingReservationRepository(db).quick_plant(write)


def _mixed(db: Any) -> Any:
    run = PlantingRun(tenant_key=A, name="late", run_type=PlantingRunType.MONOCULTURE, planned_quantity=1)
    entry = PlantingRunEntry(tenant_key=A, species_key="unused", quantity=1, id_prefix="TOM")
    item = MixedRunWrite(run=run, entry=entry, planned_from=date(2026, 5, 1), planned_until=None, slots=[])
    return ArangoPlantingReservationRepository(db).create_mixed_runs(MixedRunsWrite(_bed(db), [item]))


def _bed(db: Any) -> str:
    return str(next(iter(db.collection("locations")))["_key"])


def _moved_entry(db: Any) -> Any:
    """A run entry that named another species until now."""
    runs = ArangoPlantingRunRepository(db)
    entry = PlantingRunEntry(tenant_key=A, species_key="sp-global", quantity=1, id_prefix="TOM")
    created = runs.create_entry(entry)
    return runs.update_entry(created.key or "", created.model_copy(update={"species_key": "unused"}))


_CREATORS = {
    "a-plant": lambda db: ArangoPlantInstanceRepository(db).create(_plant()),
    "a-run-entry": lambda db: ArangoPlantingRunRepository(db).create_entry(
        PlantingRunEntry(tenant_key=A, species_key="unused", quantity=1, id_prefix="TOM")
    ),
    "a-run-entry-moved-to-it": _moved_entry,
    "a-run-started-with-plants": _run_with_plants,
    "quick-planting": _quick,
    "a-mixed-culture": _mixed,
    "a-nutrient-plan": lambda db: ArangoNutrientPlanRepository(db).create(
        NutrientPlan(tenant_key=A, name="late", species_keys=["unused"])
    ),
}


def _named_by(db: Any) -> dict[str, int]:
    """How many rows that would have refused the deletion name the species."""
    found = {}
    for collection, path in _BLOCKING:
        rows = [row for row in db.collection(collection) if "unused" in str(row.get(path.partition(".")[0]))]
        if rows:
            found[collection] = len(rows)
    return found


@pytest.mark.parametrize("creator", sorted(_CREATORS))
def test_what_is_created_while_the_species_goes_is_refused(source, monkeypatch, creator) -> None:  # noqa: F811
    """The deletion has checked and not committed yet: the other write waits for it and then finds no species."""
    _own(source)
    checked, go_on = threading.Event(), threading.Event()
    remove = own_species_deletion.remove_edges

    def waits(*args: Any) -> None:
        checked.set()
        assert go_on.wait(20)
        remove(*args)

    monkeypatch.setattr(own_species_deletion, "remove_edges", waits)
    with ThreadPoolExecutor(2) as pool:
        deletion = pool.submit(_delete, source, "unused")
        assert checked.wait(20)
        creation = pool.submit(_CREATORS[creator], source)
        done, _ = wait([creation], timeout=0.7)
        go_on.set()
        assert not done, "it has to wait for the deletion"
        assert deletion.result(20) is True
        with pytest.raises(NotFoundError):
            creation.result(20)
    assert _named_by(source) == {}


def test_the_deletion_waits_for_a_plant_that_is_being_stored(source) -> None:  # noqa: F811
    """The other order: the plant is there first, so the species stays."""
    _own(source)
    with ThreadPoolExecutor(1) as pool:
        with holding_species(source, ["unused"]):
            deletion = pool.submit(_delete, source, "unused")
            done, _ = wait([deletion], timeout=0.7)
            assert not done, "it has to wait for the plant"
            source.collection("plant_instances").insert(_plant().model_dump(mode="json"))
        with pytest.raises(SpeciesInUseError):
            deletion.result(20)
    assert source.collection("species").has("unused")


def test_a_lock_that_is_not_granted_in_time_is_a_conflict(source, monkeypatch) -> None:  # noqa: F811
    _own(source)
    monkeypatch.setattr(species_use, "_HOLD_SECONDS", 1.0)
    with (
        stream_transaction(source, write=["species"], exclusive=["species"]),
        ThreadPoolExecutor(1) as pool,
        pytest.raises(WriteConflictError),
    ):
        pool.submit(ArangoPlantInstanceRepository(source).create, _plant()).result(20)


def _stored(db: Any, collection: str, row: Any) -> str:
    """Past the repositories: rows that name a species that is gone exist from before #3505."""
    return str(db.collection(collection).insert(row.model_dump(mode="json", exclude_none=True))["_key"])


def test_a_plant_whose_species_is_gone_can_be_edited_moved_and_removed(source) -> None:  # noqa: F811
    seeded = _seed_tenant(source, A)
    plants = ArangoPlantInstanceRepository(source)
    key = _stored(source, "plant_instances", _plant())
    plant = plants.get_by_key(key)
    assert plant is not None
    plant.plant_name = "renamed"
    assert plants.update(key, plant).plant_name == "renamed"
    plant.location_key, plant.slot_key = _bed(source), str(source.collection("slots").insert({"tenant_key": A})["_key"])
    assert plants.write_fields(key, plant, {"location_key", "slot_key"}).slot_key == plant.slot_key
    plant.removed_on = date(2026, 6, 1)
    assert plants.update(key, plant).removed_on == date(2026, 6, 1)
    assert plants.update_fields(key, {"removed_on": "2026-06-02"}) is not None
    with pytest.raises(NotFoundError):
        plants.update(key, plant.model_copy(update={"species_key": "gone-too"}))
    assert plants.delete(key) is True
    assert source.collection("plant_instances").has(seeded["plant"])


def test_a_run_and_a_plan_whose_species_is_gone_can_be_edited_and_deleted(source) -> None:  # noqa: F811
    _seed_tenant(source, A)
    runs, plans = ArangoPlantingRunRepository(source), ArangoNutrientPlanRepository(source)
    run = runs.create(PlantingRun(tenant_key=A, name="old", run_type=PlantingRunType.MONOCULTURE, planned_quantity=1))
    entry = PlantingRunEntry(tenant_key=A, run_key=run.key or "", species_key="unused", quantity=1, id_prefix="TOM")
    entry_key = _stored(source, "planting_run_entries", entry)
    assert runs.update_entry(entry_key, entry.model_copy(update={"quantity": 2})).quantity == 2
    assert runs.update(run.key or "", run.model_copy(update={"name": "renamed"})).name == "renamed"
    with pytest.raises(NotFoundError):
        runs.update_entry(entry_key, entry.model_copy(update={"species_key": "gone-too"}))
    assert runs.delete_entry(entry_key) is True
    assert runs.delete(run.key or "") is True

    plan = NutrientPlan(tenant_key=A, name="old", species_keys=["unused"])
    plan_key = _stored(source, "nutrient_plans", plan)
    more = plan.model_copy(update={"name": "renamed", "species_keys": ["unused", "sp-global"]})
    assert plans.update(plan_key, more).name == "renamed"
    with pytest.raises(NotFoundError):
        plans.update(plan_key, plan.model_copy(update={"species_keys": ["unused", "gone-too"]}))
    assert plans.delete(plan_key) is True


def test_a_plant_can_leave_and_get_another_species_in_one_write(source) -> None:  # noqa: F811
    """The removal archives the profile in a transaction; the species is asked for inside it."""
    _own(source)
    plants = ArangoPlantInstanceRepository(source)
    plant = plants.create(_plant())
    changed = plant.model_copy(update={"species_key": "sp-global", "removed_on": date(2026, 6, 1)})
    assert plants.update(plant.key or "", changed).species_key == "sp-global"
    with pytest.raises(NotFoundError):
        plants.update(plant.key or "", changed.model_copy(update={"species_key": "gone-too"}))
    assert _delete(source, "unused") is True


@pytest.mark.parametrize(
    "ended", [{"voided_at": "2026-05-02T00:00:00+00:00"}, {"superseded_by_key": "newer"}], ids=["voided", "replaced"]
)
def test_a_rotation_entry_that_no_longer_counts_does_not_block(source, ended) -> None:  # noqa: F811
    _own(source)
    key = _names_it(source, "care_events", "rotation_entry.species_key", A)
    assert _refusal(source)["used_by"] == ["crop_rotation"]
    source.collection("care_events").update({"_key": key, **ended})
    assert _delete(source, "unused") is True
