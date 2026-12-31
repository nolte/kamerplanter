"""Every path that creates or activates a task announces it on its due day, to the decided recipient (#3473).

The table drives each path once per due date: due today is announced at once, due later only by the morning run of the
due day, without a due date never.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from uuid import uuid4

import pytest
from freezegun import freeze_time

from app.common.exceptions import NotFoundError
from app.domain.models.task import Task, TaskTemplate
from tests.support.due_notice_world import TENANT, World, noon

EDITORS = ["grower", "lead"]
LATER = 3

Drive = Callable[[World, datetime | None, str | None], None]


def _days(due: datetime | None) -> int | None:
    return None if due is None else (due.date() - noon().date()).days


def _template(due: datetime | None, **fields: object) -> TaskTemplate:
    return TaskTemplate(key="tt", tenant_key=TENANT, name="Prune", days_offset=_days(due) or 0, **fields)


def _new(due: datetime | None, assignee: str | None, **fields: object) -> Task:
    return Task(tenant_key=TENANT, name="Prune", due_date=due, assigned_to_user_key=assignee, **fields)


def _create(world: World, due: datetime | None, assignee: str | None) -> None:
    world.service.create_task(_new(due, assignee), actor_user_key="lead")


def _workflow(world: World, due: datetime | None, _assignee: str | None) -> None:
    world.tasks.templates = [_template(due)]
    world.service.instantiate_workflow("wf", "p1", "plant_instance", tenant_key=TENANT, actor_user_key="lead")


def _add_to_workflow(world: World, due: datetime | None, assignee: str | None) -> None:
    task = _new(due, assignee)
    world.service.add_task_to_workflow_execution("wfe1", task, tenant_key=TENANT, actor_user_key="lead")


def _clone(world: World, due: datetime | None, _assignee: str | None) -> None:
    world.task("source", due_date=None)
    world.service.clone_task("source", due_date_offset_days=_days(due), tenant_key=TENANT, actor_user_key="lead")


def _for_each_plant(world: World, due: datetime | None, assignee: str | None) -> None:
    world.completion.plants_in_locations.return_value = ["p1"]
    template = _new(due, assignee, entity_type="location", entity_key="bed")
    world.service.create_tasks_for_each_plant(template, tenant_key=TENANT, actor_user_key="lead")


def _fan_out(world: World, due: datetime | None, _assignee: str | None) -> None:
    world.completion.plants_in_locations.return_value = ["p1"]
    world.task("bed", due_date=due, entity_type="location", entity_key="bed")
    world.service.fan_out_to_plants("bed", tenant_key=TENANT, actor_user_key="lead")


def _activation(actor: str) -> Drive:
    def drive(world: World, due: datetime | None, assignee: str | None) -> None:
        world.tasks.templates = [_template(due, trigger_type="days_after_phase", trigger_phase="flowering")]
        world.task(
            "dormant",
            due_date=None,
            status="dormant",
            entity_type="plant_instance",
            entity_key="p1",
            trigger_phase="flowering",
            template_key="tt",
            assigned_to_user_key=assignee,
        )
        assert world.morning() == 0  # a dormant task is announced when it is activated, not before
        world.service.activate_dormant_tasks_for_phase("p1", "flowering", actor_user_key=actor)

    return drive


def _accept(world: World, due: datetime | None, assignee: str | None) -> None:
    world.task("hint", due_date=due, suggested=True, assigned_to_user_key=assignee)
    assert world.morning() == 0  # nobody accepted it yet
    world.service.accept_suggestion("hint", tenant_key=TENANT, actor_user_key="lead")


def _reopen(world: World, due: datetime | None, assignee: str | None) -> None:
    world.task("done", due_date=due, status="skipped", acting_user_key="lead", assigned_to_user_key=assignee)
    world.service.reopen_task("done", tenant_key=TENANT)


def _untyped_care(world: World, due: datetime | None, assignee: str | None) -> None:
    """A care task whose free name spells no reminder type: the care path has no row for it."""
    task = _new(due, assignee, category="care_reminder", entity_type="plant_instance", entity_key="p1")
    world.service.create_task(task, actor_user_key="lead")


def _bed_care(world: World, due: datetime | None, assignee: str | None) -> None:
    """A care task on a bed: the care path tells about plants only."""
    fields = {"category": "care_reminder", "reminder_type": "watering"}
    world.service.create_task(
        _new(due, assignee, entity_type="location", entity_key="b1", **fields), actor_user_key="lead"
    )


def _system(world: World, due: datetime | None, assignee: str | None) -> None:
    """The instance's own tasks: tank care, substrate flush, plan watering, hand switching."""
    world.notices.sync_task_due_notification(world.task("system", due_date=due, assigned_to_user_key=assignee))


#: path; who is told when it has no assignee; who when it is assigned to ``grower`` (``None``: it writes no assignee).
PATHS: dict[str, tuple[Drive, list[str], list[str] | None]] = {
    "create_task": (_create, ["lead"], ["lead"]),
    "instantiate_workflow": (_workflow, ["lead"], None),
    "add_task_to_workflow_execution": (_add_to_workflow, ["lead"], ["lead"]),
    "clone_task": (_clone, ["lead"], None),
    "create_tasks_for_each_plant": (_for_each_plant, ["lead"], ["lead"]),
    "fan_out_to_plants": (_fan_out, ["lead"], None),
    "dormant, phase changed by a member": (_activation("lead"), ["lead"], ["grower"]),
    "dormant, phase changed by the instance": (_activation(""), EDITORS, ["grower"]),
    "accept_suggestion": (_accept, ["lead"], ["lead"]),
    "reopen_task": (_reopen, ["lead"], ["lead"]),
    "plant care of no known type": (_untyped_care, ["lead"], ["lead"]),
    "care of a bed": (_bed_care, ["lead"], ["lead"]),
    "task of the instance": (_system, EDITORS, ["grower"]),
}

CASES = [
    pytest.param(drive, assignee, expected, id=f"{path}-{'assigned' if assignee else 'unassigned'}")
    for path, (drive, unassigned, assigned) in PATHS.items()
    for assignee, expected in ((None, unassigned), ("grower", assigned))
    if expected is not None
]

#: A workflow step without an offset has no due date, so a workflow run cannot create a task that is due today.
CASES_DUE_TODAY = [case for case in CASES if "instantiate_workflow" not in str(case.id)]

#: An activation always sets a due date.
CASES_WITHOUT_A_DATE = [case for case in CASES if "dormant" not in str(case.id)]


def _it_is(day: date, monkeypatch: pytest.MonkeyPatch) -> None:
    for module in ("notification_propagation_service", "task_service"):
        monkeypatch.setattr(f"app.domain.services.{module}.today_utc", lambda: day)


@pytest.mark.parametrize(("drive", "assignee", "expected"), CASES_DUE_TODAY)
def test_due_today_is_announced_at_once_and_only_once(drive: Drive, assignee: str | None, expected: list[str]) -> None:
    world = World()
    drive(world, noon(), assignee)
    assert world.told() == expected
    world.morning()
    assert world.told() == expected


@pytest.mark.parametrize(("drive", "assignee", "expected"), CASES)
def test_due_later_waits_for_its_day(
    drive: Drive, assignee: str | None, expected: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    world = World()
    drive(world, noon(LATER), assignee)
    world.morning()
    assert world.due_rows() == []

    _it_is(noon(LATER).date(), monkeypatch)
    world.morning()
    world.morning()
    assert world.told() == expected


@pytest.mark.parametrize(("drive", "assignee", "expected"), CASES_WITHOUT_A_DATE)
def test_without_a_due_date_nobody_is_told(drive: Drive, assignee: str | None, expected: list[str]) -> None:
    world = World()
    drive(world, None, assignee)
    world.morning()
    assert world.due_rows() == []


def test_the_bed_template_tasks_wait_for_their_day_too() -> None:
    world = World()
    later = TaskTemplate(key="t2", tenant_key=TENANT, name="Refill", days_offset=9)
    world.tasks.templates = [_template(noon()), later]
    world.service.create_recurring_tasks_for_bed(["tt", "t2"], bed_key="b", tenant_key=TENANT, actor_user_key="grower")
    assert [(row.title, row.user_key) for row in world.due_rows()] == [("Prune", "grower")]


def test_the_next_occurrence_keeps_the_owner_of_the_series() -> None:
    world = World()
    world.task("series", recurrence_rule="FREQ=DAILY;INTERVAL=2", acting_user_key="grower")
    world.service.complete_task("series", tenant_key=TENANT)
    follow_up = next(row for row in world.tasks.rows.values() if row.parent_recurring_task_key == "series")
    assert follow_up.acting_user_key == "grower"
    assert world.due_rows(follow_up.key) == []


@pytest.mark.parametrize(
    ("acting", "assignee", "told"),
    [("grower", "lead", ["grower"]), (None, "lead", ["lead"]), (None, None, EDITORS)],
)
def test_the_next_occurrence_is_told_on_its_day_to_the_decided_recipient(
    acting: str | None, assignee: str | None, told: list[str]
) -> None:
    """F-37 acceptance-2 in the wording of the operator decision of 2026-12-31 (#3473)."""
    world = World()
    world.task("series", recurrence_rule="FREQ=DAILY", acting_user_key=acting, assigned_to_user_key=assignee)
    world.service.complete_task("series", tenant_key=TENANT)
    (follow_up,) = [row for row in world.tasks.rows.values() if row.parent_recurring_task_key == "series"]
    world.morning()
    assert world.due_rows(follow_up.key) == []

    with freeze_time(noon(1)):
        world.morning()
        world.morning()

    assert world.told(follow_up.key) == told
    assert {row.data["due_date"][:10] for row in world.due_rows(follow_up.key)} == {str(noon(1).date())}


def test_a_replayed_completion_leaves_one_follow_up_and_one_notice() -> None:
    """F-37 acceptance-4: the client sends the completion again with the same id."""
    world = World()
    world.task("series", recurrence_rule="FREQ=DAILY", acting_user_key="grower")
    event = uuid4()
    first = world.service.complete_task_once("series", tenant_key=TENANT, client_event_id=event)
    again = world.service.complete_task_once("series", tenant_key=TENANT, client_event_id=event)
    assert (first.replayed, again.replayed) == (False, True)
    (follow_up,) = [row for row in world.tasks.rows.values() if row.parent_recurring_task_key == "series"]

    with freeze_time(noon(1)):
        world.morning()

    assert [row.group_key for row in world.due_rows()] == [f"task.due:{follow_up.key}"]


def test_a_plant_care_reminder_gets_no_task_due() -> None:
    world = World()
    fields = {"category": "care_reminder", "reminder_type": "watering"}
    world.task("care", entity_type="plant_instance", entity_key="p1", **fields)
    world.morning()
    assert world.due_rows() == []


def test_a_fan_out_hands_the_reminder_from_the_bed_to_the_plants() -> None:
    world = World()
    bed = world.task("bed", entity_type="location", entity_key="bed", acting_user_key="grower")
    world.notices.sync_task_due_notification(bed)
    clones = world.service.fan_out_to_plants("bed", tenant_key=TENANT, actor_user_key="grower")
    assert [world.told(clone.key) for clone in clones] == [["grower"], ["grower"]]
    assert world.told("bed") == []


def test_an_outsider_is_not_assigned_through_a_workflow() -> None:
    """The path notifies the assignee now, so it asks who that is, like ``create_task`` (#1871 B9)."""
    world = World()
    with pytest.raises(NotFoundError):
        world.service.add_task_to_workflow_execution(
            "wfe1", _new(noon(), "stranger"), tenant_key=TENANT, actor_user_key="lead"
        )
    assert world.inbox.all_rows() == []
