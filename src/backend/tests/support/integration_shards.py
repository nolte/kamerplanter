"""How the integration tier is split over parallel CI jobs.

``backend-guards.yml`` runs ``tests/integration/`` as several jobs, each with a
database server of its own, because the tier takes 40-60 minutes in one process
(measured 2026-12-29) and most of that is spent inside the server. A job says
which part it runs in :data:`SHARD_VARIABLE` as ``<index>/<total>``;
``tests/integration/conftest.py`` deselects the rest.

**The split is a function of the file name alone** — SHA-256 of the name modulo
the shard count — so every file is in exactly one shard without a list anyone
has to extend, a new file never moves an existing one, and every job computes
the same answer independently. The unit is the file: module-scoped fixtures
build one database per module, so splitting a module would build it twice.

**Unset means everything.** A local run and a recording of the lane's inputs run
the whole tier. A value that is set and unusable (``5/4``, ``x``, empty) is an
error and never a silent selection, because a shard that quietly ran the wrong
files would report green for them.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from typing import NamedTuple

#: Set by the shard jobs of ``backend-guards.yml``; absent everywhere else.
SHARD_VARIABLE = "INTEGRATION_SHARD"

_SPELLING = re.compile(r"(?P<index>[1-9][0-9]*)/(?P<total>[1-9][0-9]*)", re.ASCII)


class Shard(NamedTuple):
    """One part of the tier: ``index`` runs from 1 to ``total``."""

    index: int
    total: int

    def selects(self, file_name: str) -> bool:
        """Whether this shard runs the test module called *file_name*."""
        return shard_index(file_name, self.total) == self.index


def shard_index(file_name: str, total: int) -> int:
    """The one shard (1-based) that runs the test module called *file_name*."""
    digest = hashlib.sha256(file_name.encode("utf-8")).digest()
    return int.from_bytes(digest, "big") % total + 1


def shard_from_environment(environ: Mapping[str, str]) -> Shard | None:
    """The shard this session runs, or ``None`` for the whole tier.

    Raises:
        ValueError: if the variable is set but is not ``<index>/<total>`` with
            ``1 <= index <= total``.
    """
    value = environ.get(SHARD_VARIABLE)
    if value is None:
        return None
    match = _SPELLING.fullmatch(value)
    if match is None or int(match["index"]) > int(match["total"]):
        raise ValueError(
            f"{SHARD_VARIABLE}={value!r} is not `<index>/<total>` with 1 <= index <= total, e.g. `2/4`. "
            "Unset it to run the whole tier."
        )
    return Shard(int(match["index"]), int(match["total"]))
