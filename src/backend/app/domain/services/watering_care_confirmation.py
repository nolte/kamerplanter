"""What a confirmed watering of a run means for the care reminders of its plants, for both confirmation services.

Apart from ``watering_confirmation_scope``, because the deferral service this module asks reads that one.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import datetime
from typing import TYPE_CHECKING

import structlog

from app.common.enums import ApplicationMethod, ConfirmAction, ReminderType
from app.common.log_privacy import loggable_error
from app.domain.engines.watering_task_purity import applications_of_the_same_kind
from app.domain.models.care_reminder import CareConfirmation
from app.domain.services.watering_deferral_service import answers_deferred_reminder

if TYPE_CHECKING:
    from app.domain.interfaces.care_reminder_repository import ICareReminderRepository
    from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
    from app.domain.interfaces.task_repository import ITaskRepository
    from app.domain.services.care_reminder_service import CareReminderService

logger = structlog.get_logger(__name__)


def confirm_care_of_watered_plants(
    plant_keys: Collection[str],
    method: ApplicationMethod,
    *,
    care_repo: ICareReminderRepository | None,
    care_service: CareReminderService | None,
    plant_repo: IPlantInstanceRepository | None,
    task_repo: ITaskRepository | None,
    tenant_key: str,
    confirmed_at: datetime,
    task_key: str | None,
    watering_log_key: str | None = None,
) -> None:
    """Write the care confirmation of every plant a confirmed watering reached, and close its own watering task.

    A plant that gets no fertilizer keeps a reminder beside the run's tasks (#3450); left open, it would ask for the
    same water again. A leaf spray or top dressing is no watering and closes none.
    """
    if care_repo is None:
        return
    is_watering = method in applications_of_the_same_kind(ApplicationMethod.DRENCH)
    for plant_key in plant_keys:
        # Fail-closed tenant guard (SEC-001): the run's plants come from graph edges, so resolve each one under the
        # tenant before its care profile is read or a confirmation is written; skip silently otherwise.
        plant = plant_repo.get_by_key(plant_key) if plant_repo is not None else None
        if plant is None or plant.tenant_key != tenant_key:
            continue
        # ``care_profile_key`` is required: a plant without a care profile has no reminder to confirm (#1898).
        profile = care_repo.get_profile_by_plant_key(plant_key)
        if profile is None or not profile.key:
            continue
        care_repo.create_confirmation(
            CareConfirmation(
                plant_key=plant_key,
                care_profile_key=profile.key,
                reminder_type=ReminderType.WATERING,
                action=ConfirmAction.CONFIRMED,
                confirmed_at=confirmed_at,
                task_key=task_key,
                watering_log_key=watering_log_key,
                interval_base_days=care_service.watering_base_days(profile) if care_service is not None else None,
                closes_deferred_task=answers_deferred_reminder(
                    task_repo, plant_key, ReminderType.WATERING, tenant_key=tenant_key
                ),
            )
        )
        if care_service is not None and is_watering:
            # The watering is stored: failing here would skip the other plants and make a retry record it twice.
            try:
                care_service.complete_generated_watering_task(plant_key, tenant_key=tenant_key, watered_at=confirmed_at)
            except Exception as exc:
                logger.warning("care_watering_task_not_closed", plant_key=plant_key, error=loggable_error(exc))
