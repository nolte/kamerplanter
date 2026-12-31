"""What happens between two announcements of a due task (#3473): no duplicate, no missed one, the right people."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.common.enums import TenantRole
from app.common.exceptions import WriteConflictError
from app.domain.models.notification import Notification
from app.domain.models.task import Task
from tests.support.due_notice_world import TENANT, World, noon


@pytest.fixture
def world() -> World:
    return World()


def _it_is(day: date, monkeypatch: pytest.MonkeyPatch) -> None:
    for module in ("notification_propagation_service", "task_service"):
        monkeypatch.setattr(f"app.domain.services.{module}.today_utc", lambda: day)


def _old_row(world: World, task: Task, user: str, **fields: object) -> Notification:
    """An entry the previous version wrote when the task was created: a key of the database, one recipient."""
    assert task.due_date is not None
    return world.inbox.create(
        Notification(
            tenant_key=TENANT,
            user_key=user,
            notification_type="task.due",
            title=task.name,
            body="Task due",
            data={"task_key": task.key, "due_date": task.due_date.isoformat()},
            group_key=f"task.due:{task.key}",
            **fields,
        )
    )


class TestWorker:
    def test_a_morning_that_was_missed_is_made_up_for(self, world: World) -> None:
        world.task(due_date=noon(-3), acting_user_key="lead")
        world.morning()
        assert world.told("a") == ["lead"]

    def test_a_task_overdue_for_longer_than_the_catch_up_is_left_alone(self, world: World) -> None:
        world.task(due_date=noon(-30), acting_user_key="lead")
        assert world.morning() == 0
        assert world.due_rows() == []

    def test_two_workers_that_both_saw_no_entry_write_one(self, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
        world.task(acting_user_key="lead")
        world.morning()
        monkeypatch.setattr(world.inbox, "list_by_group_key", lambda *_a, **_k: [])  # read before the other wrote
        world.morning()
        assert world.told("a") == ["lead"]

    def test_a_write_conflict_for_one_member_does_not_cost_the_other_theirs(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The server may answer the same race with a conflict (1200) instead of a duplicate (1210), #1458."""
        world.task()
        create, refused = world.inbox.create, []

        def conflict_once(row: Notification) -> Notification:
            if not refused:
                refused.append(row.user_key)
                raise WriteConflictError("notifications")
            return create(row)

        monkeypatch.setattr(world.inbox, "create", conflict_once)
        world.morning()
        assert len(world.told("a")) == 1
        world.morning()
        assert world.told("a") == ["grower", "lead"]

    def test_one_failing_task_does_not_cost_the_others_theirs(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        world.task("a", acting_user_key="lead")
        world.task("b", acting_user_key="lead")
        real = world.inbox.list_by_group_key

        def broken(group_key: str, *, tenant_key: str) -> list[Notification]:
            if group_key.endswith(":a"):
                raise RuntimeError("db")
            return real(group_key, tenant_key=tenant_key)

        monkeypatch.setattr(world.inbox, "list_by_group_key", broken)
        world.morning()
        assert (world.told("a"), world.told("b")) == ([], ["lead"])

    @pytest.mark.parametrize("change", ["completed", "deleted", "moved", "reassigned"])
    def test_a_change_during_the_announcement_wins(
        self, world: World, monkeypatch: pytest.MonkeyPatch, change: str
    ) -> None:
        world.task(assigned_to_user_key="lead")
        create = world.inbox.create
        changes = {
            "completed": {"status": "completed"},
            "moved": {"due_date": noon(4)},
            "reassigned": {"assigned_to_user_key": "grower"},
        }

        def change_then_create(row: Notification) -> Notification:
            monkeypatch.setattr(world.inbox, "create", create)
            stored = world.tasks.rows.pop("a")
            if change in changes:
                world.tasks.rows["a"] = stored.model_copy(update=changes[change])
            return create(row)

        monkeypatch.setattr(world.inbox, "create", change_then_create)
        world.morning()
        assert world.told("a") == (["grower"] if change == "reassigned" else [])


class TestMovedDate:
    def _move(self, world: World, days: int | None) -> None:
        previous = world.tasks.get_task_or_raise("a")
        task = previous.model_copy(update={"due_date": None if days is None else noon(days)}, deep=True)
        world.service.update_task("a", task, previous=previous)

    def test_postponed_it_disappears_and_comes_back_when_moved_to_today_again(self, world: World) -> None:
        world.notices.sync_task_due_notification(world.task(acting_user_key="lead"))
        self._move(world, 4)
        assert world.told("a") == []
        self._move(world, 0)
        assert world.told("a") == ["lead"]

    def test_without_a_date_it_disappears(self, world: World) -> None:
        world.notices.sync_task_due_notification(world.task(acting_user_key="lead"))
        self._move(world, None)
        assert world.told("a") == []

    def test_an_edit_does_not_take_the_reminder_away_from_the_others(self, world: World) -> None:
        world.notices.sync_task_due_notification(world.task())
        self._move(world, -1)
        assert world.told("a") == ["grower", "lead"]


class TestReadState:
    def test_what_was_read_on_the_due_day_stays_read(self, world: World) -> None:
        world.task(acting_user_key="lead")
        world.morning()
        world.inbox.mark_read(world.due_rows()[0].key or "", noon())
        world.morning()
        assert world.told("a") == []

    def test_reopened_it_is_announced_again(self, world: World) -> None:
        world.task(acting_user_key="lead")
        world.morning()
        world.service.complete_task("a", tenant_key=TENANT)
        assert world.told("a") == []
        world.service.reopen_task("a", tenant_key=TENANT)
        assert world.told("a") == ["lead"]
        assert len(world.due_rows("a")) == 1


class TestEntriesOfThePreviousVersion:
    def test_an_unread_one_ahead_of_its_day_stays_and_is_not_doubled(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _old_row(world, world.task(due_date=noon(5)), "grower")
        world.morning()
        assert world.told("a") == ["grower"]
        _it_is(noon(5).date(), monkeypatch)
        world.morning()
        assert world.told("a") == ["grower"]
        assert len(world.due_rows("a")) == 1

    def test_one_read_ahead_of_the_day_becomes_unread_on_it(self, world: World) -> None:
        _old_row(world, world.task(), "grower", read_at=noon(-2))
        world.morning()
        assert world.told("a") == ["grower"]

    def test_a_new_title_reaches_it(self, world: World) -> None:
        task = world.task(due_date=noon(5))
        _old_row(world, task, "grower")
        renamed = task.model_copy(update={"name": "New"})
        world.service.update_task("a", renamed, previous=task)
        assert [(row.user_key, row.title) for row in world.due_rows("a")] == [("grower", "New")]

    def test_moving_the_date_closes_it_until_the_new_day_and_keeps_its_owner(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        task = world.task(due_date=noon(5))
        _old_row(world, task, "grower")
        moved = task.model_copy(update={"due_date": noon(6)})
        world.service.update_task("a", moved, previous=task)
        assert world.told("a") == []
        _it_is(noon(6).date(), monkeypatch)
        world.morning()
        assert world.told("a") == ["grower"]


class TestRecipients:
    def test_completing_closes_it_for_everybody(self, world: World) -> None:
        world.task()
        world.morning()
        assert world.told("a") == ["grower", "lead"]
        world.service.complete_task("a", tenant_key=TENANT)
        assert world.told("a") == []
        assert [bool(row.acted_at) for row in world.due_rows("a")] == [True, True]

    @pytest.mark.parametrize("gone", ["left", "viewer"])
    @pytest.mark.parametrize("field", ["acting_user_key", "assigned_to_user_key"])
    def test_who_left_or_lost_the_role_is_not_told(self, world: World, gone: str, field: str) -> None:
        if gone == "viewer":
            world.members.roles["extra"] = TenantRole.VIEWER
        world.task(**{field: "extra"})
        world.morning()
        assert world.told("a") == ["grower", "lead"]

    @pytest.mark.parametrize("field", ["acting_user_key", "assigned_to_user_key"])
    def test_a_deactivated_account_does_not_stand_in_for_the_others(self, world: World, field: str) -> None:
        world.members.roles["extra"] = TenantRole.GROWER
        world.members.deactivated.add("extra")
        world.task(**{field: "extra"})
        world.morning()
        assert world.told("a") == ["grower", "lead"]

    def test_the_morning_run_reads_the_members_once(self, world: World) -> None:
        for number in range(5):
            world.task(f"t{number}")
        world.members.reads = 0
        world.morning()
        assert len(world.told()) == 10
        assert world.members.reads == 1

    def test_a_service_account_does_not_stand_in_for_a_person(self, world: World) -> None:
        world.members.roles["robot"] = TenantRole.GROWER
        world.task(acting_user_key="robot", assigned_to_user_key="grower")
        world.morning()
        assert world.told("a") == ["grower"]

    def test_assigned_after_everybody_was_told_only_the_assignee_keeps_it(self, world: World) -> None:
        world.task()
        world.morning()
        for assignee in ("grower", "lead", "grower"):
            world.service.batch_assign(["a"], assignee, tenant_key=TENANT)
            assert world.told("a") == [assignee]

    def test_another_tenants_rows_are_not_touched(self, world: World) -> None:
        row = _old_row(world, world.task(), "lead")
        row.tenant_key = "t2"
        world.morning()
        world.service.complete_task("a", tenant_key=TENANT)
        assert row.read_at is None

    def test_the_due_day_is_the_utc_day(self, world: World) -> None:
        last_moment = noon().replace(hour=23, minute=59, second=59, microsecond=999_999)
        world.task("a", due_date=last_moment, acting_user_key="lead")
        world.task("b", due_date=last_moment + timedelta(microseconds=1), acting_user_key="lead")
        world.morning()
        assert (world.told("a"), world.told("b")) == (["lead"], [])
