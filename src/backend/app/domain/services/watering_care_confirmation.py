"""What a confirmed watering of a run means for the care reminders of its plants, for both confirmation services.

What they need is read before the transaction (:func:`prepare_care_of_watered_plants`) and written in it
(:func:`confirm_care_of_watered_plants`).
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import datetime
from typing import TYPE_CHECKING

from app.common.enums import ApplicationMethod, ConfirmAction, ReminderType
from app.domain.engines.watering_task_purity import applications_of_the_same_kind
from app.domain.models.care_reminder import CareConfirmation

if TYPE_CHECKING:
    from app.domain.interfaces.care_reminder_repository import ICareReminderRepository
    from app.domain.interfaces.task_completion_repository import TransitionContext
    from app.domain.models.task import Task
    from app.domain.services.care_reminder_service import CareReminderService


def prepare_care_of_watered_plants(
    plant_keys: Collection[str],
    *,
    care_repo: ICareReminderRepository | None,
    care_service: CareReminderService | None,
    confirmed_at: datetime,
    task_key: str | None,
) -> list[CareConfirmation]:
    """The care confirmation of every plant a confirmed watering reached; nothing is written.

    ``plant_keys`` are the tenant's own (``own_run_plants``, SEC-001). A plant without a care profile has no reminder
    to confirm (#1898).
    """
    if care_repo is None:
        return []
    profiles = [care_repo.get_profile_by_plant_key(plant_key) for plant_key in plant_keys]
    return [
        CareConfirmation(
            plant_key=profile.plant_key,
            care_profile_key=profile.key,
            reminder_type=ReminderType.WATERING,
            action=ConfirmAction.CONFIRMED,
            confirmed_at=confirmed_at,
            task_key=task_key,
            interval_base_days=care_service.watering_base_days(profile) if care_service is not None else None,
        )
        for profile in profiles
        if profile is not None and profile.key
    ]


def confirm_care_of_watered_plants(
    context: TransitionContext,
    confirmations: Sequence[CareConfirmation],
    method: ApplicationMethod,
    *,
    care_service: CareReminderService | None,
    answered: Sequence[Task],
    tenant_key: str,
    confirmed_at: datetime,
    watering_log_key: str | None = None,
) -> None:
    """Store the confirmations, close each plant's own watering task and end every notification the watering answers.

    A plant that gets no fertilizer keeps a reminder beside the run's tasks (#3450); left open, it would ask for the
    same water again. A leaf spray or top dressing is no watering and closes none. ``answered`` are the tasks of the
    run this confirmation has closed.
    """
    open_reminders: dict[str, Task] = {}
    if confirmations:
        # Asked before the reminders are closed: a stretched interval stays out of the learning (F-30).
        open_reminders = context.tasks.find_open_care_tasks(
            [each.plant_key for each in confirmations], ReminderType.WATERING, tenant_key=tenant_key
        )
        deferred = {plant_key for plant_key, task in open_reminders.items() if task.was_deferred}
        context.care.create_confirmations(
            [
                each.model_copy(
                    update={
                        "watering_log_key": watering_log_key,
                        "closes_deferred_task": each.plant_key in deferred,
                    }
                )
                for each in confirmations
            ]
        )
    if care_service is None:
        return
    is_watering = method in applications_of_the_same_kind(ApplicationMethod.DRENCH)
    care_service.end_answered_by_run_watering(
        context,
        answered=answered,
        reminders=list(open_reminders.values()) if is_watering else [],
        tenant_key=tenant_key,
        watered_at=confirmed_at,
    )
