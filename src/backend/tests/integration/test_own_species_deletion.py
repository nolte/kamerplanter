"""F-62 (#3393, REQ-001 §3) - a garden's own species goes with everything it grows by, in one step.

The rows below a species name no garden. Left behind they belonged to nobody: no archive carried them and no garden's
deletion found them.
"""

from __future__ import annotations

from typing import Any

import pytest
import structlog

from app.common.enums import TenantRole
from app.common.exceptions import ForbiddenError
from app.data_access.arango import own_species_deletion
from app.data_access.arango.garden_phase_target_repository import ArangoGardenPhaseTargetRepository
from app.data_access.arango.graph_repository import ArangoGraphRepository
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.data_access.arango.species_tree import NAMED_BY_FIELD
from app.domain.services.species_service import SpeciesService
from tests.integration.test_tenant_archive_own_species import _BELOW, _everything, _gone, _grow
from tests.integration.test_tenant_archive_shared_rows_stay import _POINTERS, _shared_species
from tests.integration.test_tenant_export_roundtrip import A, B, _seed_tenant, source  # noqa: F401 - a fixture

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
    source.collection(holder).insert({"_key": "outside", "tenant_key": A, field: own[kind]})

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
