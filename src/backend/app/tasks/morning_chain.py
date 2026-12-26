"""F-30 acceptance-9 — the morning chain and its deadline (REQ-037 §3.3).

``read_measured_rain`` → ``compute_irrigation_demand`` → ``defer_watering_tasks`` → ``notifications.dispatch_due_care``
→ ``notifications.send_daily_summary``: each link queues the next one when it has finished, so the reminders go out
after the deferral and not after a gap between two clock times. The links hand on ``chain_day``, the UTC day the chain
started on; a run without it (after a weather fetch, the 06:40 safety net) computes and defers but sends nothing.

**Start 06:05 UTC**, the slot of the dispatch without a chain: after the default quiet hours have ended in every season
(07:00 Europe/Berlin is 06:00 UTC in winter; a reminder sent inside them is parked instead of delivered). The start is
**not** tied to the generation of the care tasks, which runs on a 24 h interval and at no fixed time: a reminder
generated after the chain ran is neither deferred nor sent by that morning's chain.

**Deadline 06:25 / 06:30 UTC**: the dispatch and the summary keep a beat of their own that sends when the chain has
not. The time limits of the links before the dispatch add up to less than the time to the deadline, so a hanging link
is killed before the deadline beat needs its worker slot.

Chain and deadline both take the :class:`~app.domain.interfaces.morning_claims.IMorningClaimRepository` claim of the
day before they send; whoever comes second sends nothing. The claim also records that its send ran to the end; a
deadline beat that finds one without that mark logs ``morning_send_unfinished`` and does not send again.
"""

from __future__ import annotations

from datetime import date
from typing import Final, TypedDict

from app.config.settings import settings

CHAIN_START_UTC: Final = (6, 5)
DISPATCH_DEADLINE_UTC: Final = (6, 25)
SUMMARY_DEADLINE_UTC: Final = (6, 30)


class LinkLimits(TypedDict):
    """The per-message time limits of one link, as ``send_task`` and a beat entry's ``options`` take them."""

    soft_time_limit: int
    time_limit: int


READ_LIMITS: Final[LinkLimits] = {"soft_time_limit": 4 * 60, "time_limit": 5 * 60}
DEMAND_LIMITS: Final[LinkLimits] = {"soft_time_limit": 7 * 60, "time_limit": 8 * 60}
DEFERRAL_LIMITS: Final[LinkLimits] = {"soft_time_limit": 4 * 60, "time_limit": 5 * 60}


def morning_chain_enabled() -> bool:
    """Whether this installation has a chain: weather fetch **and** irrigation demand are switched on."""
    return settings.weather_enabled and settings.irrigation_demand_enabled


def is_stale(chain_day: str | None, today: date) -> bool:
    """Whether a link belongs to the chain of another day (a message delivered late); such a link sends nothing."""
    return chain_day is not None and chain_day != today.isoformat()
