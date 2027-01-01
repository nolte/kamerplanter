"""F-24 acceptance-2 (REQ-022 §4) — the care dashboard as the dashboard widgets read it, and answering a reminder once.

The real care service over the stateful in-memory task repository; the confirmation store enforces the unique index of
``care_confirmations`` (``completion_client_event_id`` per plant), which the double answer of one reminder runs into.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.datetimes import today_utc
from app.common.enums import ReminderType, SiteType, TaskStatus
from app.common.exceptions import CareReminderAnsweredError, DuplicateError, NotFoundError, WriteConflictError
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.models.care_reminder import CareConfirmation, CareDashboardEntry, CareProfile
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.site import Location, Site
from app.domain.models.task import Task, WateringDeferral
from app.domain.models.watering_log import WateringLog
from app.domain.services.care_reminder_service import CareReminderService, build_care_reminder_task
from tests.support.transition_fakes import fake_transition
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo

TENANT = "tenant"
WATERING, FERTILIZING = ReminderType.WATERING, ReminderType.FERTILIZING
TODAY = today_utc()


def _day(offset: int) -> datetime:
    return datetime(TODAY.year, TODAY.month, TODAY.day, 9, tzinfo=UTC) + timedelta(days=offset)


def _location(key: str, parent: str | None = None, site: str = "s1") -> Location:
    return Location(_key=key, name=key.title(), site_key=site, parent_location_key=parent, area_m2=1.0)


class _World:
    """Three plants: one in the greenhouse, one in a bed inside it, one on the balcony. All watered every 7 days."""

    def __init__(self, *tasks: Task) -> None:
        self.tasks = FakeTaskRepo(list(tasks))
        self.confirmations: list[CareConfirmation] = []
        self.logs: dict[str, WateringLog] = {}
        self.watered_by_plan: set[str] = set()
        locations = {
            "greenhouse": _location("greenhouse"),
            "bed": _location("bed", "greenhouse"),
            "balcony": _location("balcony"),
            "foreign": _location("foreign", site="s-foreign"),
        }
        sites = {
            "s1": Site(_key="s1", name="Garden", type=SiteType.INDOOR, tenant_key=TENANT),
            "s-foreign": Site(_key="s-foreign", name="X", type=SiteType.INDOOR, tenant_key="other"),
        }
        self.plants = [
            PlantInstance(
                _key=key,
                tenant_key=TENANT,
                instance_id=f"no-{key}",
                species_key="sp",
                plant_name=key.title(),
                planted_on=date(2024, 1, 1),
                location_key=location,
                photo_refs=photos,
                cover_photo_ref=cover,
            )
            for key, location, photos, cover in (
                ("aloe", "greenhouse", ["p1", "p2"], "p2"),
                ("basil", "bed", ["p3"], None),
                ("cress", "balcony", [], None),
            )
        ]
        care = MagicMock()
        care.get_profile_by_plant_key.side_effect = lambda key: CareProfile(
            _key=f"cp-{key}",
            plant_key=key,
            watering_interval_days=7,
            winter_watering_multiplier=1.0,
            adaptive_learning_enabled=False,
        )
        care.get_last_confirmation.side_effect = self.last
        care.last_confirmation_key.side_effect = lambda *args: getattr(self.last(*args), "key", None)
        care.create_confirmation.side_effect = self._insert
        care.create_confirmations.side_effect = lambda items: [self._insert(item) for item in items]
        care.create_confirmation_logged.side_effect = lambda confirmation, **_k: self._insert(confirmation)
        self.care = care
        plant_repo = MagicMock()
        plant_repo.get_all.side_effect = lambda *_a, **_k: (self.plants, len(self.plants))
        plant_repo.get_by_key.side_effect = lambda key: next((p for p in self.plants if p.key == key), None)
        site_repo = MagicMock()
        site_repo.get_site_by_key.side_effect = sites.get
        site_repo.get_location_by_key.side_effect = locations.get
        site_repo.get_locations_by_site.side_effect = lambda key: [x for x in locations.values() if x.site_key == key]
        log_repo = MagicMock()
        log_repo.create.side_effect = self._log
        completion = MagicMock()
        completion.transition.side_effect = lambda **_k: fake_transition(
            tasks=self.tasks,
            care=care,
            watering_logs=log_repo,
            stores=[self.tasks.store, self.confirmations, self.logs],
        )
        self.service = CareReminderService(
            care,
            CareReminderEngine(),
            self.tasks,  # type: ignore[arg-type]
            plant_repo=plant_repo,
            watering_log_repo=log_repo,
            site_repo=site_repo,
            species_repo=MagicMock(get_by_key=MagicMock(return_value=None)),
            nutrient_plan_repo=MagicMock(get_plant_plan=MagicMock(return_value=None)),
            plants_watered_by_a_plan=lambda _tenant: self.watered_by_plan,
            completion=completion,
        )

    def last(self, plant_key: str, reminder_type: ReminderType) -> CareConfirmation | None:
        own = [c for c in self.confirmations if (c.plant_key, c.reminder_type) == (plant_key, reminder_type)]
        return max(own, key=lambda c: c.confirmed_at, default=None)

    def _insert(self, confirmation: CareConfirmation) -> CareConfirmation:
        claim = confirmation.completion_client_event_id
        if claim and any(
            (c.plant_key, c.completion_client_event_id) == (confirmation.plant_key, claim) for c in self.confirmations
        ):
            raise DuplicateError("care_confirmations", "completion_client_event_id", claim)
        stored = confirmation.model_copy(update={"key": f"c{len(self.confirmations) + 1}"})
        self.confirmations.append(stored)
        return stored

    def _log(self, log: WateringLog) -> WateringLog:
        stored = log.model_copy(update={"key": f"log{len(self.logs) + 1}"})
        self.logs[stored.key or ""] = stored
        return stored

    def watered(self, plant_key: str, days_ago: int) -> None:
        self.confirmations.append(
            CareConfirmation(
                _key=f"old-{plant_key}",
                plant_key=plant_key,
                care_profile_key="cp",
                reminder_type=WATERING,
                action="confirmed",
                confirmed_at=_day(-days_ago),
            )
        )

    def entries(self, **filters: Any) -> dict[str, CareDashboardEntry]:
        rows = self.service.get_care_dashboard_for_tenant(
            tenant_key=TENANT, **({"reminder_types": [WATERING]} | filters)
        )
        assert len({r.plant_key for r in rows}) == len(rows)
        return {r.plant_key: r for r in rows}


def _task(plant: str, due: int, kind: ReminderType = WATERING, **fields: Any) -> Task:
    task = build_care_reminder_task(
        plant_key=plant, plant_label=plant.title(), tenant_key=TENANT, reminder_type=kind, due_date=_day(due)
    )
    return task.model_copy(update={"key": f"t-{plant}", **fields})


def _deferral(original: int) -> WateringDeferral:
    return WateringDeferral(original_due_date=_day(original), rain_mm=12.0, rain_day=TODAY)


class TestSelection:
    def test_an_entry_names_location_photo_and_open_task(self) -> None:
        entries = _World(_task("aloe", -1)).entries()

        aloe = entries["aloe"]
        assert (aloe.location_key, aloe.location_name, aloe.photo_ref) == ("greenhouse", "Greenhouse", "p2")
        assert (aloe.task_key, aloe.urgency) == ("t-aloe", "overdue")
        assert entries["basil"].photo_ref == "p3"  # no cover chosen: the first photo
        assert (entries["cress"].photo_ref, entries["cress"].task_key) == (None, None)

    def test_a_location_includes_what_lies_below_it(self) -> None:
        world = _World()

        assert set(world.entries(location_key="greenhouse")) == {"aloe", "basil"}
        assert set(world.entries(location_key="bed")) == {"basil"}

    @pytest.mark.parametrize("key", ["deleted", "foreign"])
    def test_a_location_the_tenant_does_not_have_is_not_found(self, key: str) -> None:
        """Never the unfiltered list: the widget would show another place's plants under this name."""
        with pytest.raises(NotFoundError):
            _World().entries(location_key=key)

    @pytest.mark.parametrize(
        ("range_days", "expected"),
        [(None, {"aloe", "basil"}), (0, {"aloe"}), (3, {"aloe", "basil"}), (7, {"aloe", "basil", "cress"})],
    )
    def test_the_range_decides_how_far_ahead_is_listed(self, range_days: int | None, expected: set[str]) -> None:
        world = _World()
        world.watered("aloe", 7)  # due today
        world.watered("basil", 5)  # in two days
        world.watered("cress", 1)  # in six days

        entries = world.entries(range_days=range_days)

        assert set(entries) == expected
        assert {e.urgency for key, e in entries.items() if key != "aloe"} <= {"upcoming"}

    def test_only_the_asked_care_types_are_listed(self) -> None:
        rows = _World().service.get_care_dashboard_for_tenant(tenant_key=TENANT, reminder_types=[WATERING])

        assert {r.reminder_type for r in rows} == {WATERING}

    def test_a_plant_the_plan_waters_is_not_listed(self) -> None:
        world = _World(_task("aloe", 0))
        world.watered_by_plan = {"aloe"}

        assert "aloe" not in world.entries(range_days=7)

    def test_the_date_of_an_open_task_counts(self) -> None:
        """The task list shows the task: the widget must not call due what stands on a later day there."""
        world = _World(_task("aloe", 5))

        assert "aloe" not in world.entries(range_days=3)
        assert world.entries(range_days=7)["aloe"].due_date == _day(5).date().isoformat()

    def test_a_rain_deferred_watering_is_marked_until_its_new_day(self) -> None:
        deferred = {"watering_deferral": _deferral(0)}
        world = _World(_task("aloe", 2, **deferred), _task("basil", 0, **deferred))

        entries = world.entries(range_days=7)

        assert (entries["aloe"].rain_deferred, entries["aloe"].urgency) == (True, "upcoming")
        assert (entries["basil"].rain_deferred, entries["basil"].urgency) == (False, "due_today")


Answer = Callable[[_World, str | None], CareConfirmation]


def _confirm(world: _World, occurrence: str | None) -> CareConfirmation:
    return world.service.confirm_reminder("aloe", WATERING, tenant_key=TENANT, user_key="u", occurrence=occurrence)


def _snooze(world: _World, occurrence: str | None) -> CareConfirmation:
    return world.service.snooze_reminder("aloe", WATERING, 1, tenant_key=TENANT, occurrence=occurrence)


class TestAnsweredOnce:
    @pytest.mark.parametrize("first", [_confirm, _snooze])
    @pytest.mark.parametrize("second", [_confirm, _snooze])
    @pytest.mark.parametrize("watered_before", [False, True])
    def test_the_second_answer_to_one_reminder_writes_nothing(
        self, first: Answer, second: Answer, watered_before: bool
    ) -> None:
        world = _World()
        if watered_before:
            world.watered("aloe", 8)
        seen = world.entries()["aloe"].occurrence
        first(world, seen)
        written, logs = len(world.confirmations), len(world.logs)

        with pytest.raises(CareReminderAnsweredError) as refused:
            second(world, seen)

        assert (refused.value.status_code, refused.value.error_code) == (409, "care_reminder.already_answered")
        assert (len(world.confirmations), len(world.logs)) == (written, logs)

    @pytest.mark.parametrize(
        ("lost", "refusal"), [("duplicate", CareReminderAnsweredError), ("write conflict", WriteConflictError)]
    )
    def test_the_loser_of_two_simultaneous_confirmations_leaves_no_watering_log(
        self, lost: str, refusal: type[Exception]
    ) -> None:
        """Both read the reminder as open; the unique index decides."""
        world = _World()
        seen = world.entries()["aloe"].occurrence
        _confirm(world, seen)
        world.care.get_last_confirmation.side_effect = lambda *_a: None
        world.care.last_confirmation_key.side_effect = lambda *_a: None
        if lost == "write conflict":
            world.care.create_confirmation_logged.side_effect = WriteConflictError("care_confirmations")

        with pytest.raises(refusal):
            _confirm(world, seen)

        assert len(world.logs) == 1

    def test_a_reminder_answered_outside_the_widget_is_refused_too(self) -> None:
        """The task list confirms without an occurrence, so no stored claim gives the earlier answer away."""
        world = _World()
        seen = world.entries()["aloe"].occurrence
        _confirm(world, None)

        with pytest.raises(CareReminderAnsweredError):
            _confirm(world, seen)

        assert len(world.logs) == 1

    def test_without_the_occurrence_a_second_watering_is_recorded_as_before(self) -> None:
        world = _World()
        _confirm(world, None)
        _confirm(world, None)

        assert len(world.logs) == 2

    def test_the_next_reminder_can_be_answered(self) -> None:
        world = _World()
        world.watered("aloe", 8)
        _snooze(world, world.entries()["aloe"].occurrence)

        _confirm(world, world.entries(range_days=7)["aloe"].occurrence)

        assert [c.action for c in world.confirmations] == ["confirmed", "snoozed", "confirmed"]


class TestSnoozeMovesTheOpenTask:
    def test_the_task_list_shows_the_new_day_too(self) -> None:
        world = _World(_task("aloe", -2))

        _snooze(world, None)

        assert world.tasks.store[0].due_date is not None
        assert world.tasks.store[0].due_date.date() == TODAY + timedelta(days=1)
        assert "aloe" not in world.entries(range_days=0)

    def test_the_notification_names_the_new_day_and_stays_as_read_as_it_was(self) -> None:
        world = _World(_task("aloe", -2))
        propagator = MagicMock()
        world.service._propagate = lambda act: act(propagator)  # type: ignore[method-assign]

        _snooze(world, None)

        sent = propagator.sync_care_notification.call_args.kwargs
        assert sent["due_date"].date() == TODAY + timedelta(days=1)
        assert (sent["task_key"], sent["reset_read"]) == (world.tasks.store[0].key, False)

    def test_it_never_moves_a_task_to_an_earlier_day(self) -> None:
        world = _World(_task("aloe", 5))

        _snooze(world, None)

        # One day after the day it was due (F-37, operator decision 2026-12-25).
        due = world.tasks.store[0].due_date
        assert due is not None and due.date() == TODAY + timedelta(days=6)

    def test_the_users_choice_replaces_a_rain_deferral(self) -> None:
        world = _World(_task("aloe", 0, watering_deferral=_deferral(-2)))

        _snooze(world, None)

        task = world.tasks.store[0]
        assert (task.watering_deferral, task.deferral_restored_on) == (None, TODAY)
        assert task.due_date is not None and task.due_date.date() == TODAY + timedelta(days=1)

    def test_a_closed_task_and_another_care_type_stay(self) -> None:
        world = _World(_task("aloe", -1, status=TaskStatus.COMPLETED), _task("aloe", -1, FERTILIZING, key="f"))

        _snooze(world, None)

        assert [t.due_date for t in world.tasks.store] == [_day(-1), _day(-1)]
