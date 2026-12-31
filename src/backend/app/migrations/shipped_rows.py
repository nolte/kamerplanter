"""How a seed loader tells the row it shipped from an entry of someone's own (F-55, #3393).

A loader looks a row up through :class:`~app.domain.engines.catalogue_identity.SeedRows`:

* ``shipped(name)`` - its own row. It hands what it writes to :func:`ship`; a loader that leaves existing rows alone
  marks them once with :func:`mark_shipped`.
* only ``linked(name)`` - someone's own entry holds the name. :func:`left_alone` says so, and the loader neither writes
  to it nor creates its own row beside it.
* neither - the row is created.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

import structlog

logger = structlog.get_logger()


class ShippedRow(Protocol):
    name: str
    shipped_as: str | None


#: ``(catalogue, key)`` of the entries this start has logged: several files ship one name.
_logged: set[tuple[str, str]] = set()


def start_of_a_seed_run() -> None:
    """Let :func:`left_alone` log each entry once more."""
    _logged.clear()


def left_alone(catalogue: str, name: str, holder: object) -> None:
    """Log, once per start, that ``holder`` has the shipped ``name`` and stays as it is."""
    key = str(getattr(holder, "key", None) or "")
    if (catalogue, key) not in _logged:
        _logged.add((catalogue, key))
        logger.warning("seed_name_held_by_own_entry", catalogue=catalogue, name=name, key=key)


def ship(row: ShippedRow, stored: ShippedRow | None = None) -> None:
    """Prepare the seed's ``row`` for the write: it records its shipped name and keeps the name ``stored`` was given."""
    row.shipped_as = row.name
    if stored is not None and stored.shipped_as is not None and stored.name != stored.shipped_as:
        row.name = stored.name


def mark_shipped[Row: ShippedRow](stored: Row, shipped_as: str, update: Callable[[str, Row], object]) -> None:
    """Record on an existing row that it is the one shipped as ``shipped_as``; written once."""
    if stored.shipped_as is None:
        stored.shipped_as = shipped_as
        update(getattr(stored, "key", None) or "", stored)
