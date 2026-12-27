"""F-35 acceptance-2: the off-path phase ``bolting`` and the species' declaration of its start phases (REQ-003 E6).

The sequences come from the real seed file through the real seeder, so the entries carry sequence-entry keys as in
production, never keys of the legacy growth phases.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.common.exceptions import ValidationError
from app.domain.models.phase_sequence import PhaseSequence, linear_path
from app.domain.models.species import Species
from app.domain.services.activity_plan_service import ActivityPlanService
from app.domain.services.phase_sequence_binder import PhaseSequenceBinder
from app.domain.services.phase_sequence_service import PhaseSequenceService
from app.domain.services.phase_service import PhaseService
from app.domain.services.plant_instance_service import PlantInstanceService
from app.domain.services.planting_run_service import PlantingRunService
from app.domain.services.species_service import SpeciesService
from app.migrations.seed_phase_sequences import run_seed_phase_sequences
from tests.unit.migrations.test_seed_phase_sequences_key_stability import _FakeRepo

BOLTING_SEQUENCES = ("annual_harvest", "biennial_vernalization", "biennial_first_year_harvest")


class _SeededRepo(_FakeRepo):
    """The seeded catalogue, with species bound by name of the sequence."""

    def __init__(self) -> None:
        super().__init__()
        self.bound: dict[str, str] = {}

    def by_name(self, name: str) -> PhaseSequence:
        return next(s for s in self.sequences.values() if s.name == name)

    def get_sequence_by_species(self, species_key: str) -> PhaseSequence | None:
        return self.by_name(self.bound[species_key]) if species_key in self.bound else None

    def get_definition_by_key(self, key: str):  # type: ignore[no-untyped-def]
        return self.definitions.get(key)

    def get_sequence_by_key(self, key: str) -> PhaseSequence | None:
        return self.sequences.get(key)

    def get_entry_by_key(self, key: str):  # type: ignore[no-untyped-def]
        return self.entries.get(key)

    def entry(self, sequence: str, phase: str):  # type: ignore[no-untyped-def]
        entries = self.get_entries_for_sequence(self.by_name(sequence).key or "")
        return next(e for e in entries if self.definitions[e.phase_definition_key].name == phase)


@pytest.fixture
def repo() -> _SeededRepo:
    seeded = _SeededRepo()
    with patch("app.migrations.seed_phase_sequences.get_phase_sequence_repo", return_value=seeded):
        run_seed_phase_sequences()
    seeded.bound = {name: name for name in BOLTING_SEQUENCES}
    return seeded


# -- the phase ---------------------------------------------------------------


def test_bolting_is_a_system_phase_labelled_in_both_languages(repo: _SeededRepo) -> None:
    definition = repo.get_definition_by_name("bolting")
    assert definition is not None
    assert (definition.is_system, definition.display_name_de, definition.display_name) == (True, "Schossen", "Bolting")


@pytest.mark.parametrize("sequence", BOLTING_SEQUENCES)
def test_the_entry_is_terminal_off_the_path_and_allows_no_harvest(repo: _SeededRepo, sequence: str) -> None:
    entry = repo.entry(sequence, "bolting")
    assert (entry.is_off_path, entry.is_terminal, entry.allows_harvest) == (True, True, False)
    assert entry.key not in {e.key for e in linear_path(repo.get_entries_for_sequence(entry.phase_sequence_key))}


def test_only_the_vegetable_sequences_carry_it(repo: _SeededRepo) -> None:
    off_path = {repo.sequences[e.phase_sequence_key].name for e in repo.entries.values() if e.is_off_path}
    assert off_path == set(BOLTING_SEQUENCES)


@pytest.mark.parametrize("sequence", BOLTING_SEQUENCES)
def test_the_automatic_advance_neither_reaches_nor_continues_it(repo: _SeededRepo, sequence: str) -> None:
    service = PhaseService(MagicMock(), MagicMock(), phase_seq_repo=repo)  # type: ignore[arg-type]
    bolting = repo.entry(sequence, "bolting").key
    # Without its terminal flag the last linear phase would advance into whatever stands behind it.
    for key, entry in list(repo.entries.items()):
        repo.entries[key] = entry.model_copy(update={"is_terminal": False})
    for entry in repo.get_entries_for_sequence(repo.by_name(sequence).key or ""):
        target = service.resolve_sequence_auto_target(sequence, entry.key)
        if entry.key == bolting:
            assert target is None
        elif target is not None:
            assert target.target_phase_key != bolting


def test_a_planned_bolting_on_the_linear_path_is_advanced_through(repo: _SeededRepo) -> None:
    """REQ-003 D1: the bolting of the second year has a next phase; only the off-path entry has none."""
    bolting, flowering = (
        repo.entry("biennial_vernalization", "bolting"),
        repo.entry("biennial_vernalization", "flowering"),
    )
    repo.entries[bolting.key] = bolting.model_copy(
        update={"is_off_path": False, "is_terminal": False, "sequence_order": 4}
    )
    for phase, order in (("flowering", 5), ("ripening", 6)):
        entry = repo.entry("biennial_vernalization", phase)
        repo.entries[entry.key] = entry.model_copy(update={"sequence_order": order})
    service = PhaseService(MagicMock(), MagicMock(), phase_seq_repo=repo)  # type: ignore[arg-type]
    target = service.resolve_sequence_auto_target("biennial_vernalization", bolting.key)
    assert target is not None
    assert target.target_phase_key == flowering.key


def test_it_does_not_count_as_the_last_phase(repo: _SeededRepo) -> None:
    service = PlantInstanceService.__new__(PlantInstanceService)
    service._phase_seq_repo = repo  # type: ignore[assignment]
    service._phase_repo = None
    assert service._is_last_phase("annual_harvest", repo.entry("annual_harvest", "senescence").key)
    assert not service._is_last_phase("annual_harvest", repo.entry("annual_harvest", "bolting").key)


def test_the_run_timeline_projects_no_bolting(repo: _SeededRepo) -> None:
    service = PlantingRunService.__new__(PlantingRunService)
    service._phase_seq_repo = repo  # type: ignore[assignment]
    phases, _, _ = service._resolve_growth_phases_for_timeline("annual_harvest")
    assert [p["name"] for p in phases] == ["germination", "seedling", "vegetative", "ripening", "senescence"]


def test_an_edit_cannot_turn_the_off_path_entry_into_a_harvest_phase(repo: _SeededRepo) -> None:
    service = PhaseSequenceService(repo)  # type: ignore[arg-type]
    key = repo.entry("annual_harvest", "bolting").key
    for data in ({"allows_harvest": True}, {"is_terminal": False}):
        with pytest.raises(ValidationError):
            service.update_entry(key, data, is_platform_admin=True)


# -- the declaration ----------------------------------------------------------


@pytest.mark.parametrize("phases", [["dormancy"], ["vegetative", "dormancy"], ["bolting"], ["vegetative"] * 2, [" "]])
def test_the_model_refuses_rest_bolting_repeats_and_blanks(phases: list[str]) -> None:
    with pytest.raises(PydanticValidationError):
        Species(scientific_name="Lactuca sativa", premature_bolting_from_phases=phases)


def test_a_species_without_a_declaration_knows_no_premature_bolting() -> None:
    assert Species(scientific_name="Lactuca sativa").premature_bolting_from_phases == []


def _save(repo: _SeededRepo | None, stored: Species, phases: list[str], *, keep: bool = False) -> Species:
    species_repo = MagicMock()
    species_repo.get_or_raise.return_value = stored
    species_repo.update.side_effect = lambda key, species, **_: species
    binder = PhaseSequenceBinder(repo) if repo is not None else None  # type: ignore[arg-type]
    return SpeciesService(species_repo, MagicMock(), binder).update_species(
        stored.key or "",
        Species(scientific_name=stored.scientific_name, premature_bolting_from_phases=phases),
        tenant_key="",
        caller_role=None,  # type: ignore[arg-type]
        is_platform_admin=True,
        keep_stored_premature_bolting=keep,
    )


def _stored(sequence: str, phases: list[str] | None = None) -> Species:
    return Species(_key=sequence, scientific_name="Synthetica probans", premature_bolting_from_phases=phases or [])


def test_saving_accepts_phases_of_the_own_sequence_and_an_empty_list(repo: _SeededRepo) -> None:
    stored = _stored("annual_harvest", ["vegetative"])
    assert _save(repo, stored, ["vegetative", "ripening"]).premature_bolting_from_phases == ["vegetative", "ripening"]
    assert _save(repo, stored, []).premature_bolting_from_phases == []


def test_saving_refuses_a_phase_outside_the_own_sequence(repo: _SeededRepo) -> None:
    with pytest.raises(ValidationError, match="flowering"):
        _save(repo, _stored("annual_harvest"), ["vegetative", "flowering"])


def test_saving_refuses_a_rest_phase_of_another_name(repo: _SeededRepo) -> None:
    repo.bound["cam"] = "cam_succulent_rest"
    with pytest.raises(ValidationError, match="winter_rest"):
        _save(repo, _stored("cam"), ["winter_rest"])


def test_saving_fails_closed_without_a_sequence_to_check_against() -> None:
    with pytest.raises(ValidationError):
        _save(None, _stored("annual_harvest"), ["vegetative"])


def test_an_edit_without_the_field_keeps_the_stored_list_unchecked(repo: _SeededRepo) -> None:
    stored = _stored("unbound", ["vegetative"])
    assert _save(repo, stored, [], keep=True).premature_bolting_from_phases == ["vegetative"]


def test_a_create_is_checked_against_the_sequence_it_will_be_bound_to(repo: _SeededRepo) -> None:
    binder = PhaseSequenceBinder(repo)  # type: ignore[arg-type]
    names = binder.linear_phase_names(Species(scientific_name="Lactuca sativa"))
    assert names == ["germination", "seedling", "vegetative", "ripening", "senescence"]


def test_the_generated_activity_plan_has_no_phase_for_it(repo: _SeededRepo) -> None:
    engine = MagicMock()
    engine.generate_plan.return_value = (MagicMock(), [])
    service = ActivityPlanService(
        engine,
        MagicMock(**{"get_all.return_value": ([], 0)}),
        MagicMock(**{"get_lifecycle_by_species.return_value": None}),
        MagicMock(),
        MagicMock(),
        phase_seq_repo=repo,  # type: ignore[arg-type]
    )
    service.generate_plan("annual_harvest", tenant_key="")
    names = [phase.name for phase in engine.generate_plan.call_args.kwargs["phases"]]
    assert names == ["germination", "seedling", "vegetative", "ripening", "senescence"]
