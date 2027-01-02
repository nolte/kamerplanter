"""How often one account may take another display name (REQ-055 PS-SOC-072, F-44).

A text with the old name stays off the public profiles of its gardens until somebody confirms it, so an account that
changes its name again and again could withhold many. A route limit would also count a change of the language; only a
new name is counted here, in the storage of the shared limiter.
"""

from __future__ import annotations

import time

from fastapi import Request
from limits import parse

from app.api.v1.auth.router import limiter, user_rate_limit_key
from app.common.exceptions import RateLimitError
from app.config.settings import settings

_BUCKET = "display-name-changes"


def count_new_display_name(request: Request) -> None:
    """Before the change is written.

    Raises:
        RateLimitError: the account has had its changes of the day.
    """
    if not limiter.enabled:
        return
    limit, person = parse(settings.rate_limit_display_name_changes), user_rate_limit_key(request)
    counter = limiter.limiter
    if not counter.hit(limit, _BUCKET, person):
        reset_at = counter.get_window_stats(limit, _BUCKET, person).reset_time
        raise RateLimitError("display_name", max(1, int(reset_at - time.time())))
