"""How often one person may be told that an address is taken (REQ-055 PS-SEC-037, F-39).

An address is unique across the installation, so the answer "taken" says that somebody, somewhere, has it. A route
limit would count every request; only that answer is counted here, in the storage of the shared limiter.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import Request
from limits import parse

from app.api.v1.auth.router import limiter, user_rate_limit_key
from app.common.exceptions import IdentitySlugBudgetError, IdentitySlugTakenError
from app.config.settings import settings

_BUCKET = "identity-slug-taken"


@contextmanager
def slug_lookup_budget(request: Request, *, proposes: bool = False) -> Iterator[None]:
    """Count the answers "taken" of the wrapped call. With none left the call does not run.

    ``proposes``: the call finds the address itself, and ``mona-2`` says that ``mona`` is taken. It always counts.

    Before, not after: a call that ran could still tell a free address (stored) from a taken one (429).
    """
    if not limiter.enabled:
        yield
        return
    limit, person = parse(settings.rate_limit_identity_slug_taken), user_rate_limit_key(request)
    counter = limiter.limiter

    def refusal() -> IdentitySlugBudgetError:
        reset_at = counter.get_window_stats(limit, _BUCKET, person).reset_time
        return IdentitySlugBudgetError(max(1, int(reset_at - time.time())))

    if not counter.test(limit, _BUCKET, person):
        raise refusal()
    try:
        yield
        if proposes:
            counter.hit(limit, _BUCKET, person)
    except IdentitySlugTakenError as exc:
        if not counter.hit(limit, _BUCKET, person):
            raise refusal() from exc
        raise
