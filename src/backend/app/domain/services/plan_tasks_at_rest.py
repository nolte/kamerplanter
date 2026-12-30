"""What the plants at rest change about the open and new tasks of a run's watering plan (REQ-004 §4.7, #3450).

A task from before the rest asks for a watering nobody may give any more: it is skipped, as a phase that silences a
reminder closes the care task (#3446). A task that still serves other plants names those it leaves out.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection
from typing import TYPE_CHECKING

from app.common.enums import TaskStatus
from app.domain.engines.watering_schedule_engine import RunRest
from app.domain.engines.watering_task_purity import plan_task_channel

if TYPE_CHECKING:
    from app.domain.interfaces.task_repository import ITaskRepository
    from app.domain.models.task import Task

#: A run can hold hundreds of plants; the instruction names this many of a kind.
_NAMED_PLANTS = 10
_NO_WATER = "Do not water, at dry rest"
_NO_FERTILIZER = "Plain water only, no fertilizer"
#: The brackets mark where a note ends: the user may have written before and after it.
_NOTE = re.compile(rf" \[(?:{_NO_WATER}|{_NO_FERTILIZER}): [^\[\]]*\]")
_NO_BRACKETS = str.maketrans("[]", "()")


def with_rest_note(instruction: str, rest: RunRest, *, feeds: bool) -> str:
    """``instruction`` with the plants this task leaves out now, in place of those it named before."""
    note = _names(_NO_WATER, rest.dry.values()) + (_names(_NO_FERTILIZER, rest.unfed.values()) if feeds else "")
    return _NOTE.sub("", instruction) + note


def _names(lead: str, plants: Collection[str]) -> str:
    names = sorted(plants)
    if not names:
        return ""
    more = f" and {len(names) - _NAMED_PLANTS} more" if len(names) > _NAMED_PLANTS else ""
    return f" [{lead}: {', '.join(names[:_NAMED_PLANTS]).translate(_NO_BRACKETS)}{more}]"


def adapt_open_plan_tasks(
    task_repo: ITaskRepository, run_key: str, rest: RunRest, *, tenant_key: str, feeds: Callable[[str | None], bool]
) -> list[Task]:
    """Skip the pending plan tasks that serve no plant now, and name the plants the others leave out.

    ``feeds`` tells whether the task of a channel (``None``: of the whole run) gives fertilizer. Left alone are a task
    in progress, one the user opened again and a series. Each write is conditional: what the user did meanwhile stays.

    Returns:
        The skipped tasks, whose notifications the caller ends.
    """
    if not tenant_key:
        return []
    skipped: list[Task] = []
    for task in task_repo.find_by_field("planting_run_key", run_key):
        is_plan_task, channel_id = plan_task_channel(task)
        if not is_plan_task or task.tenant_key != tenant_key or task.status != TaskStatus.PENDING:
            continue
        gives_fertilizer = feeds(channel_id)
        if rest.stops_the_plan or (rest.nobody_to_feed and gives_fertilizer):
            if task.reopened_at is None and not task.recurrence_rule:
                closed = task_repo.skip_pending_task(task, tenant_key=tenant_key)
                skipped += [closed] if closed is not None else []
            continue
        instruction = with_rest_note(task.instruction, rest, feeds=gives_fertilizer)
        if instruction != task.instruction:
            task_repo.write_pending_instruction(task, tenant_key=tenant_key, instruction=instruction)
    return skipped
