"""Whether this installation shows plant profiles to everybody, and since when (REQ-055 §9.5, PS-NFR-010; F-42).

``SOCIAL_PUBLIC_PROFILES_ENABLED`` is a setting of the process: after a restart nobody could tell whether it had been
off in between. Every start of the API therefore records how it stands. From off to on a new *period* begins, and a
profile keeps the period in which its level was chosen: a level from an earlier one applies again only once somebody
chooses it.
"""

from __future__ import annotations

import time
import uuid
from functools import cache

import structlog

from app.common.exceptions import WriteConflictError
from app.domain.interfaces.public_profile_switch_repository import IPublicProfileSwitchRepository

logger = structlog.get_logger(__name__)

#: How long a start waits for other starts of this moment, before each new attempt (seconds).
_WAITS = (0.2, 0.5, 1.0)


@cache
def tell_that_nothing_is_shown() -> None:
    """Once for each process: it lasts until the restart, and every public read would say it again."""
    logger.warning(
        "public_profiles_on_without_a_period",
        hint="another instance was started with SOCIAL_PUBLIC_PROFILES_ENABLED off; no profile is shown. Give all "
        "instances the same value and restart them",
    )


class PublicProfileSwitch:
    def __init__(self, repo: IPublicProfileSwitchRepository, *, enabled: bool) -> None:
        self._repo = repo
        self._enabled = enabled

    def record_start(self) -> None:
        """Another instance that starts at the same moment holds the lock only shortly."""
        for wait in (*_WAITS, None):
            try:
                self._repo.record(enabled=self._enabled, new_period=uuid.uuid4().hex)
                return
            except WriteConflictError:
                if wait is None:
                    raise
                time.sleep(wait)

    def period(self) -> str | None:
        """The running period, ``None`` while nothing is shown.

        A read never starts one: a process that still has the switch on after another one recorded it off shows nothing.
        It is looked up with the switch off too: a "no" costs the same reads whatever its reason (PS-SEC-010).
        """
        period = self._repo.current_period()
        if self._enabled and period is None:
            tell_that_nothing_is_shown()
        return period if self._enabled else None
