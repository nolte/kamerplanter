"""#3465 — which interval a watering reminder uses, with the values the seed files ship.

Operator decision 2026-12-30: the first source that has a value decides - set by the user, learned, species or
cultivar, phase, general template. The service, the engine and the seed data are the real ones; the repositories are
doubles that answer with the seeded documents.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from functools import cache
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import ConfirmAction, ReminderType, StressTolerance
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.models.care_reminder import CareConfirmation, CareProfile
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.phase_sequence import PhaseDefinition, PhaseSequence, PhaseSequenceEntry
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.species import Cultivar, Species, WateringGuide
from app.domain.models.task import Task
from app.domain.services.care_reminder_service import CareReminderService
from app.migrations.yaml_loader import load_yaml

TENANT = "tenant-a"
#: No winter month, so the winter multiplier of a profile stays out of the numbers.
TODAY = date(2026, 6, 15)
_PLANT_FILES = ("plant_info_indoor_2.yaml", "plant_info_indoor_3.yaml")


@pytest.fixture(autouse=True)
def _in_june(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.domain.engines.care_reminder_engine.today_utc", lambda: TODAY)


@cache
def _phase_definitions() -> dict[str, PhaseDefinition]:
    rows = load_yaml("phase_sequences.yaml")["phase_definitions"]
    return {row["name"]: PhaseDefinition(key=f"def-{row['name']}", **row) for row in rows}


@cache
def _seeded(scientific_name: str) -> tuple[WateringGuide | None, tuple[tuple[str, int | None], ...]]:
    """Watering guide and ``(phase, days)`` of the species' own growth phases, as the seed loaders write them."""
    for filename in _PLANT_FILES:
        data = load_yaml(filename)
        phases = data["growth_phases"].get(scientific_name)
        if phases is None:
            continue
        guide = data["species_enrichment"].get(scientific_name, {}).get("watering_guide")
        days = [(p["name"], p["requirement_profile"].get("irrigation_frequency_days")) for p in phases]
        return (
            WateringGuide(**guide) if guide else None,
            tuple((name, int(value) if value else None) for name, value in days),
        )
    defaults = load_yaml("species.yaml")["default_phases"]
    return None, tuple((p["name"], p["watering_interval_days"]) for p in defaults)


class Bench:
    """One plant of a seeded species in one phase of its sequence, and the service that reminds of it."""

    def __init__(
        self,
        scientific_name: str,
        family: str,
        phase: str,
        *,
        profile: CareProfile | None = None,
        cultivar: Cultivar | None = None,
    ) -> None:
        guide, own_phases = _seeded(scientific_name)
        definitions = dict(_phase_definitions())
        self.species = Species(key="sp", scientific_name=scientific_name, family_key=family, watering_guide=guide)
        self.plant = PlantInstance(
            key="p1",
            instance_id="P1",
            plant_name="Plant",
            tenant_key=TENANT,
            species_key="sp",
            cultivar_key=cultivar.key if cultivar else None,
            planted_on=date(2026, 1, 1),
            current_phase_key=f"entry-{phase}",
        )
        self.sequence = PhaseSequence(key="seq", name="seq", is_system=True)
        self.definitions = definitions
        self.last: CareConfirmation | None = None
        self.confirmations: list[CareConfirmation] = []
        self.tasks: list[Task] = []
        self.stored = profile

        care_repo = MagicMock()
        care_repo.get_profile_by_plant_key.side_effect = lambda _key: self.stored
        care_repo.create_linked_profile.side_effect = lambda new, _key: self._store(
            new.model_copy(update={"key": "cp"})
        )
        care_repo.update_profile.side_effect = lambda _key, new: self._store(new)
        care_repo.get_last_confirmation.side_effect = self._last_of
        care_repo.get_confirmations_by_plant.side_effect = lambda *_a, **_k: self.confirmations[-10:]
        care_repo.create_confirmation_logged.side_effect = self._confirm

        plant_repo = MagicMock()
        plant_repo.get_by_key.side_effect = lambda _key: self.plant
        plant_repo.get_all.side_effect = lambda *_a, **_k: ([self.plant], 1)

        species_repo = MagicMock()
        species_repo.get_by_key.return_value = self.species
        species_repo.get_cultivar_by_key.return_value = cultivar

        lifecycle_repo = MagicMock()
        lifecycle_repo.get_phase_by_key.return_value = None
        lifecycle_repo.get_lifecycle_by_species.return_value = LifecycleConfig(key="lc", species_key="sp")
        lifecycle_repo.get_phases_by_lifecycle.return_value = [
            GrowthPhase(
                key=f"gp-{name}",
                name=name,
                typical_duration_days=30,
                sequence_order=number,
                stress_tolerance=StressTolerance.MEDIUM,
                watering_interval_days=days,
            )
            for number, (name, days) in enumerate(own_phases)
        ]
        self.lifecycle_repo = lifecycle_repo

        phase_seq_repo = MagicMock()
        phase_seq_repo.get_entry_by_key.side_effect = lambda key: (
            PhaseSequenceEntry(key=key, phase_sequence_key="seq", phase_definition_key=f"def-{key[6:]}")
            if key.startswith("entry-")
            else None
        )
        phase_seq_repo.get_definition_by_key.side_effect = lambda key: self.definitions[key[4:]]
        phase_seq_repo.get_sequence_by_key.side_effect = lambda _key: self.sequence

        task_repo = MagicMock()
        task_repo.find_open_care_task.side_effect = lambda *_a, **_k: self.tasks[-1] if self.tasks else None
        task_repo.create_task.side_effect = self._create_task
        task_repo.update_task.side_effect = lambda _key, task: task
        task_repo.list_deferred_watering_tasks.return_value = []

        self.service = CareReminderService(
            care_repo,
            CareReminderEngine(),
            task_repo,
            plant_repo=plant_repo,
            lifecycle_repo=lifecycle_repo,
            phase_seq_repo=phase_seq_repo,
            species_repo=species_repo,
            family_name_resolver=lambda key: key,
        )
        if self.stored is None:
            self.service.get_or_create_profile("p1", may_create=True, tenant_key=TENANT)

    def _store(self, profile: CareProfile) -> CareProfile:
        self.stored = profile
        return profile

    def _last_of(self, _plant: str, reminder_type: ReminderType) -> CareConfirmation | None:
        return self.last if reminder_type == ReminderType.WATERING else None

    def _confirm(self, confirmation: CareConfirmation, **_kwargs: Any) -> CareConfirmation:
        self.confirmations.append(confirmation)
        return confirmation

    def _create_task(self, task: Task) -> Task:
        task = task.model_copy(update={"key": f"t{len(self.tasks)}"})
        self.tasks.append(task)
        return task

    def watered(self, days_ago: int) -> None:
        self.last = CareConfirmation(
            plant_key="p1",
            care_profile_key="cp",
            reminder_type=ReminderType.WATERING,
            action=ConfirmAction.CONFIRMED,
            confirmed_at=datetime(TODAY.year, TODAY.month, TODAY.day, 8, tzinfo=UTC) - timedelta(days=days_ago),
        )

    @property
    def interval(self) -> int | None:
        assert self.stored is not None
        return self.service._watering_interval_now(self.stored)

    def set_by_user(self, **fields: Any) -> None:
        self.service.update_profile("p1", fields, tenant_key=TENANT)

    def dashboard_date(self) -> str | None:
        entries = self.service.get_care_dashboard_for_tenant(tenant_key=TENANT)
        return next((e.due_date for e in entries if e.reminder_type == ReminderType.WATERING), None)

    def next_task(self) -> Task:
        assert self.stored is not None
        self.service.ensure_next_watering_task(self.stored, tenant_key=TENANT)
        return self.tasks[-1]


zamioculcas: Callable[..., Bench] = lambda phase="active_growth", **k: Bench(  # noqa: E731
    "Zamioculcas zamiifolia", "Araceae", phase, **k
)
mammillaria: Callable[..., Bench] = lambda phase="active_growth", **k: Bench(  # noqa: E731
    "Mammillaria spp.", "Cactaceae", phase, **k
)
tomato: Callable[..., Bench] = lambda phase="flowering", **k: Bench(  # noqa: E731
    "Solanum lycopersicum", "Solanaceae", phase, **k
)


# ── species value before phase value ─────────────────────────────────────────


@pytest.mark.parametrize("phase", ["active_growth", "flowering"])
@pytest.mark.parametrize("species", [zamioculcas, mammillaria], ids=["zamioculcas", "mammillaria"])
def test_a_drought_plant_is_reminded_within_the_range_of_its_fact_sheet(
    species: Callable[..., Bench], phase: str
) -> None:
    """Both fact sheets state 14-21 days; the shared phases state 5 (active growth) and 2 (flowering)."""
    assert species(phase).interval == 17


def test_a_species_that_drinks_more_than_its_phase_keeps_its_shorter_interval() -> None:
    assert Bench("Fittonia albivenis", "Acanthaceae", "active_growth").interval == 4


@pytest.mark.parametrize(("phase", "days"), [("seedling", 2), ("vegetative", 3), ("flowering", 2), ("fruiting", 2)])
def test_a_tomato_keeps_the_interval_of_its_phase(phase: str, days: int) -> None:
    """Its growth phases are the shared defaults, so it has no value of its own and the phase decides."""
    assert tomato(phase).interval == days


def test_a_cultivars_interval_for_the_phase_goes_before_the_species() -> None:
    cultivar = Cultivar(key="cv", name="Raven", species_key="sp", phase_watering_overrides={"active_growth": 20})
    assert zamioculcas(cultivar=cultivar).interval == 20


def test_the_species_own_sequence_states_a_species_value() -> None:
    """A phase someone defined for this species only is no shared phase, unlike the same phase in a shared sequence."""
    bench = mammillaria()
    bench.definitions["active_growth"] = PhaseDefinition(
        key="def-active_growth", name="active_growth", watering_interval_days=19, is_system=False
    )
    assert bench.interval == 17

    bench.sequence = PhaseSequence(key="seq", name="Mammillaria", species_key="sp", is_system=False)
    bench.service._phase_values.clear()
    assert bench.interval == 19


# ── the user first ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("days", [9, 25])
@pytest.mark.parametrize(
    "bench", [lambda: zamioculcas(), lambda: tomato("vegetative"), lambda: tomato("fruiting")], ids=str
)
def test_a_changed_interval_is_used_in_every_phase_that_is_no_rest(bench: Callable[[], Bench], days: int) -> None:
    plant = bench()
    plant.set_by_user(watering_interval_days=days)
    assert plant.interval == days


def test_the_changed_interval_moves_the_open_task() -> None:
    plant = tomato()
    plant.watered(days_ago=1)
    assert plant.next_task().due_date == datetime(2026, 6, 16, tzinfo=UTC)

    plant.set_by_user(watering_interval_days=9)

    assert plant.tasks[-1].due_date == datetime(2026, 6, 23, tzinfo=UTC)
    assert plant.tasks[-1].instruction == "Water Plant (every 9 days)."


def test_editing_another_field_does_not_make_the_interval_the_users() -> None:
    plant = tomato()
    assert plant.stored is not None
    # The dialog sends the whole form back, the unchanged interval included.
    plant.set_by_user(notes="by the window", watering_interval_days=plant.stored.watering_interval_days)
    assert plant.interval == 2


def test_a_reset_makes_the_interval_a_generated_one_again_and_moves_the_task() -> None:
    plant = tomato()
    plant.watered(days_ago=1)
    plant.set_by_user(watering_interval_days=9)
    assert plant.tasks[-1].due_date == datetime(2026, 6, 23, tzinfo=UTC)

    plant.service.reset_profile("p1", tenant_key=TENANT)

    assert plant.interval == 2
    assert plant.tasks[-1].due_date == datetime(2026, 6, 16, tzinfo=UTC)


# ── what stays in front ──────────────────────────────────────────────────────


@pytest.mark.parametrize("phase", ["winter_rest", "dormancy", "summer_rest", "rest_phase"])
def test_a_rest_phase_keeps_its_own_interval(phase: str) -> None:
    plant = mammillaria(phase)
    before = _phase_definitions()[phase].watering_interval_days
    assert plant.interval == before
    plant.set_by_user(watering_interval_days=10)
    assert plant.interval == before


# ── one answer everywhere ────────────────────────────────────────────────────


@pytest.mark.parametrize("bench", [zamioculcas, mammillaria, tomato], ids=["zamioculcas", "mammillaria", "tomato"])
def test_dashboard_and_task_show_the_same_date(bench: Callable[..., Bench]) -> None:
    plant = bench()
    interval = plant.interval
    assert interval is not None
    plant.watered(days_ago=interval)

    assert plant.dashboard_date() == TODAY.isoformat()
    task = plant.next_task()
    assert task.due_date == datetime(2026, 6, 15, tzinfo=UTC)
    assert task.instruction == f"Water Plant (every {interval} days)."


# ── learning ─────────────────────────────────────────────────────────────────


def _confirm_every(plant: Bench, days: int, times: int, *, base: int | None) -> None:
    """The plant was watered every ``days`` days, the last time ``days`` days ago."""
    now = datetime.now(UTC)
    plant.confirmations = [
        CareConfirmation(
            plant_key="p1",
            care_profile_key="cp",
            reminder_type=ReminderType.WATERING,
            action=ConfirmAction.CONFIRMED,
            confirmed_at=now - timedelta(days=days * number),
            interval_base_days=base,
        )
        for number in range(times, 0, -1)
    ]


def _water_now(plant: Bench) -> None:
    plant.service.confirm_reminder("p1", ReminderType.WATERING, tenant_key=TENANT, user_key="u")


def test_the_five_day_reminders_of_the_past_teach_nothing() -> None:
    plant = mammillaria()
    _confirm_every(plant, 5, 4, base=None)
    _water_now(plant)
    assert plant.interval == 17
    assert plant.confirmations[-1].interval_base_days == 17
    assert plant.confirmations[-1].interval_at_time == 17


def test_the_plant_learns_from_the_interval_it_is_reminded_with() -> None:
    plant = mammillaria()
    _confirm_every(plant, 20, 4, base=17)
    _water_now(plant)
    assert plant.interval == 18


def test_a_tomato_learns_around_the_interval_of_its_phase() -> None:
    """Around the 3 days of the phase, not around the interval of the care template."""
    plant = tomato("vegetative")
    _confirm_every(plant, 2, 4, base=3)
    _water_now(plant)
    assert plant.interval == 2


def test_nothing_is_learned_around_an_interval_the_user_set() -> None:
    plant = mammillaria()
    plant.set_by_user(watering_interval_days=12)
    _confirm_every(plant, 9, 4, base=12)
    _water_now(plant)
    assert plant.interval == 12
    assert plant.stored is not None and plant.stored.watering_interval_learned is None
