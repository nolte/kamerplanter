"""Whether this installation shows plant profiles to everybody, and since when (REQ-055 §9.5, PS-NFR-010; F-42).

``SOCIAL_PUBLIC_PROFILES_ENABLED`` is a setting of the process: after a restart nobody could tell whether it had been
off in between. Every start of the API therefore records how it stands. From off to on a new *period* begins, and a
profile keeps the period in which its level was chosen: a level from an earlier one applies again only once somebody
chooses it.
"""

from __future__ import annotations

import uuid

from app.domain.interfaces.public_profile_switch_repository import IPublicProfileSwitchRepository


class PublicProfileSwitch:
    def __init__(self, repo: IPublicProfileSwitchRepository, *, enabled: bool) -> None:
        self._repo = repo
        self._enabled = enabled

    def record_start(self) -> None:
        self._repo.record(enabled=self._enabled, new_period=uuid.uuid4().hex)

    def period(self) -> str | None:
        """The running period, ``None`` while nothing is shown.

        A read never starts one: a process that still has the switch on after another one recorded it off shows nothing.
        """
        return self._repo.current_period() if self._enabled else None
