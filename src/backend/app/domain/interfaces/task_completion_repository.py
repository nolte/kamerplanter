"""Persistence of the atomic task completion (REQ-053 §12.3, GP-FR-083, GP-FR-149; WP 4.3).

One method per transition, each **one transaction** over the task, the care event, the specialist document and the
edges. The service computes everything it needs (validation, the documents) before it calls; the repository only
re-checks what a concurrent request could have changed — the task's status — inside the transaction.

Every method takes the tenant keyword-only without a default and filters on it in the statement: a task of
another tenant answers exactly like an absent one.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from typing import cast

from app.domain.interfaces.care_reminder_repository import ICareReminderRepository
from app.domain.interfaces.client_watering_repository import IClientWateringRepository
from app.domain.interfaces.feeding_repository import IFeedingRepository
from app.domain.interfaces.notification_repository import INotificationRepository
from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.interfaces.task_repository import ITaskRepository
from app.domain.interfaces.watering_log_repository import IWateringLogRepository
from app.domain.interfaces.watering_repository import IWateringRepository
from app.domain.models.care_event import CareEvent
from app.domain.models.task_completion import CompletedTask, CompletionWrite, UndoWrite


@dataclass(frozen=True)
class TransitionContext:
    """What a completion, a skip or a confirmation writes through: the repositories of ONE transaction (F-9).

    A read through them sees what the transition wrote before. ``atomic`` is ``False`` only for
    :func:`without_transaction`.
    """

    tasks: ITaskRepository
    care: ICareReminderRepository
    watering_logs: IWateringLogRepository
    notifications: INotificationRepository
    watering_events: IWateringRepository
    feeding_events: IFeedingRepository
    #: Read only, to look again at what was read before; ``None`` for a service built without the transition.
    runs: IPlantingRunRepository | None = None
    #: The ids of confirmed waterings (#3493); ``None`` like ``runs``.
    client_waterings: IClientWateringRepository | None = None
    atomic: bool = True


@contextmanager
def without_transaction(
    *,
    tasks: ITaskRepository | None = None,
    care: ICareReminderRepository | None = None,
    watering_logs: IWateringLogRepository | None = None,
    notifications: INotificationRepository | None = None,
    watering_events: IWateringRepository | None = None,
    feeding_events: IFeedingRepository | None = None,
) -> Iterator[TransitionContext]:
    """The context of a service built without the transition: its own repositories, each write on its own.

    For unit tests of a service alone; one over the database is not built without the transition
    (:func:`require_transition`). A repository the service has none of is not used by it.
    """
    yield TransitionContext(
        tasks=cast("ITaskRepository", tasks),
        care=cast("ICareReminderRepository", care),
        watering_logs=cast("IWateringLogRepository", watering_logs),
        notifications=cast("INotificationRepository", notifications),
        watering_events=cast("IWateringRepository", watering_events),
        feeding_events=cast("IFeedingRepository", feeding_events),
        atomic=False,
    )


def require_transition(collaborator: object | None, *repositories: object | None, missing: str, service: str) -> None:
    """Refuse to build *service* over the database without the completion transition (#1061).

    Built all the same, it fell back to :func:`without_transaction`: task, log and confirmation were stored one by
    one, and one that was refused left the others behind. Only a service over doubles may do that.
    """
    if collaborator is None and any(getattr(each, "is_database_backed", False) is True for each in repositories):
        raise ValueError(f"{service} writes to the database: wire `{missing}`, or its answers are not atomic (F-9).")


class ITaskCompletionRepository(ABC):
    @abstractmethod
    def plant_location(self, plant_key: str, *, tenant_key: str) -> str | None:
        """The location key the tenant's plant stands in; ``None`` for a foreign, absent or unplaced plant."""

    @abstractmethod
    def plants_in_locations(self, location_keys: list[str], *, tenant_key: str) -> list[str]:
        """The keys of the tenant's plants standing in one of ``location_keys`` and not removed, oldest key first."""

    @abstractmethod
    def task_event(self, task_key: str, *, tenant_key: str) -> CareEvent | None:
        """The open head of the care-event chain the task was logged as: not voided, not superseded.

        ``None`` when the task logged nothing (or the tenant's task is absent).
        """

    @abstractmethod
    def transition(
        self, *, tenant_key: str, answers: int = 1, spent_seconds: float = 0.0
    ) -> AbstractContextManager[TransitionContext]:
        """Open the one transaction in which something is marked done, skipped or confirmed (F-9).

        Leaving the block commits; any exception takes back everything. Read what you need **before** opening it, and
        never call out of it: the time budget runs and the documents are locked. ``answers`` is how many reminders the
        block answers; the budget grows with it, up to :data:`MAX_ANSWER_SECONDS` less the ``spent_seconds`` the
        request took to prepare them. More work than that is refused with
        :class:`TransactionTimeBudgetExceededError` and nothing is stored. A conflict with another writer is
        :class:`WriteConflictError`; nothing was written then, so the request can be repeated.
        """

    @abstractmethod
    def complete(
        self,
        writes: Sequence[CompletionWrite],
        *,
        tenant_key: str,
        follow_up: Callable[[TransitionContext], None] | None = None,
        spent_seconds: float = 0.0,
    ) -> list[CompletedTask]:
        """Complete every task of ``writes`` in ONE transaction — all of them or none.

        Per task, in this order: the stored status is re-read (``ValidationError`` when it is no longer
        ``pending`` / ``in_progress``, ``NotFoundError`` when the tenant has no such task), the specialist document
        and its edges are inserted, the care event is stored with ``source_ref`` pointing at the document (and its
        ``care_event_at`` / ``care_event_for`` / ``task_logged_as`` edges), and the task patch is applied.

        ``follow_up`` then writes what belongs to the completion (next occurrence, care state, notification) in the
        same transaction, under the rules of :meth:`transition`; ``spent_seconds`` counts as there.
        """

    @abstractmethod
    def reopen(self, write: UndoWrite, *, tenant_key: str) -> None:
        """Reopen the task and — when ``write.event_key`` is set — void its care event, in ONE transaction.

        Raises:
            NotFoundError: the task is absent or another tenant's.
            ValidationError: the task is no longer ``completed`` / ``skipped``.
            PlanError: ``care_event.sequence`` — the event is voided or superseded since the service read it.
        """
