"""How a seed loader tells the row it shipped from an entry of someone's own (F-55, #3393).

A loader looks a row up through :class:`~app.domain.engines.catalogue_identity.SeedRows`:

* ``shipped(name)`` - its own row, to be written again. It hands what it writes to :func:`ship`; a loader that leaves
  existing rows alone marks them once with :func:`mark_shipped`.
* only ``linked(name)`` - someone's own entry stands for the name, or the shipped row a person renamed.
  :func:`left_alone` says so, and the loader writes neither the entry nor what belongs to it, and creates none.
* neither - the row is created.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

import structlog

from app.domain.engines.catalogue_identity import SHIPPED_FIELD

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
    """Log, once per start, that ``holder`` stands for the shipped ``name`` and stays as it is."""
    key = str(getattr(holder, "key", None) or "")
    if (catalogue, key) in _logged:
        return
    _logged.add((catalogue, key))
    if getattr(holder, SHIPPED_FIELD, None) is None:
        logger.warning("seed_name_held_by_own_entry", catalogue=catalogue, name=name, key=key)
    else:
        logger.info("seed_row_renamed_and_left_alone", catalogue=catalogue, name=name, key=key)


def ship(row: ShippedRow) -> None:
    """Prepare the seed's ``row`` for the write: it records the name it is shipped under."""
    row.shipped_as = row.name


def mark_shipped[Row: ShippedRow](stored: Row, shipped_as: str, update: Callable[[str, Row], object]) -> None:
    """Record on an existing row that it is the one shipped as ``shipped_as``; written once."""
    if stored.shipped_as is None:
        stored.shipped_as = shipped_as
        update(getattr(stored, "key", None) or "", stored)
