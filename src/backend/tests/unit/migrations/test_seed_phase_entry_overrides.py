"""#3402: the seeded deviations of the vegetables, through the seed pass and the services that read them."""

from __future__ import annotations

import copy
from collections.abc import Collection
from datetime import UTC, date, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import jsonschema
import pytest

from app.domain.calculators.plant_state_inputs import visual_state_of
from app.domain.engines.phase_entry_overrides import effective_entry_values, validate_entry_overrides
from app.domain.interfaces.plant_state_repository import PlantStateSource
from app.domain.models.phase_sequence import PhaseEntryOverride, PhaseSequence, linear_path
from app.domain.models.species import Species
from app.domain.services.phase_sequence_service import PhaseSequenceService
from app.domain.services.phase_service import PhaseService
from app.domain.services.planting_run_service import PlantingRunService
from app.migrations import seed_phase_entry_overrides as seed
from app.migrations.framework.report import SeedFilesAbortedError
from app.migrations.yaml_loader import load_yaml
from tests.support.premature_bolting import SeededSequenceRepo, seeded_sequences
from tests.unit.migrations.test_steckbrief_seed_phase_sequence import THIRTEEN, _seed_bindings

_BLOCK: dict[str, Any] = load_yaml("species.yaml")["phase_entry_overrides"]
_OVERRIDES = seed._load_overrides()

SOWN = date(2026, 4, 1)
#: Day after sowing on which the first harvest opens, and the day the harvest phase ends by plan (research record,
#: sections 1 and 3).
HARVEST = {
    "Raphanus sativus": (28, 35),
    "Eruca vesicaria": (28, 58),
    "Spinacia oleracea": (35, 65),
    "Foeniculum vulgare": (84, 105),
    "Allium cepa": (120, 210),
    "Beta vulgaris subsp. vulgaris": (55, 125),
    "Daucus carota": (70, 125),
    "Apium graveolens": (155, 179),
    "Apium graveolens var. rapaceum": (190, 202),
    "Brassica oleracea var. capitata": (105, 147),
    "Brassica oleracea var. gongylodes": (49, 84),
}
#: Unchanged: the shared template (§2 of the record).
TEMPLATE = {"Lactuca sativa", "Coriandrum sativum"}


class _Repo(SeededSequenceRepo):
    """The seeded sequences with every species bound as the seed binds it; the key of a species is its name."""

    def __init__(self) -> None:
        super().__init__()
        self.__dict__.update(seeded_sequences().__dict__)
        self.bound = dict(_seed_bindings())
        self.overrides: dict[str, dict[str, PhaseEntryOverride]] = {}

    def get_sequence_by_species(self, species_key: str) -> PhaseSequence | None:
        sequence = super().get_sequence_by_species(species_key)
        if sequence is None:
            return None
        return sequence.model_copy(update={"entry_overrides": self.overrides.get(species_key, {})})

    def set_entry_overrides(self, species_key: str, seq_key: str, overrides: dict[str, PhaseEntryOverride]) -> bool:
        assert self.by_name(self.bound[species_key]).key == seq_key
        changed = self.overrides.get(species_key, {}) != overrides
        self.overrides[species_key] = dict(overrides)
        return changed

    def clear_entry_overrides_except(self, scientific_names: Collection[str]) -> int:
        stale = [name for name, stored in self.overrides.items() if stored and name not in scientific_names]
        for name in stale:
            del self.overrides[name]
        return len(stale)


class _SpeciesRepo:
    def get_global_by_scientific_name(self, name: str) -> Species | None:
        return Species(_key=name, scientific_name=name)


@pytest.fixture
def repo(monkeypatch: pytest.MonkeyPatch) -> _Repo:
    repo = _Repo()
    monkeypatch.setattr(seed, "get_species_repo", _SpeciesRepo)
    monkeypatch.setattr(seed, "get_phase_sequence_repo", lambda: repo)
    return repo


def _timeline(repo: _Repo, species: str) -> list[tuple[int, int, PlantStateSource]]:
    """``(first day, day the next phase is due, facts)`` of each phase, for a grower who changes on every due day.

    A plan, not what the application does: nothing changes a phase because its time is up
    (``test_every_task_is_scheduled_or_dispatched``), the grower does.
    """
    service = PhaseService(MagicMock(), MagicMock(), phase_seq_repo=repo)  # type: ignore[arg-type]
    day, spans = 0, []
    phases = service._resolve_phases_for_species(species)[0]
    for phase in sorted(phases, key=lambda p: p["sequence_order"]):
        if phase["is_off_path"]:
            continue
        days = phase["typical_duration_days"]
        override = repo.overrides.get(species, {}).get(phase["name"])
        own = effective_entry_values(days, phase["allows_harvest"], override)
        facts = PlantStateSource(
            plant_key="p",
            instance_id="P",
            species_key=species,
            planted_on=SOWN,
            phase_key=phase["key"],
            phase_started_on=SOWN + timedelta(days=day),
            phase_typical_days=own.duration_days,
            phase_allows_harvest=own.allows_harvest,
            phase_harvest_from_day=own.harvest_from_day,
        )
        spans.append((day, day + days, facts))
        day += days
    return spans


def _ready(spans: list[tuple[int, int, PlantStateSource]], day: int) -> bool:
    """Whether the garden plan calls the plant ready to harvest ``day`` days after sowing."""
    now = datetime(SOWN.year, SOWN.month, SOWN.day, 12, tzinfo=UTC) + timedelta(days=day)
    return any(
        visual_state_of(facts, frost_risk=False, now=now).harvest_ready
        for start, end, facts in spans
        if start <= day < end
    )


# -- every override fits its sequence ---------------------------------------------


@pytest.mark.parametrize("name", sorted(_OVERRIDES))
def test_every_override_names_an_entry_of_the_bound_sequence(name: str) -> None:
    sequence_name, overrides = _OVERRIDES[name]
    assert name in THIRTEEN
    assert _seed_bindings()[name] == sequence_name
    repo = _Repo()
    entries = repo.get_entries_for_sequence(repo.by_name(sequence_name).key or "")
    defined = [(repo.definitions[e.phase_definition_key], e) for e in entries]
    validate_entry_overrides(overrides, defined)
    for definition, entry in defined:
        phase = definition.name
        if (override := overrides.get(phase)) is None:
            continue
        # An override that repeats the template is noise that later hides a change of the template.
        definition_days = repo.definitions[entry.phase_definition_key].typical_duration_days
        assert override.duration_days != (entry.override_duration_days or definition_days), phase
        assert override.allows_harvest is None or override.allows_harvest != entry.allows_harvest, phase
        if override.harvest_from_day is not None:
            assert override.harvest_from_day < (
                override.duration_days or entry.override_duration_days or definition_days
            )


def test_the_thirteen_are_all_decided() -> None:
    assert set(_OVERRIDES) | TEMPLATE == THIRTEEN
    assert not set(_OVERRIDES) & TEMPLATE


# -- what a grower gets -----------------------------------------------------------


@pytest.mark.parametrize("name", sorted(HARVEST))
def test_harvest_opens_and_closes_on_the_researched_day_when_every_change_is_made_on_time(
    repo: _Repo, name: str
) -> None:
    seed.run_seed_phase_entry_overrides()
    spans = _timeline(repo, name)
    opens, closes = HARVEST[name]
    assert not any(_ready(spans, day) for day in range(opens))
    assert all(_ready(spans, day) for day in range(opens, closes))
    assert not _ready(spans, closes)


@pytest.mark.parametrize("name", sorted(HARVEST))
def test_without_a_change_of_phase_the_hint_neither_appears_nor_ends(repo: _Repo, name: str) -> None:
    """The phase is due, but stays until the grower changes it (REQ-003 "Artabweichungen an der Bindung")."""
    seed.run_seed_phase_entry_overrides()
    spans = _timeline(repo, name)
    opens, closes = HARVEST[name]
    start, due, facts = next(span for span in spans if span[1] > opens - 1)
    if facts.phase_allows_harvest:  # opens inside the phase: the six biennials
        assert _ready([(start, closes + 100, facts)], closes + 50)
    else:  # opens with the next phase: onion and the four annuals
        assert due == opens
        assert not _ready([(start, closes + 100, facts)], closes + 50)


def test_celeriac_is_not_ready_on_day_36(repo: _Repo) -> None:
    assert _ready(_timeline(repo, "Apium graveolens var. rapaceum"), 36)  # the shared template says so
    seed.run_seed_phase_entry_overrides()
    assert not _ready(_timeline(repo, "Apium graveolens var. rapaceum"), 36)


@pytest.mark.parametrize("name", sorted(TEMPLATE))
def test_a_species_without_overrides_is_as_before(repo: _Repo, name: str) -> None:
    before = _timeline(repo, name)
    seed.run_seed_phase_entry_overrides()
    assert _timeline(repo, name) == before


def test_every_reader_shows_the_same_durations(repo: _Repo) -> None:
    seed.run_seed_phase_entry_overrides()
    runs = PlantingRunService.__new__(PlantingRunService)
    runs._phase_seq_repo = repo  # type: ignore[assignment]
    catalogue = PhaseSequenceService(repo)  # type: ignore[arg-type]
    phase_service = PhaseService(MagicMock(), MagicMock(), phase_seq_repo=repo)  # type: ignore[arg-type]
    for name in _OVERRIDES:
        spans = _timeline(repo, name)
        expected = [end - start for start, end, _ in spans]
        assert [p["typical_duration_days"] for p in runs._resolve_growth_phases_for_timeline(name)[0]] == expected
        for (start, end, facts), (_, _, following) in zip(spans, spans[1:], strict=False):
            target = phase_service.resolve_sequence_auto_target(name, facts.phase_key)
            assert target is not None
            assert (target.target_phase_key, target.duration_days) == (following.phase_key, end - start)
        key = repo.by_name(repo.bound[name]).key or ""
        served = [e for e in catalogue.get_full_sequence(key, species_key=name)["entries"] if not e["is_off_path"]]
        assert [e["effective_duration_days"] for e in served] == expected
        assert [e["allows_harvest"] for e in served] == [facts.phase_allows_harvest for _, _, facts in spans]
        assert {e["phase_definition"]["name"]: e["species_override"] for e in served if e["species_override"]} == (
            _OVERRIDES[name][1]
        )


def test_the_template_itself_is_served_unchanged(repo: _Repo) -> None:
    catalogue = PhaseSequenceService(repo)  # type: ignore[arg-type]
    key = repo.by_name("annual_harvest").key or ""
    before = catalogue.get_full_sequence(key)
    seed.run_seed_phase_entry_overrides()
    assert catalogue.get_full_sequence(key) == before
    # Nor does a species bound to another sequence lend it its values.
    assert catalogue.get_full_sequence(key, species_key="Allium cepa") == before
    assert linear_path(repo.get_entries_for_sequence(key))


# -- the pass ---------------------------------------------------------------------


def test_the_pass_is_idempotent(repo: _Repo) -> None:
    assert seed.run_seed_phase_entry_overrides() == {"updated": 11, "unchanged": 0, "skipped": 0, "cleared": 0}
    assert seed.run_seed_phase_entry_overrides() == {"updated": 0, "unchanged": 11, "skipped": 0, "cleared": 0}


def test_a_species_bound_elsewhere_is_skipped(repo: _Repo) -> None:
    repo.bound["Raphanus sativus"] = "indoor_default"
    assert seed.run_seed_phase_entry_overrides() == {"updated": 10, "unchanged": 0, "skipped": 1, "cleared": 0}
    assert "Raphanus sativus" not in repo.overrides


def test_one_species_that_no_longer_fits_does_not_stop_the_others(repo: _Repo) -> None:
    """A platform admin can take the harvest off an entry; the job is then failed, the other sequences are served."""
    repo.entry("biennial_first_year_harvest", "vegetative").allows_harvest = False
    with pytest.raises(SeedFilesAbortedError) as aborted:
        seed.run_seed_phase_entry_overrides()
    broken = {name for name, (sequence, _) in _OVERRIDES.items() if sequence == "biennial_first_year_harvest"}
    assert set(aborted.value.files) == {f"species.yaml ({name})" for name in broken}
    assert set(repo.overrides) == set(_OVERRIDES) - broken


# -- the schema -------------------------------------------------------------------


def _errors(block: dict[str, Any]) -> list[str]:
    schema = load_yaml("schemas/species.schema.yaml")["properties"]["phase_entry_overrides"]
    return [e.message for e in jsonschema.Draft202012Validator(schema).iter_errors(block)]


def test_the_schema_accepts_the_seed_and_refuses_what_the_model_refuses() -> None:
    assert _errors(_BLOCK) == []
    for entries in (
        {},
        {"vegetative": {}},
        {"vegetative": {"duration_days": 0}},
        {"vegetative": {"days": 3}},
        {"vegetative": {"harvest_from_day": 0}},
        {"vegetative": {"harvest_from_day": 5, "allows_harvest": False}},
        {"vegetative": {"allows_harvest": "yes"}},
    ):
        block = copy.deepcopy(_BLOCK)
        block["Raphanus sativus"]["entries"] = entries
        assert _errors(block), entries
