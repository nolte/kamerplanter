"""Addresses of plant profiles whose garden was erased: taken for 90 days, and nobody can say whose they were.

REQ-055 PS-PI-018 (F-42, operator decision 2027-01-01). Kept is a keyed digest of the address and the day it is free
again. Addresses are short and could be guessed from a plain digest; without the key nobody can test a guess.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any

from app.common.enums import IdentityStatus, SlugEntryMode
from app.domain.engines.plant_identity_engine import TOMBSTONE_DAYS

#: Keeps the key apart from everything else derived from the same secret.
_LABEL = b"kamerplanter-plant-address-lock/1"


class PlantAddressLockEngine:
    def __init__(self, secret: str) -> None:
        """``secret`` of this installation. With another one the locks of the old one no longer match any address:
        these addresses are free early, and the rows still go after their time.
        """
        self._key = hmac.new(secret.encode(), _LABEL, hashlib.sha256).digest()

    def mark_of(self, slug: str) -> str:
        return hmac.new(self._key, slug.encode(), hashlib.sha256).hexdigest()

    @classmethod
    def left_by(cls, profile: Mapping[str, Any], *, now: datetime) -> dict[str, datetime]:
        """Every address a stored ``profile`` or tombstone holds at ``now``, and until when it stays taken.

        90 days; a block that runs already (a deleted profile, an address given up) ends when it would have ended.
        """
        end = now + timedelta(days=TOMBSTONE_DAYS)
        locks: dict[str, datetime] = {}
        if (slug := profile.get("public_slug")) is not None:
            runs_until = end
            deleted_at = _instant(profile.get("deleted_at"))
            if profile.get("status") == IdentityStatus.DELETED and deleted_at is not None:
                runs_until = min(end, deleted_at + timedelta(days=TOMBSTONE_DAYS))
            locks[slug] = runs_until
        history: Sequence[Mapping[str, Any]] = profile.get("slug_history") or ()
        for entry in history:
            valid_until = _instant(entry.get("valid_until"))
            if valid_until is not None and valid_until <= now:
                continue
            is_block = entry.get("mode") == SlugEntryMode.BLOCKED
            locks[entry["slug"]] = min(end, valid_until) if is_block and valid_until is not None else end
        return {slug: until for slug, until in locks.items() if until > now}


def _instant(stored: Any) -> datetime | None:
    """A stored moment; ``None`` for one that cannot be read, which then shortens nothing."""
    try:
        moment = datetime.fromisoformat(stored)
    except TypeError, ValueError:
        return None
    return moment if moment.tzinfo is not None else None
