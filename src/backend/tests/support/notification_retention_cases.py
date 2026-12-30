"""One case table for the deletion of old notifications, run against ArangoDB AND the unit fake (#3426).

``ArangoNotificationRepository.purge_expired`` decides in AQL what NFR-011 R-48 deletes; the unit tests of the interplay
with the reminders run over ``FakeNotificationRepo``. Both answer this table, as for the overdue selection
(``tests/support/overdue_watering_cases.py``, where the reason is written down):

* ``tests/integration/test_notification_retention.py`` seeds the documents and runs the real statement;
* ``tests/unit/domain/services/test_notification_retention.py`` asks the fake.

No personal data: every value is synthetic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

TENANT = "tenant-retention"
USER = "user-retention"
NOW = datetime.fromisoformat("2026-12-30T05:35:00+00:00")
READ_BEFORE = NOW - timedelta(days=90)
UNREAD_BEFORE = NOW - timedelta(days=180)


def days_ago(days: float) -> str:
    return (NOW - timedelta(days=days)).isoformat()


#: ``status`` by task key and ``removed_on`` by plant key, as stored beside the notifications.
TASKS: dict[str, str] = {
    "t-pending": "pending",
    "t-progress": "in_progress",
    "t-dormant": "dormant",
    "t-completed": "completed",
    "t-skipped": "skipped",
    "t-failed": "failed",
}
PLANTS: dict[str, str | None] = {"p-living": None, "p-removed": "2026-06-01"}


@dataclass(frozen=True)
class Case:
    """One stored notification and whether R-48 deletes it at :data:`NOW`."""

    name: str
    deleted: bool
    doc: dict = field(default_factory=dict)
    why: str = ""
    #: The stamp that decides is missing or unreadable: kept, and counted.
    undated: bool = False
    #: A document the model refuses to load; only the statement can be asked.
    loadable: bool = True


def _follows(kind: str, source: str, **doc: object) -> dict:
    return {"notification_type": kind, "group_key": f"{kind}:{source}", **doc}


READ_OLD = {"created_at": days_ago(400), "read_at": days_ago(91)}
UNREAD_OLD = {"created_at": days_ago(181)}

CASES: tuple[Case, ...] = (
    # ── the two periods ──
    Case("read_91_days_ago", True, READ_OLD),
    Case("read_89_days_ago", False, {"created_at": days_ago(400), "read_at": days_ago(89)}, "counts from read_at"),
    Case("unread_181_days", True, UNREAD_OLD),
    Case("unread_179_days", False, {"created_at": days_ago(179)}, "nobody read it: 180 days, not 90"),
    Case("read_late", False, {"created_at": days_ago(200), "read_at": days_ago(20)}, "read after 180 days"),
    Case(
        "read_half_a_second_after_the_cutoff",
        False,
        {"read_at": "2026-10-01T05:35:00.500000Z"},
        "instants, not string order ('.' sorts before '+')",
    ),
    Case("read_before_in_another_offset", True, {"read_at": "2026-10-01T07:34:59+02:00"}),
    Case("acted_on_but_never_read", True, {**UNREAD_OLD, "acted_at": days_ago(170)}, "read_at decides, not acted_at"),
    # ── time stamps that prove no age ──
    Case("no_time_stamps", False, {"created_at": "__absent__"}, undated=True),
    Case("null_created_at", False, {"created_at": None}, undated=True),
    Case("garbage_created_at", False, {"created_at": "long ago"}, undated=True, loadable=False),
    Case("number_created_at", False, {"created_at": 1700000000}, "seconds read as milliseconds: 1970", True, False),
    Case("empty_read_at", False, {"read_at": ""}, "not null, so not unread either", True, False),
    Case("garbage_read_at", False, {"created_at": days_ago(400), "read_at": "yes"}, undated=True, loadable=False),
    Case("read_without_created_at", True, {"created_at": "__absent__", "read_at": days_ago(91)}, "read_at decides"),
    # ── the row of a task ──
    Case("read_row_of_an_open_task", False, _follows("task.due", "t-pending", **READ_OLD), "an edit would recreate it"),
    Case("unread_row_of_an_open_task", False, _follows("task.due", "t-pending", **UNREAD_OLD)),
    Case("row_of_a_started_task", False, _follows("task.due", "t-progress", **READ_OLD)),
    Case("row_of_a_dormant_task", False, _follows("task.due", "t-dormant", **READ_OLD), "it wakes up again"),
    Case("assignment_of_an_open_task", False, _follows("task.assigned", "t-pending", **UNREAD_OLD)),
    Case("row_of_a_completed_task", True, _follows("task.due", "t-completed", **READ_OLD)),
    Case("row_of_a_skipped_task", True, _follows("task.due", "t-skipped", **UNREAD_OLD)),
    Case("row_of_a_failed_task", True, _follows("task.assigned", "t-failed", **READ_OLD)),
    Case("row_of_a_deleted_task", True, _follows("task.due", "t-gone", **READ_OLD)),
    Case("young_row_of_a_completed_task", False, _follows("task.due", "t-completed", read_at=days_ago(1))),
    # ── the reminder row of a plant ──
    Case(
        "confirmed_reminder_of_a_living_plant", False, _follows("care.watering", "p-living", **READ_OLD), "long pause"
    ),
    Case(
        "reopened_reminder_with_its_first_created_at",
        False,
        _follows("care.watering", "p-living", created_at=days_ago(400)),
        "the row is reused: created_at is that of the first occurrence",
    ),
    Case("reminder_of_a_removed_plant", True, _follows("care.watering", "p-removed", **READ_OLD)),
    Case("reminder_of_a_deleted_plant", True, _follows("care.watering", "p-gone", **UNREAD_OLD)),
    # ── rows that are delivery or an event, never a reminder that is still followed ──
    Case(
        "daily_batch_row_of_an_open_task",
        True,
        {
            "notification_type": "care.watering",
            "group_key": f"care:{USER}:watering",
            "data": {"plant_key": "p-living", "task_key": "t-pending"},
            **READ_OLD,
        },
    ),
    Case(
        "overdue_row_of_a_living_plant",
        True,
        {
            "notification_type": "care.watering.escalation",
            "group_key": "care.watering:p-living",
            "parent_notification_key": "n-parent",
            **READ_OLD,
        },
    ),
    Case(
        "old_overdue_row_typed_like_its_reminder",
        True,
        _follows("care.watering", "p-living", parent_notification_key="n-parent", **READ_OLD),
        "it names the row it was sent for",
    ),
    Case(
        "frost_warning",
        True,
        {"notification_type": "frost_forecast_warning", "group_key": "frost-forecast:s1:2026-04-02", **READ_OLD},
    ),
    Case("row_without_a_group", True, {"group_key": None, **READ_OLD}),
    Case("task_key_under_another_type", True, {**READ_OLD, "group_key": "task.due:t-pending"}, "system.test row"),
)


def document(case: Case) -> dict:
    """The stored document of *case*: unread and one day old unless the case says otherwise."""
    doc = {
        "_key": case.name,
        "tenant_key": TENANT,
        "user_key": USER,
        "notification_type": "system.test",
        "title": "t",
        "body": "b",
        "group_key": f"test:{USER}:pwa",
        "data": {},
        "read_at": None,
        "created_at": days_ago(1),
        **case.doc,
    }
    return {name: value for name, value in doc.items() if value != "__absent__"}
