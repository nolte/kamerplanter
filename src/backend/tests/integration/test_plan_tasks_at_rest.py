"""#3450 — skipping and re-wording a run's open plan tasks at rest, against a real ArangoDB.

Both are conditional AQL updates, which no double can confirm: only a task that is still pending and the tenant's own
may change. The tasks are created, closed and reopened through the repository and the service the application uses.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from arango import ArangoClient

from app.common.enums import TaskCategory, TaskPriority, TaskStatus
from app.data_access.arango import collections as col
from app.data_access.arango.task_completion_repository import ArangoTaskCompletionRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.domain.engines.dependency_resolver import DependencyResolver
from app.domain.engines.hst_validator import HSTValidator
from app.domain.engines.watering_schedule_engine import RunRest
from app.domain.models.task import Task
from app.domain.services.plan_tasks_at_rest import adapt_open_plan_tasks
from app.domain.services.task_service import TaskService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("plan_tasks_at_rest")
A, B = "ten_a", "ten_b"
RUN = "run_1"
TEXT = "Scheduled watering for run Bed 1"
NAMED = f"{TEXT} [Do not water, at dry rest: Dahlia]"
ALL_DRY = RunRest({"p1": "Dahlia"}, stops_the_plan=True)
ONE_DRY = RunRest({"p1": "Dahlia"})


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    try:
        system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
        if system.has_database(TEST_DATABASE):
            system.delete_database(TEST_DATABASE)
        system.create_database(TEST_DATABASE)
        db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
        col.ensure_collections(db)  # a completion declares every collection its transaction may write
        yield db
        system.delete_database(TEST_DATABASE)
    finally:
        client.close()


@pytest.fixture
def repo(database) -> ArangoTaskRepository:
    database.collection(col.TASKS).truncate()
    return ArangoTaskRepository(database)


@pytest.fixture
def service(repo: ArangoTaskRepository) -> TaskService:
    return TaskService(repo, HSTValidator(), DependencyResolver(), completion=ArangoTaskCompletionRepository(repo._db))


def _plan_task(repo: ArangoTaskRepository, days_ago: int, tenant: str = A) -> str:
    """A task as ``generate_watering_tasks`` stores it."""
    due = datetime.now(UTC).replace(hour=8, minute=0, second=0, microsecond=0) - timedelta(days=days_ago)
    created = repo.create_plan_task(
        Task(
            name=f"watering:{RUN}:{due.date().isoformat()}",
            instruction=TEXT,
            category=TaskCategory.FEEDING,
            planting_run_key=RUN,
            tenant_key=tenant,
            due_date=due,
            status=TaskStatus.PENDING,
            priority=TaskPriority.MEDIUM,
        )
    )
    assert created is not None and created.key
    return created.key


@pytest.fixture
def keys(repo: ArangoTaskRepository, service: TaskService) -> dict[str, str]:
    """One plan task of the run per state; the foreign one has the name of the pending one."""
    tasks = {state: _plan_task(repo, day) for day, state in enumerate(("pending", "completed", "skipped", "reopened"))}
    tasks["foreign"] = _plan_task(repo, 0, tenant=B)
    service.complete_task(tasks["completed"], tenant_key=A)
    service.skip_task(tasks["skipped"], tenant_key=A)
    service.skip_task(tasks["reopened"], tenant_key=A)
    service.reopen_task(tasks["reopened"], tenant_key=A)
    return tasks


def _stored(repo: ArangoTaskRepository, keys: dict[str, str]) -> dict[str, dict[str, Any]]:
    return {state: repo.get_task_or_raise(key).model_dump() for state, key in keys.items()}


def test_the_dry_rest_skips_only_the_pending_task_of_the_tenant(
    repo: ArangoTaskRepository, keys: dict[str, str]
) -> None:
    before = _stored(repo, keys)

    skipped = adapt_open_plan_tasks(repo, RUN, ALL_DRY, tenant_key=A, feeds=lambda _channel: False)

    after = _stored(repo, keys)
    assert [task.key for task in skipped] == [keys["pending"]]
    assert after["pending"]["status"] == TaskStatus.SKIPPED
    assert after["pending"]["completed_at"] is not None
    assert after["pending"]["instruction"] == TEXT
    assert {state for state in keys if after[state] != before[state]} == {"pending"}


def test_a_mixed_run_names_its_dry_plants_only_in_open_tasks_of_the_tenant(
    repo: ArangoTaskRepository, keys: dict[str, str]
) -> None:
    """A reopened task is open again: it is never skipped here, but it names the plants to leave out as well."""
    before = _stored(repo, keys)

    assert adapt_open_plan_tasks(repo, RUN, ONE_DRY, tenant_key=A, feeds=lambda _channel: False) == []

    after = _stored(repo, keys)
    assert {state for state in keys if after[state] != before[state]} == {"pending", "reopened"}
    for state in ("pending", "reopened"):
        written = {"instruction": NAMED, "updated_at": after[state]["updated_at"]}
        assert after[state] == before[state] | written


@pytest.mark.parametrize("write", ["skip", "instruction"])
def test_a_task_that_was_closed_since_it_was_read_is_not_written(
    repo: ArangoTaskRepository, service: TaskService, write: str
) -> None:
    """The condition stands in the statement itself: the copies handed in still say pending."""

    def attempt(task: Task, tenant: str) -> Task | None:
        if write == "skip":
            return repo.skip_pending_task(task, tenant_key=tenant)
        return repo.write_pending_instruction(task, tenant_key=tenant, instruction=NAMED)

    keys = {"completed": _plan_task(repo, 1), "skipped": _plan_task(repo, 2), "foreign": _plan_task(repo, 0, tenant=B)}
    read = {state: repo.get_task_or_raise(key) for state, key in keys.items()}
    service.complete_task(keys["completed"], tenant_key=A)
    service.skip_task(keys["skipped"], tenant_key=A)
    before = _stored(repo, keys)

    assert [attempt(task, A) for task in read.values()] == [None, None, None]
    assert _stored(repo, keys) == before
    # Positive control: the same statement does write the pending task under its own tenant.
    assert attempt(read["foreign"], B) is not None
