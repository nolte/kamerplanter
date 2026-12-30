"""#3446 — autumn, winter rest and spring over every seeded perennial sequence: the reminders have to come back.

The real season coupler, phase service, transition engine, care service and care engine. The sequences are read from
the seed file, so a new one is covered as soon as it is added.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml
from freezegun import freeze_time

import app.migrations
from app.common.enums import CycleType, ReminderType, TaskStatus
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.engines.phase_role_map import is_rest_phase
from app.domain.models.care_reminder import CareProfile
from app.domain.models.phase import PhaseHistory
from app.domain.models.plant_instance import PlantInstance
from app.domain.services.care_reminder_service import CareReminderService, PlantInPhase
from app.domain.services.phase_service import PhaseService
from app.domain.services.season_phase_coupler import SeasonPhaseCoupler
from tests.support.perennial_cycle_fakes import FakePhaseRepo, FakePhaseSequenceRepo, FakePlantRepo
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo

TENANT, PLANT, SPECIES = "tenant-1", "plant-1", "species-1"
_SEED = yaml.safe_load(
    (Path(app.migrations.__file__).parent / "seed_data" / "phase_sequences.yaml").read_text(encoding="utf-8")
)
SEQUENCES = {
    s["name"]: sorted(s["entries"], key=lambda e: e["sequence_order"])
    for s in _SEED["phase_sequences"]
    if s["cycle_type"] == CycleType.PERENNIAL.value and s.get("cycle_restart_entry_order") is not None
}
_ANCHOR = {s["name"]: s.get("cycle_restart_entry_order") for s in _SEED["phase_sequences"]}
#: The ones whose plants the season moves into a rest phase.
RESTING = [name for name, entries in SEQUENCES.items() if any(is_rest_phase(e["phase_name"]) for e in entries)]
#: Phases in which no setting brings a watering reminder.
_NEVER_WATERED = {"dry_storage", "winter_hull_change"}


def _growing(name: str) -> list[int]:
    return [e["sequence_order"] for e in SEQUENCES[name] if not is_rest_phase(e["phase_name"])]


class _Garden:
    def __init__(self, name: str, start_order: int) -> None:
        phases = FakePhaseSequenceRepo()
        phases.add_sequence(
            name,
            [
                (
                    e["phase_name"],
                    e["sequence_order"],
                    e.get("override_duration_days") or 30,
                    bool(e.get("is_terminal")),
                    bool(e.get("is_recurring")),
                    bool(e.get("allows_harvest")),
                )
                for e in SEQUENCES[name]
            ],
            cycle_restart_entry_order=_ANCHOR[name],
            species_keys=[SPECIES],
        )
        started = datetime(2026, 5, 1, tzinfo=UTC)
        plant = PlantInstance(
            _key=PLANT,
            tenant_key=TENANT,
            instance_id="P-1",
            species_key=SPECIES,
            planted_on=date(2025, 4, 1),
            current_phase_key=phases.entry_key(name, start_order),
            current_phase_started_at=started,
        )
        self.plants = FakePlantRepo([plant])
        self.histories = FakePhaseRepo()
        self.histories.create_phase_history(
            PhaseHistory(
                plant_instance_key=PLANT,
                phase_key=plant.current_phase_key or "",
                phase_name="",
                entered_at=started,
                transition_reason="planted",
                cycle_number=1,
            )
        )
        self.coupler = SeasonPhaseCoupler(PhaseService(self.histories, self.plants, phases), self.histories, phases)
        self.tasks = FakeTaskRepo()
        self.engine = CareReminderEngine()
        self.profile = CareProfile(_key="cp", plant_key=PLANT, auto_create_watering_task=True, created_at=started)
        care = MagicMock()
        care.get_last_confirmation.return_value = None
        care.get_profile_by_plant_key.side_effect = lambda _key: self.profile
        self.care = CareReminderService(
            care,
            self.engine,
            self.tasks,
            plant_repo=self.plants,
            lifecycle_repo=self.histories,
            phase_seq_repo=phases,
        )

    @property
    def plant(self) -> PlantInstance:
        return self.plants.get_or_raise(PLANT)

    @property
    def phase(self) -> str:
        return self.care.current_phase_name(self.plant) or ""

    def reminders(self) -> set[ReminderType]:
        """What a daily run leaves the plant with: an open watering task, a fertilizing reminder."""
        current = PlantInPhase(self.plant, self.phase)
        self.care.close_silenced_care_tasks(current, self.profile, tenant_key=TENANT)
        self.care.ensure_next_watering_task(self.profile, tenant_key=TENANT, current=current)
        found = {t.reminder_type for t in self.tasks.store if t.status == TaskStatus.PENDING and t.reminder_type}
        if self.engine.should_generate_reminder(
            self.profile, ReminderType.FERTILIZING, self.phase, month=4, has_nutrient_plan=True
        ):
            found.add(ReminderType.FERTILIZING)
        return found

    def winter(self, year: int, setting: str | None) -> None:
        self.profile = self.profile.model_copy(update={"dormancy_care_mode": True, "dormancy_watering": setting})
        with freeze_time(f"{year}-12-01"):
            self.coupler.enter_dormancy(self.plant)
            self.care.redetermine_open_care_task(PLANT, ReminderType.WATERING, tenant_key=TENANT)

    def spring(self, year: int) -> bool:
        self.profile = self.profile.model_copy(update={"dormancy_care_mode": False, "dormancy_watering": None})
        with freeze_time(f"{year}-04-01"):
            moved = self.coupler.restart_cycle(self.plant)
            self.care.redetermine_open_care_task(PLANT, ReminderType.WATERING, tenant_key=TENANT)
        return moved

    def cycles(self) -> list[int]:
        return [h.cycle_number for h in self.histories.get_phase_history(PLANT)]


BOTH = {ReminderType.WATERING, ReminderType.FERTILIZING}


@pytest.mark.parametrize("setting", [None, "none", "minimal"])
@pytest.mark.parametrize("name", SEQUENCES)
def test_watering_and_fertilizing_return_in_spring(name: str, setting: str | None) -> None:
    garden = _Garden(name, _growing(name)[0])
    with freeze_time("2026-10-01"):
        assert garden.reminders() == BOTH

    garden.winter(2026, setting)
    with freeze_time("2026-12-02"):
        in_winter = garden.reminders()
    assert (ReminderType.WATERING in in_winter) is (setting != "none" and garden.phase not in _NEVER_WATERED)
    assert is_rest_phase(garden.phase) is (name in RESTING)
    if name in RESTING:
        assert ReminderType.FERTILIZING not in in_winter

    garden.spring(2027)
    with freeze_time("2027-04-02"):
        assert garden.reminders() == BOTH, garden.phase


@pytest.mark.parametrize("name", [n for n, entries in SEQUENCES.items() if is_rest_phase(entries[0]["phase_name"])])
def test_a_new_plant_in_june_is_watered_in_the_rest_phase_it_starts_in(name: str) -> None:
    garden = _Garden(name, SEQUENCES[name][0]["sequence_order"])

    with freeze_time("2026-06-01"):
        assert garden.reminders() == {ReminderType.WATERING}

    # Its first spring begins the cycle it is already in, not a second one.
    assert garden.spring(2027)
    assert garden.cycles() == [1, 1]


@pytest.mark.parametrize("start", [0, -1], ids=["from the first growing phase", "from the last growing phase"])
@pytest.mark.parametrize("name", RESTING)
def test_each_winter_counts_one_cycle(name: str, start: int) -> None:
    garden = _Garden(name, _growing(name)[start])

    for year in (2026, 2027):
        garden.winter(year, None)
        assert garden.spring(year + 1)
        assert not garden.spring(year + 1), "a second evaluation of the same spring moves nothing"
        assert max(garden.cycles()) == year - 2024
        assert garden.cycles() == sorted(garden.cycles())

    history = garden.histories.get_phase_history(PLANT)
    assert [h.phase_key for h in history if h.exited_at is None] == [garden.plant.current_phase_key]
    assert all(earlier.exited_at == later.entered_at for earlier, later in zip(history, history[1:], strict=False))
