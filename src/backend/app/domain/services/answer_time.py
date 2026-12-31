"""How long a request has been at work on its answers (F-9, REQ-022 "Obergrenze der Dauer")."""

import time

from app.common.exceptions import TransactionTimeBudgetExceededError
from app.domain.models.task_completion import MAX_ANSWER_SECONDS

#: The clock of :class:`AnswerTime`; a name of this module so that a test can replace it alone.
clock = time.monotonic


class AnswerTime:
    """The time since the request started to prepare its answers; preparing and storing share one bound."""

    def __init__(self, entity: str) -> None:
        self._entity = entity
        self._started = clock()

    def spent(self) -> float:
        return clock() - self._started

    def require_time_to_store(self) -> None:
        """Refuse to prepare another answer once half the time is gone: storing takes longer than reading.

        Raises:
            TransactionTimeBudgetExceededError: nothing is stored; the request has to be split.
        """
        spent = self.spent()
        if spent > MAX_ANSWER_SECONDS / 2:
            raise TransactionTimeBudgetExceededError(
                self._entity, budget_seconds=MAX_ANSWER_SECONDS / 2, elapsed_seconds=spent
            )
