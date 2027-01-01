"""#2002 — deleting a growth phase takes its requirement and nutrient profiles with it.

``ArangoLifecycleRepository.delete_phase`` removed the phase and its edges and left
the two profiles it owned behind, unreachable: every seed that replaced a species'
phases, and the ``DELETE /growth-phases/{key}`` route, leaked them. Measured on an
empty database: 155 orphans of each kind after one boot. A transition rule is its first
phase's and goes with it as well, and one that ends at the phase leads nowhere (F-62, #3393).
"""

from __future__ import annotations

import threading
from unittest.mock import MagicMock

import pytest

from app.common.exceptions import CatalogueEntryInUseError, KamerplanterError, NotFoundError
from app.data_access.arango import collections as col
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.species_tree import NAMED_BY_FIELD, count_users_outside
from app.data_access.arango.transactions import stream_transaction
from app.domain.models.lifecycle import GrowthPhase
from app.domain.models.phase import NutrientProfile, PhaseTransitionRule, RequirementProfile
from app.domain.services.phase_service import PhaseService
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import create_database
from tests.support.species_rows import naming

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the cascade is AQL over a real server"),
]

_DB_NAME = run_database_name("lifecycle_delete_phase_profiles")


@pytest.fixture
def repo():
    system, database = create_database(_DB_NAME)
    yield ArangoLifecycleRepository(database)
    system.delete_database(_DB_NAME)


def _phase_with_profiles(repo: ArangoLifecycleRepository, name: str) -> tuple[str, str, str]:
    phase = repo.create_phase(
        GrowthPhase(name=name, display_name=name, lifecycle_key="lc-1", typical_duration_days=7, sequence_order=1)
    )
    key = phase.key or ""
    req = repo.create_requirement_profile(RequirementProfile(phase_key=key))
    nut = repo.create_nutrient_profile(NutrientProfile(phase_key=key))
    return key, req.key or "", nut.key or ""


def _exists(repo: ArangoLifecycleRepository, collection: str, key: str) -> bool:
    return bool(repo._db.collection(collection).has(key))


def test_deleting_a_phase_removes_the_profiles_it_owns(repo) -> None:
    phase_key, req_key, nut_key = _phase_with_profiles(repo, "vegetative")

    assert repo.delete_phase(phase_key) is True

    assert not _exists(repo, col.REQUIREMENT_PROFILES, req_key)
    assert not _exists(repo, col.NUTRIENT_PROFILES, nut_key)


def test_another_phases_profiles_are_kept(repo) -> None:
    doomed, _, _ = _phase_with_profiles(repo, "vegetative")
    kept, kept_req, kept_nut = _phase_with_profiles(repo, "flowering")

    repo.delete_phase(doomed)

    assert _exists(repo, col.REQUIREMENT_PROFILES, kept_req)
    assert _exists(repo, col.NUTRIENT_PROFILES, kept_nut)
    assert repo.get_requirement_profile(kept) is not None


def test_a_profile_another_phase_still_points_at_is_kept(repo) -> None:
    doomed, req_key, _ = _phase_with_profiles(repo, "vegetative")
    other, _, _ = _phase_with_profiles(repo, "flowering")
    repo._db.collection(col.REQUIRES_PROFILE).insert(
        {"_from": f"{col.GROWTH_PHASES}/{other}", "_to": f"{col.REQUIREMENT_PROFILES}/{req_key}"}
    )

    repo.delete_phase(doomed)

    assert _exists(repo, col.REQUIREMENT_PROFILES, req_key)


def test_a_failure_part_way_never_leaves_an_edge_to_a_removed_profile(repo, monkeypatch) -> None:
    """A failure between the steps must leave a readable phase.

    Measured before the reorder: profiles removed first, the edge detach failed, and
    ``get_requirement_profile`` dereferenced the dangling edge (``AttributeError``, a 500).
    """
    phase_key, req_key, nut_key = _phase_with_profiles(repo, "vegetative")

    def fail(*_args: object, **_kwargs: object) -> int:
        raise RuntimeError("injected failure while detaching edges")

    monkeypatch.setattr(type(repo), "delete_edges", fail)
    with pytest.raises(RuntimeError):
        repo.delete_phase(phase_key)
    monkeypatch.undo()

    assert repo.get_requirement_profile(phase_key) is not None
    assert repo.get_nutrient_profile(phase_key) is not None
    assert _exists(repo, col.REQUIREMENT_PROFILES, req_key)
    assert _exists(repo, col.NUTRIENT_PROFILES, nut_key)


def _rule(repo: ArangoLifecycleRepository, first: str, second: str) -> str:
    return repo.create_transition_rule(PhaseTransitionRule(from_phase_key=first, to_phase_key=second)).key or ""


def test_the_rules_that_start_or_end_at_the_phase_go_with_it(repo) -> None:
    before, doomed, after = (_phase_with_profiles(repo, name)[0] for name in ("seedling", "vegetative", "flowering"))
    into, out_of, past = _rule(repo, before, doomed), _rule(repo, doomed, after), _rule(repo, before, after)
    shared = _rule(repo, doomed, after)
    repo._db.collection(col.GOVERNED_BY).insert(
        {"_from": f"{col.GROWTH_PHASES}/{after}", "_to": f"{col.PHASE_TRANSITION_RULES}/{shared}"}
    )

    repo.delete_phase(doomed)

    assert not _exists(repo, col.PHASE_TRANSITION_RULES, out_of)
    assert not _exists(repo, col.PHASE_TRANSITION_RULES, into), "it leads to a phase that is gone"
    assert [rule.key for rule in repo.get_transition_rules(before)] == [past]
    assert _exists(repo, col.PHASE_TRANSITION_RULES, shared), "another phase still points at it"


@pytest.mark.parametrize(
    ("holder", "field"), [(holder, field) for holder, field, kind in NAMED_BY_FIELD if kind == col.GROWTH_PHASES]
)
def test_a_phase_another_row_names_is_counted_as_used(repo, holder, field) -> None:
    """The service refuses to delete it (F-62); a rule is the species' own and does not count."""
    phase_key, *_ = _phase_with_profiles(repo, "vegetative")
    phase = f"{col.GROWTH_PHASES}/{phase_key}"
    assert count_users_outside(repo._db, phase) == 0
    for number in range(2):
        repo._db.collection(holder).insert(
            {"_key": f"u{number}", "instance_id": f"u{number}", **naming(field, phase_key)}
        )
    assert count_users_outside(repo._db, phase) == (0 if holder == col.PHASE_TRANSITION_RULES else 2)


def test_an_edge_from_a_row_outside_counts_as_well(repo) -> None:
    phase_key, *_ = _phase_with_profiles(repo, "vegetative")
    repo._db.collection(col.TASK_TEMPLATES).insert({"_key": "step", "name": "Step"})
    for start in ("step", "gone"):
        repo._db.collection(col.REQUIRES_PHASE).insert(
            {"_from": f"{col.TASK_TEMPLATES}/{start}", "_to": f"{col.GROWTH_PHASES}/{phase_key}"}
        )
    assert count_users_outside(repo._db, f"{col.GROWTH_PHASES}/{phase_key}") == 1


def test_a_used_phase_is_refused_and_keeps_everything(repo) -> None:
    phase_key, req_key, nut_key = _phase_with_profiles(repo, "vegetative")
    repo._db.collection(col.PLANT_INSTANCES).insert({"instance_id": "p", "current_phase_key": phase_key})
    with pytest.raises(CatalogueEntryInUseError) as refused:
        repo.delete_phase(phase_key, refuse_used=True)
    assert refused.value.details[0]["references"] == 1
    for name, key in (
        (col.GROWTH_PHASES, phase_key),
        (col.REQUIREMENT_PROFILES, req_key),
        (col.NUTRIENT_PROFILES, nut_key),
    ):
        assert _exists(repo, name, key)


def test_a_plant_moved_into_the_phase_meanwhile_keeps_it(repo) -> None:
    """The count waits for the writer that has not committed yet, and no other one comes between count and deletion."""
    phase_key, *_ = _phase_with_profiles(repo, "vegetative")
    raised: list[BaseException] = []

    def delete() -> None:
        try:
            PhaseService(repo, MagicMock()).delete_phase(phase_key)
        except KamerplanterError as exc:
            raised.append(exc)

    with stream_transaction(repo._db, write=[col.PLANT_INSTANCES]) as txn:
        txn.collection(col.PLANT_INSTANCES).insert({"instance_id": "late", "current_phase_key": phase_key})
        deletion = threading.Thread(target=delete)
        deletion.start()
        deletion.join(0.7)
        assert deletion.is_alive(), "it waits for the plant"
    deletion.join(20)
    assert [type(error) for error in raised] == [CatalogueEntryInUseError]
    assert _exists(repo, col.GROWTH_PHASES, phase_key)


def test_what_a_failed_delete_left_goes_with_the_next_one(repo, monkeypatch) -> None:
    phase_key, req_key, nut_key = _phase_with_profiles(repo, "vegetative")
    rule_key = _rule(repo, phase_key, _phase_with_profiles(repo, "flowering")[0])
    execute = repo._db.aql.execute

    def fail(query: str, **kwargs: object) -> object:
        if "REMOVE k IN @@req" in query:
            raise RuntimeError("injected failure while removing the children")
        return execute(query, **kwargs)

    monkeypatch.setattr(type(repo._db.aql), "execute", lambda _self, query, **kwargs: fail(query, **kwargs))
    with pytest.raises(RuntimeError):
        repo.delete_phase(phase_key)
    monkeypatch.undo()

    assert repo.delete_phase(phase_key) is True
    assert not _exists(repo, col.REQUIREMENT_PROFILES, req_key)
    assert not _exists(repo, col.NUTRIENT_PROFILES, nut_key)
    assert not _exists(repo, col.PHASE_TRANSITION_RULES, rule_key)


@pytest.mark.parametrize("sent", ["none", "its own", "its own, which the row had lost"])
def test_a_changed_profile_stays_with_its_phase(repo, sent: str) -> None:
    """A phase reads its profile over the edge; the field must not say something else (F-62)."""
    phase_key, req_key, nut_key = _phase_with_profiles(repo, "vegetative")
    if sent == "its own, which the row had lost":
        for collection, key in ((col.REQUIREMENT_PROFILES, req_key), (col.NUTRIENT_PROFILES, nut_key)):
            repo._db.collection(collection).update({"_key": key, "phase_key": ""})
    named = "" if sent == "none" else phase_key

    climate = repo.update_requirement_profile(req_key, RequirementProfile(phase_key=named, light_ppfd_target=321))
    food = repo.update_nutrient_profile(nut_key, NutrientProfile(phase_key=named, target_ec_ms=0.7))

    assert (climate.phase_key, climate.light_ppfd_target) == (phase_key, 321)
    assert (food.phase_key, food.target_ec_ms) == (phase_key, 0.7)


def test_a_profile_cannot_be_moved_to_another_phase(repo) -> None:
    """Refused as a life cycle that names another species is: nothing is written (F-62)."""
    phase_key, req_key, nut_key = _phase_with_profiles(repo, "vegetative")
    other = _phase_with_profiles(repo, "flowering")[0]

    with pytest.raises(NotFoundError):
        repo.update_requirement_profile(req_key, RequirementProfile(phase_key=other, light_ppfd_target=321))
    with pytest.raises(NotFoundError):
        repo.update_nutrient_profile(nut_key, NutrientProfile(phase_key=other, target_ec_ms=0.7))

    for profile in (repo.get_requirement_profile(phase_key), repo.get_nutrient_profile(phase_key)):
        assert profile is not None and profile.phase_key == phase_key
