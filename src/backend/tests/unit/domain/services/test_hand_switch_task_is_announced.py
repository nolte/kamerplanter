"""Switching a device by hand is due at once: one open task and one reminder per recipient (#3473, REQ-018 §4)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.common.enums import TenantRole
from app.domain.services.notification_propagation_service import NotificationPropagationService
from app.domain.services.task_service import TaskService
from tests.support.due_notice_world import Members
from tests.unit.domain.services.notification_fakes import FakeNotificationRepo
from tests.unit.domain.services.test_actuator_commands_tell_the_truth import Loop, _add, _device, _windows
from tests.unit.domain.services.test_actuator_service import FakeActuatorRepo, FakeHaClient, FakeTaskRepo

EDITORS = ["grower", "lead"]


class _Loop(Loop):
    """The control loop over a device nothing reaches, with the inbox of a garden of three."""

    def __init__(self, repo: FakeActuatorRepo, monkeypatch: pytest.MonkeyPatch) -> None:
        super().__init__(repo, monkeypatch, ha=FakeHaClient(fail=True), tasks=FakeTaskRepo())
        self.inbox = FakeNotificationRepo()
        members = Members({"lead": TenantRole.LEAD, "grower": TenantRole.GROWER, "viewer": TenantRole.VIEWER})
        notices = NotificationPropagationService(self.inbox, membership_repo=members)  # type: ignore[arg-type]
        tasks = TaskService(self.tasks, MagicMock(), MagicMock(), notification_propagation=notices)  # type: ignore[arg-type]
        self.service._task_service = lambda: tasks

    def told(self) -> list[tuple[str, str]]:
        rows = [row for row in self.inbox.all_rows() if row.read_at is None]
        assert {row.notification_type for row in rows} <= {"task.due"}
        return sorted((row.title, row.user_key) for row in rows)


@pytest.fixture
def loop(monkeypatch: pytest.MonkeyPatch) -> _Loop:
    repo = FakeActuatorRepo()
    _add(repo, _device("mq", "home_assistant", state="off"))
    repo.active_schedules = [_windows(("06:00", "08:00"))]
    return _Loop(repo, monkeypatch)


def test_repeated_runs_leave_one_open_task_and_one_reminder_per_editor(loop: _Loop) -> None:
    loop.at("06:00", ticks=10)

    assert len(loop.open_tasks()) == 1
    assert loop.told() == [("Manuell: Device mq einschalten", user) for user in EDITORS]


def test_the_opposite_command_replaces_task_and_reminder(loop: _Loop) -> None:
    loop.at("06:00")
    loop.at("08:00")

    assert loop.open_tasks() == ["Manual: turn off Device mq"]
    assert loop.told() == [("Manuell: Device mq ausschalten", user) for user in EDITORS]


def test_the_emergency_stop_leaves_one_task_and_its_reminder(loop: _Loop) -> None:
    loop.at("06:00")
    loop.stop()
    loop.at("07:00")

    assert loop.open_tasks() == ["Manual: turn off Device mq"]
    assert loop.told() == [("Manuell: Device mq ausschalten", user) for user in EDITORS]


def test_a_failing_reminder_does_not_break_the_command(loop: _Loop) -> None:
    loop.service._task_service = MagicMock(side_effect=ConnectionError("db"))
    loop.at("06:00", ticks=1)

    assert loop.open_tasks() == ["Manual: turn on Device mq"]
