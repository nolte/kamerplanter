"""#3433 — the expected harvest date of a plant has one owner: ``PhaseService.get_current_phase``.

Seeded sequences and the seeded deviations of the species run through the real seeders and the real service; only the
stores are in memory.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.api.v1.phases.schemas import CurrentPhaseResponse
from app.common.enums import CycleType
from app.domain.calculators.plant_state_inputs import visual_state_of
from app.domain.engines.calendar_aggregation_engine import CalendarAggregationEngine
from app.domain.engines.expected_harvest import expected_harvest_in_sequence
from app.domain.engines.phase_entry_overrides import effective_entry_values
from app.domain.interfaces.plant_state_repository import PlantStateSource
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.phase import PhaseHistory
from app.domain.models.phase_sequence import linear_path
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.species import Species
from app.domain.services.phase_service import PhaseService
from app.migrations import seed_phase_entry_overrides as seed
from tests.unit.migrations.test_seed_phase_entry_overrides import _Repo, _SpeciesRepo

TODAY = date(2026, 6, 10)

#: Days from sowing to the first harvest when every phase is changed on its due day (#3433). The six of the research
#: record, and coriander on the shared sequence (7 + 14 + 30).
DAYS_TO_HARVEST = {
    "Eruca vesicaria": 28,
    "Brassica oleracea var. gongylodes": 49,
    "Brassica oleracea var. capitata": 105,
    "Raphanus sativus": 28,
    "Spinacia oleracea": 35,
    "Allium cepa": 120,
    "Coriandrum sativum": 51,
    "Foeniculum vulgare": 84,
}


@pytest.fixture
def repo(monkeypatch: pytest.MonkeyPatch) -> _Repo:
    repo = _Repo()
    monkeypatch.setattr(seed, "get_species_repo", _SpeciesRepo)
    monkeypatch.setattr(seed, "get_phase_sequence_repo", lambda: repo)
    seed.run_seed_phase_entry_overrides()
    monkeypatch.setattr("app.domain.services.phase_service.today_utc", lambda: TODAY)
    return repo


def _entry_key(repo: _Repo, species: str, phase: str) -> str:
    sequence = repo.get_sequence_by_species(species)
    assert sequence is not None
    entries = repo.get_entries_for_sequence(sequence.key or "")
    return next(e.key or "" for e in entries if repo.definitions[e.phase_definition_key].name == phase)


def _current(
    repo: Any,
    species: str,
    phase_key: str | None,
    days_in_phase: int = 0,
    *,
    planted_days_ago: int | None = None,
    allows_harvest: bool | None = None,
    species_tenant: str = "",
    lifecycle_repo: MagicMock | None = None,
    **plant: Any,
) -> dict[str, Any]:
    """The current-phase answer for a plant that entered ``phase_key`` ``days_in_phase`` days ago."""
    started = datetime(TODAY.year, TODAY.month, TODAY.day, 23, tzinfo=UTC) - timedelta(days=days_in_phase)
    if lifecycle_repo is None:
        lifecycle_repo = MagicMock()
        lifecycle_repo.get_lifecycle_by_species.return_value = None
        lifecycle_repo.get_phase_by_key.return_value = None
    lifecycle_repo.get_transition_rules.return_value = []
    lifecycle_repo.get_phase_history.return_value = (
        [PhaseHistory(_key="h", plant_instance_key="p", phase_key=phase_key, phase_name="", entered_at=started)]
        if phase_key
        else []
    )
    plant_repo = MagicMock()
    plant_repo.get_or_raise.return_value = PlantInstance(
        _key="p",
        tenant_key="t",
        instance_id="P",
        species_key=species,
        planted_on=TODAY - timedelta(days=days_in_phase if planted_days_ago is None else planted_days_ago),
        current_phase_key=phase_key,
        **plant,
    )
    species_repo = None
    if allows_harvest is not None:
        species_repo = MagicMock()
        species_repo.is_granted_to.return_value = False
        species_repo.get_by_key.return_value = Species(
            _key=species, scientific_name=species, allows_harvest=allows_harvest, tenant_key=species_tenant
        )
    service = PhaseService(lifecycle_repo, plant_repo, phase_seq_repo=repo, species_repo=species_repo)
    return service.get_current_phase("p")


def _harvest(current: dict[str, Any]) -> tuple[int | None, bool]:
    """``(days from today, open?)``, read from the API answer."""
    answer = CurrentPhaseResponse(**current)
    on = answer.expected_harvest_date
    return (on - TODAY).days if on else None, answer.is_harvest_open


@pytest.mark.parametrize(("species", "days"), DAYS_TO_HARVEST.items(), ids=list(DAYS_TO_HARVEST))
def test_a_plant_sown_today_expects_its_harvest_on_the_researched_day(repo: _Repo, species: str, days: int) -> None:
    assert _harvest(_current(repo, species, _entry_key(repo, species, "germination"))) == (days, False)


def test_the_date_follows_the_phase_the_plant_is_in_and_the_day_it_entered_it(repo: _Repo) -> None:
    """Rocket sown 60 days ago but moved into ``vegetative`` (14 days) only three days ago: 11 days to go."""
    key = _entry_key(repo, "Eruca vesicaria", "vegetative")
    assert _harvest(_current(repo, "Eruca vesicaria", key, 3, planted_days_ago=60)) == (11, False)


def test_an_overrun_phase_leaves_the_date_in_the_past_and_the_harvest_closed(repo: _Repo) -> None:
    key = _entry_key(repo, "Eruca vesicaria", "vegetative")
    assert _harvest(_current(repo, "Eruca vesicaria", key, 20)) == (-6, False)


@pytest.mark.parametrize(("days_in_phase", "expected"), [(13, (1, False)), (14, (0, True)), (20, (-6, True))])
def test_kohlrabi_opens_inside_its_running_phase(repo: _Repo, days_in_phase: int, expected: tuple[int, bool]) -> None:
    species = "Brassica oleracea var. gongylodes"
    assert _harvest(_current(repo, species, _entry_key(repo, species, "vegetative"), days_in_phase)) == expected


def test_a_plant_without_a_phase_starts_with_the_first_one_on_its_planting_day(repo: _Repo) -> None:
    assert _harvest(_current(repo, "Eruca vesicaria", None, planted_days_ago=8)) == (20, False)


def test_a_plant_past_its_harvest_expects_none(repo: _Repo) -> None:
    key = _entry_key(repo, "Eruca vesicaria", "senescence")
    assert _harvest(_current(repo, "Eruca vesicaria", key, 1)) == (None, False)


def test_a_bolted_plant_expects_none(repo: _Repo) -> None:
    sequence = repo.get_sequence_by_species("Eruca vesicaria")
    assert sequence is not None
    off_path = next(e for e in repo.get_entries_for_sequence(sequence.key or "") if e.is_off_path)
    assert _harvest(_current(repo, "Eruca vesicaria", off_path.key, 1)) == (None, False)


def test_a_plant_on_a_key_of_the_old_model_is_placed_by_the_name_of_its_phase(repo: _Repo) -> None:
    """Set up before its species was bound to a sequence: ``growth_phases`` key, same phase name."""
    lifecycle_repo = MagicMock()
    lifecycle_repo.get_lifecycle_by_species.return_value = None
    lifecycle_repo.get_phase_by_key.return_value = GrowthPhase(
        _key="gp-old", name="vegetative", lifecycle_key="lc", typical_duration_days=63, sequence_order=2
    )
    current = _current(repo, "Eruca vesicaria", "gp-old", 3, lifecycle_repo=lifecycle_repo)
    assert _harvest(current) == (11, False)


def test_a_plant_grown_as_a_perennial_has_no_single_date(repo: _Repo) -> None:
    key = _entry_key(repo, "Eruca vesicaria", "vegetative")
    grown = _current(repo, "Eruca vesicaria", key, cultivation_cycle_type=CycleType.PERENNIAL)
    assert _harvest(grown) == (None, False)


@pytest.mark.parametrize(
    ("allows_harvest", "species_tenant", "removed_on", "expected"),
    [
        (True, "", None, 14),
        (False, "", None, None),
        (True, "another-tenant", None, None),
        (True, "", TODAY, None),
    ],
    ids=["harvestable", "ornamental", "species of another tenant", "removed"],
)
def test_who_gets_a_date(
    repo: _Repo, allows_harvest: bool, species_tenant: str, removed_on: date | None, expected: int | None
) -> None:
    key = _entry_key(repo, "Eruca vesicaria", "vegetative")
    current = _current(
        repo,
        "Eruca vesicaria",
        key,
        allows_harvest=allows_harvest,
        species_tenant=species_tenant,
        removed_on=removed_on,
    )
    assert _harvest(current) == (expected, False)


@pytest.mark.parametrize(
    ("cycle", "harvest_phase", "expected"),
    [(CycleType.ANNUAL, True, 80), (CycleType.ANNUAL, False, None), (CycleType.PERENNIAL, True, None)],
)
def test_a_species_without_a_sequence_keeps_planting_day_plus_all_phases(
    repo: _Repo, cycle: CycleType, harvest_phase: bool, expected: int | None
) -> None:
    lifecycle_repo = MagicMock()
    phases = [
        GrowthPhase(_key="g1", name="vegetative", lifecycle_key="lc", typical_duration_days=30, sequence_order=1),
        GrowthPhase(
            _key="g2",
            name="harvest",
            lifecycle_key="lc",
            typical_duration_days=60,
            sequence_order=2,
            allows_harvest=harvest_phase,
        ),
    ]
    lifecycle_repo.get_lifecycle_by_species.return_value = LifecycleConfig(
        _key="lc", species_key="unbound", cycle_type=cycle
    )
    lifecycle_repo.get_phases_by_lifecycle.return_value = phases
    lifecycle_repo.get_phase_by_key.return_value = phases[0]
    current = _current(repo, "unbound", "g1", 2, planted_days_ago=10, lifecycle_repo=lifecycle_repo)
    assert _harvest(current) == (expected, False)


@pytest.mark.parametrize("species", DAYS_TO_HARVEST)
def test_the_calendar_bar_and_the_garden_plan_agree_with_the_date(repo: _Repo, species: str) -> None:
    """One plant, three readers: the date of the detail page, the calendar's phase bar, the plan's harvest hint."""
    now = datetime(TODAY.year, TODAY.month, TODAY.day, tzinfo=UTC)
    key = _entry_key(repo, species, "vegetative")
    on = _current(repo, species, key)["expected_harvest_date"]

    sequence = repo.get_sequence_by_species(species)
    assert sequence is not None
    phases = []
    for entry in linear_path(repo.get_entries_for_sequence(sequence.key or "")):
        definition = repo.definitions[entry.phase_definition_key]
        own = effective_entry_values(
            entry.override_duration_days, entry.allows_harvest, sequence.entry_overrides.get(definition.name)
        )
        phases.append(
            SimpleNamespace(key=entry.key, own=own, days=own.duration_days or definition.typical_duration_days)
        )
    row = {
        "growth_phases": [{"_key": p.key, "name": p.key, "typical_duration_days": p.days} for p in phases],
        "phase_histories": [{"_key": "h", "phase_key": key, "entered_at": now.isoformat(), "exited_at": None}],
        "current_phase_key": key,
    }
    spans = {span.key: span for span in CalendarAggregationEngine()._phase_spans(row, now)}
    harvest = next(p for p in phases if p.own.allows_harvest)
    assert spans[harvest.key].start.date() + timedelta(days=harvest.own.harvest_from_day or 0) == on

    plan = visual_state_of(
        PlantStateSource(
            plant_key="p",
            instance_id="P",
            species_key=species,
            planted_on=TODAY,
            phase_key=harvest.key,
            phase_started_on=spans[harvest.key].start.date(),
            phase_typical_days=harvest.days,
            phase_allows_harvest=True,
            phase_harvest_from_day=harvest.own.harvest_from_day,
        ),
        frost_risk=False,
        now=datetime(on.year, on.month, on.day, 12, tzinfo=UTC),
    )
    assert plan.harvest_ready_from == on


@pytest.mark.parametrize(
    ("phase_key", "expected"),
    [("veg", 10), ("bolting", None)],
    ids=["the off-path phase adds no days", "a plant on it has no harvest ahead"],
)
def test_an_off_path_phase_is_no_step_towards_the_harvest(phase_key: str, expected: int | None) -> None:
    """Placed before the harvest phase on purpose, where only the off-path flag tells it from a planned phase."""

    def phase(key: str, order: int, days: int, *, harvest: bool = False, off_path: bool = False) -> dict[str, Any]:
        return {
            "key": key,
            "name": key,
            "sequence_order": order,
            "typical_duration_days": days,
            "allows_harvest": harvest,
            "harvest_from_day": None,
            "is_off_path": off_path,
        }

    harvest = expected_harvest_in_sequence(
        [phase("veg", 1, 10), phase("bolting", 2, 14, off_path=True), phase("ripening", 3, 30, harvest=True)],
        phase_key=phase_key,
        phase_name=phase_key,
        phase_started_on=TODAY,
        planted_on=TODAY,
        today=TODAY,
    )
    assert (harvest.on - TODAY).days == expected if harvest else expected is None


def _legacy_phases() -> list[GrowthPhase]:
    return [
        GrowthPhase(_key="g1", name="vegetative", lifecycle_key="lc", typical_duration_days=30, sequence_order=1),
        GrowthPhase(
            _key="g2",
            name="harvest",
            lifecycle_key="lc",
            typical_duration_days=60,
            sequence_order=2,
            allows_harvest=True,
        ),
    ]


def _legacy_repo(current: GrowthPhase) -> MagicMock:
    lifecycle_repo = MagicMock()
    lifecycle_repo.get_lifecycle_by_species.return_value = LifecycleConfig(
        _key="lc", species_key="unbound", cycle_type=CycleType.ANNUAL
    )
    lifecycle_repo.get_lifecycle_by_key.return_value = lifecycle_repo.get_lifecycle_by_species.return_value
    lifecycle_repo.get_phases_by_lifecycle.return_value = _legacy_phases()
    lifecycle_repo.get_phase_by_key.return_value = current
    return lifecycle_repo


@pytest.mark.parametrize("planted_days_ago", [40, 200])
def test_a_plant_in_the_harvest_phase_of_the_old_model_is_open_since_it_entered_it(
    repo: _Repo, planted_days_ago: int
) -> None:
    """It read "overdue" once planting day plus all phases had passed, although the plant was being harvested."""
    lifecycle_repo = _legacy_repo(_legacy_phases()[1])
    current = _current(repo, "unbound", "g2", 5, planted_days_ago=planted_days_ago, lifecycle_repo=lifecycle_repo)
    assert _harvest(current) == (-5, True)


def test_a_phase_without_a_recorded_start_counts_from_the_planting_day_like_the_garden_plan(repo: _Repo) -> None:
    lifecycle_repo = MagicMock()
    lifecycle_repo.get_lifecycle_by_species.return_value = None
    lifecycle_repo.get_phase_by_key.return_value = None
    key = _entry_key(repo, "Eruca vesicaria", "vegetative")
    plant_repo = MagicMock()
    plant_repo.get_or_raise.return_value = PlantInstance(
        _key="p",
        tenant_key="t",
        instance_id="P",
        species_key="Eruca vesicaria",
        planted_on=TODAY - timedelta(days=4),
        current_phase_key=key,
    )
    lifecycle_repo.get_phase_history.return_value = []
    lifecycle_repo.get_transition_rules.return_value = []
    current = PhaseService(lifecycle_repo, plant_repo, phase_seq_repo=repo).get_current_phase("p")
    assert _harvest(current) == (10, False)


def test_a_sequence_without_entries_leaves_the_growth_phases_in_charge_as_in_the_calendar(
    repo: _Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(repo, "get_entries_for_sequence", lambda _key: [])
    lifecycle_repo = _legacy_repo(_legacy_phases()[0])
    current = _current(repo, "Eruca vesicaria", "g1", 2, planted_days_ago=10, lifecycle_repo=lifecycle_repo)
    assert _harvest(current) == (80, False)
