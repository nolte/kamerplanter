"""How a seed loader finds the row it shipped again after the platform admin renamed it (F-55, #3393).

A loader matches through :func:`~app.domain.engines.catalogue_identity.rows_by_seed_name` and hands what it writes to
:func:`ship`. A loader that leaves existing rows alone marks them once with :func:`mark_shipped`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from app.domain.engines.catalogue_identity import comparison_key


class ShippedRow(Protocol):
    name: str
    shipped_as: str | None


def ship(row: ShippedRow, stored: ShippedRow | None = None) -> None:
    """Prepare the seed's ``row`` for the write: it records its shipped name and keeps the name ``stored`` was given."""
    row.shipped_as = row.name
    if stored is not None and comparison_key(stored.name) != comparison_key(row.name):
        row.name = stored.name


def mark_shipped[Row: ShippedRow](stored: Row, shipped_as: str, update: Callable[[str, Row], object]) -> None:
    """Record on an existing row that it is the one shipped as ``shipped_as``; written once."""
    if stored.shipped_as is None:
        stored.shipped_as = shipped_as
        update(getattr(stored, "key", None) or "", stored)
