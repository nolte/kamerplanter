"""#3446 — autumn, winter rest and spring over every seeded perennial sequence: the reminders have to come back.

The real season coupler, phase service, transition engine, care service and care engine; the last test also runs the
real season service, care activator and daily task. The sequences are read from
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
from app.common.enums import CycleType, ReminderType, SeasonPhase, SiteType, TaskStatus, WinterWatering
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.engines.phase_role_map import is_rest_phase
from app.domain.engines.season_state_engine import SeasonStateTransition
from app.domain.models.care_reminder import CareProfile
from app.domain.models.overwintering_profile import OverwinteringProfile
from app.domain.models.phase import PhaseHistory
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.site import Site
from app.domain.services.care_reminder_service import CareReminderService, PlantInPhase
from app.domain.services.dormancy_care_activator import DormancyCareActivator
from app.domain.services.phase_service import PhaseService
from app.domain.services.planting_run_service import RUN_TRANSITION_REASON
from app.domain.services.season_phase_coupler import SeasonPhaseCoupler
from app.domain.services.season_state_service import SeasonStateService
from tests.support.care_daily_run import run_care_reminders
from tests.support.perennial_cycle_fakes import FakePhaseRepo, FakePhaseSequenceRepo, FakePlantRepo
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo

TENANT, PLANT, SPECIES = "tenant-1", "plant-1", "species-1"
SITE = Site(key="site-1", tenant_key=TENANT, name="Garden", type=SiteType.OUTDOOR)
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


def _order(name: str, phase: str) -> int:
    return next(e["sequence_order"] for e in SEQUENCES[name] if e["phase_name"] == phase)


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
            site_key=SITE.key,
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
        self.name = name
        self.phases = phases
        self.phase_service = PhaseService(self.histories, self.plants, phases)
        self.coupler = SeasonPhaseCoupler(self.phase_service, self.histories, phases)
        self.tasks = FakeTaskRepo()
        self.engine = CareReminderEngine()
        self.profile = CareProfile(_key="cp", plant_key=PLANT, auto_create_watering_task=True, created_at=started)
        care = MagicMock()
        care.get_last_confirmation.return_value = None
        care.get_profile_by_plant_key.side_effect = lambda _key: self.profile
        care.get_all_profiles.side_effect = lambda: [self.profile]
        care.update_profile.side_effect = self._store_profile
        care.count_plants_without_profile.return_value = 0
        self.care_repo = care
        self.care = CareReminderService(
            care,
            self.engine,
            self.tasks,
            plant_repo=self.plants,
            lifecycle_repo=self.histories,
            phase_seq_repo=phases,
        )

    def _store_profile(self, _key: str, profile: CareProfile) -> CareProfile:
        self.profile = profile
        return profile

    def move(self, phase: str, on: str) -> None:
        """The user changes the phase by hand."""
        order = _order(self.name, phase)
        with freeze_time(on):
            self.phase_service.transition_phase(
                PLANT, self.phases.entry_key(self.name, order), tenant_key=TENANT, force=True
            )

    def move_with_run(self, phase: str, on: str) -> None:
        """The planting run of the plant changes its phase and takes the plant along."""
        self.phase_service._transition_engine.move_with_run(
            self.plant,
            self.phases.entry_key(self.name, _order(self.name, phase)),
            reason=RUN_TRANSITION_REASON,
            at=datetime.fromisoformat(on).replace(tzinfo=UTC),
        )

    def season(self, to_phase: SeasonPhase, on: str, setting: WinterWatering | None) -> None:
        """The site changes its season: the real side effects of the season service."""
        overwintering = MagicMock()
        overwintering.get_profile_by_plant_key.return_value = OverwinteringProfile.model_construct(
            key="ow-1",
            plant_key=PLANT,
            winter_watering=setting,
            storage_check_interval_days=None,
            dormancy_care_active=self.profile.dormancy_care_mode,
        )
        service = SeasonStateService(
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            DormancyCareActivator(self.care_repo),
            self.care,
            overwintering,
            self.plants,
            MagicMock(get_locations_by_site=MagicMock(return_value=[])),
            phase_coupler=self.coupler,
        )
        with freeze_time(on):
            service._apply_side_effects(
                SITE,
                SeasonStateTransition(
                    changed=True,
                    from_phase=SeasonPhase.GROWING,
                    to_phase=to_phase,
                    season_year=2026,
                    consecutive_signal_days=0,
                    reason_i18n_key="pages.season.trigger.frostForecast",
                ),
            )

    def run_daily(self, monkeypatch: pytest.MonkeyPatch, on: str) -> set[ReminderType | None]:
        """The open watering and fertilizing tasks after the real daily run."""
        with freeze_time(on):
            run_care_reminders(
                monkeypatch,
                care_service=self.care,
                plant_repo=self.plants,
                lifecycle_repo=self.histories,
                phase_seq_repo=self.phases,
                nutrient_plan_repo=MagicMock(),
                task_repo=self.tasks,
            )
        return {t.reminder_type for t in self.tasks.store if t.status == TaskStatus.PENDING} & BOTH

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
        was = self.care.watering_days_now(PLANT, tenant_key=TENANT)
        self.profile = self.profile.model_copy(update={"dormancy_care_mode": True, "dormancy_watering": setting})
        with freeze_time(f"{year}-12-01"):
            self.coupler.enter_dormancy(self.plant)
            self.care.redetermine_open_care_task(PLANT, ReminderType.WATERING, was=was, tenant_key=TENANT)

    def spring(self, year: int) -> bool:
        was = self.care.watering_days_now(PLANT, tenant_key=TENANT)
        self.profile = self.profile.model_copy(update={"dormancy_care_mode": False, "dormancy_watering": None})
        with freeze_time(f"{year}-04-01"):
            moved = self.coupler.restart_cycle(self.plant)
            self.care.redetermine_open_care_task(PLANT, ReminderType.WATERING, was=was, tenant_key=TENANT)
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


def _growing_entries(*, terminal: bool) -> list[tuple[str, str]]:
    """Every growing phase of the resting sequences that is, or is not, the end of its sequence."""
    return [
        (name, e["phase_name"])
        for name in RESTING
        for e in SEQUENCES[name]
        if not is_rest_phase(e["phase_name"]) and bool(e.get("is_terminal")) is terminal
    ]


@pytest.mark.parametrize(("name", "phase"), _growing_entries(terminal=False))
def test_ending_the_rest_by_hand_counts_the_cycle_and_spring_leaves_the_plant_there(name: str, phase: str) -> None:
    """The user may skip ``sprouting``: any phase that grows on begins the new cycle, and spring does not lead back."""
    garden = _Garden(name, _growing(name)[0])
    garden.winter(2026, None)
    garden.move(phase, "2027-02-10")
    assert garden.cycles() == [1, 1, 2]

    assert not garden.spring(2027)
    assert garden.phase == phase
    assert garden.cycles() == [1, 1, 2]

    garden.winter(2027, None)
    assert garden.spring(2028)
    assert max(garden.cycles()) == 3


@pytest.mark.parametrize("back_to_rest", [False, True], ids=["spring at once", "rest again first"])
@pytest.mark.parametrize(("name", "phase"), _growing_entries(terminal=True))
def test_a_run_that_pulls_a_resting_plant_into_the_last_phase_ends_no_rest(
    name: str, phase: str, back_to_rest: bool
) -> None:
    """The season put the plant to rest, its run was still in summer and now goes on to ``senescence``."""
    garden = _Garden(name, _growing(name)[0])
    garden.winter(2026, None)
    rest = garden.phase
    garden.move_with_run(phase, "2026-12-20")
    assert garden.cycles() == [1, 1, 1]
    if back_to_rest:
        garden.move_with_run(rest, "2027-01-10")

    assert garden.spring(2027)
    assert garden.phase not in (phase, rest)
    assert garden.cycles()[-1] == 2

    garden.winter(2027, None)
    assert garden.spring(2028)
    assert max(garden.cycles()) == 3


def test_a_run_that_pulls_a_plant_back_out_of_its_new_rest_counts_nothing() -> None:
    """``senescence -> dormancy`` began the cycle; going back to ``senescence`` and on again begins no other."""
    garden = _Garden("perennial_standard", _order("perennial_standard", "senescence"))
    garden.winter(2026, None)
    garden.move_with_run("senescence", "2026-12-20")
    garden.move_with_run("dormancy", "2027-01-10")
    assert garden.spring(2027)

    assert garden.cycles() == [1, 2, 2, 2, 2]


def test_a_second_rest_inside_the_cycle_counts_no_cycle() -> None:
    garden = _Garden("cam_double_rest", 0)
    for year in (2026, 2027):
        garden.winter(year, None)
        garden.spring(year + 1)
        assert max(garden.cycles()) == year - 2024

        garden.move("flowering", f"{year + 1}-05-01")
        garden.move("summer_rest", f"{year + 1}-06-15")
        garden.move("active_growth", f"{year + 1}-09-01")
        assert max(garden.cycles()) == year - 2024


def test_two_rests_in_a_row_count_one_cycle() -> None:
    """Without a season signal the plant runs through both rests in sequence order."""
    garden = _Garden("cam_double_rest", 0)
    garden.move("winter_hull_change", "2026-12-01")
    garden.move("summer_rest", "2027-03-01")
    garden.move("active_growth", "2027-08-01")

    assert garden.cycles() == [1, 1, 1, 2]


def test_undoing_the_end_of_the_rest_restores_the_cycle_number() -> None:
    """The undo of a run transition marks the new entry undone and reopens the closed one (REQ-013 §4.3b)."""
    garden = _Garden("perennial_standard", _order("perennial_standard", "vegetative"))
    garden.winter(2026, None)
    before = garden.plant.model_copy()
    garden.move("vegetative", "2027-02-10")
    assert garden.cycles() == [1, 1, 2]

    rest, growth = garden.histories.get_phase_history(PLANT)[-2:]
    growth.undone_at = growth.exited_at = datetime(2027, 2, 10, 1, tzinfo=UTC)
    rest.exited_at = None
    garden.plants.write_phase(PLANT, before)
    assert garden.cycles() == [1, 1]

    # An undone end of the rest neither counts nor keeps spring from moving the plant.
    assert garden.spring(2027)
    assert garden.phase == "sprouting"
    assert garden.cycles() == [1, 1, 2]


@pytest.mark.parametrize("setting", [None, WinterWatering.NONE, WinterWatering.MINIMAL])
def test_the_season_service_and_the_daily_run_take_a_plant_through_autumn_and_spring(
    setting: WinterWatering | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    garden = _Garden("perennial_standard", _order("perennial_standard", "vegetative"))
    assert garden.run_daily(monkeypatch, "2026-09-15") == BOTH

    garden.season(SeasonPhase.WINTER_DORMANCY, "2026-12-01", setting)
    assert garden.phase == "dormancy"
    assert garden.profile.dormancy_care_mode is True
    in_winter = set() if setting == WinterWatering.NONE else {ReminderType.WATERING}
    assert garden.run_daily(monkeypatch, "2026-12-02") == in_winter

    garden.season(SeasonPhase.PRE_SPRING, "2027-04-01", setting)
    assert garden.phase == "sprouting"
    assert garden.profile.dormancy_care_mode is False
    assert garden.run_daily(monkeypatch, "2027-04-02") == BOTH
