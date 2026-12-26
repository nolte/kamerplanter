"""F-30 acceptance-9 — who sends the care reminders and the daily summary of one morning."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import Literal

#: What is sent once per morning.
MorningSend = Literal["dispatch_due_care", "daily_summary"]


class IMorningClaimRepository(ABC):
    """One claim per kind and UTC day: the morning chain and the deadline beat ask, exactly one is answered yes."""

    @abstractmethod
    def claim(self, kind: MorningSend, day: date) -> bool:
        """Take the send of *kind* for *day*; ``False`` when it was taken before. Atomic across processes."""
        ...

    @abstractmethod
    def release(self, kind: MorningSend, day: date) -> None:
        """Give back a claim whose send failed before it could finish, so the deadline beat still sends."""
        ...

    @abstractmethod
    def finish(self, kind: MorningSend, day: date) -> None:
        """Record on the claim of *day* that its send ran to the end."""
        ...

    @abstractmethod
    def is_finished(self, kind: MorningSend, day: date) -> bool:
        """Whether the send of *kind* for *day* ran to the end; ``False`` while it runs or after it was cut off."""
        ...
