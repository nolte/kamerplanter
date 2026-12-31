"""Seed the standard substrate catalog (REQ-019).

Loads ``seed_data/substrates.yaml`` into the ``substrates`` collection. The seed
is idempotent: an existing substrate is identified by type, brand and German name
(:data:`~app.domain.engines.catalogue_identity.NATURAL_KEYS`) and skipped on re-runs, so
repeated startups never duplicate the catalog. One the platform admin renamed is found by
the name it was shipped under.

The seeded media are **global** rows (``tenant_key`` empty) of a hybrid catalogue:
a tenant's own mixes live in the same collection (#1195). The identity check
therefore looks at the global rows only (#2027). It
used to read the whole collection, so a tenant's mix with a seed's identity counted
as the seed being present, and the global row was never created for anyone.
"""

from typing import Any

import structlog

from app.common.dependencies import get_substrate_repo
from app.data_access.arango import collections as col
from app.domain.engines.catalogue_identity import NATURAL_KEYS, SeedRows, comparison_key
from app.domain.models.substrate import Substrate
from app.migrations.shipped_rows import left_alone
from app.migrations.yaml_loader import load_yaml

logger = structlog.get_logger()

_SEPARATOR = " | "


def _seed_name(substrate: Substrate) -> str:
    """The parts of the natural key in one string: a substrate has no single field that names it."""
    row = substrate.model_dump(mode="json")
    return _SEPARATOR.join(str(row[part.field] or "") for part in NATURAL_KEYS["substrates"].parts)


def _folded(seed_name: str) -> str:
    return _SEPARATOR.join(comparison_key(part) for part in seed_name.split(_SEPARATOR))


def _name_before_the_update(substrate: Substrate) -> tuple[str, str]:
    """What this loader told substrates apart by before F-55: the brand counted only without a German name."""
    return substrate.type.value, substrate.name_de or substrate.brand or ""


def _find_shipped(stored: list[Substrate], seeds: list[Substrate]) -> dict[str, Substrate]:
    """``seed name -> the row this loader shipped``.

    On the first start after the update no row carries ``shipped_as``. A row whose brand was edited since it was
    shipped is then recognised once more the way the loader did it before. All of them are marked in one step before
    anything else is written, so an interrupted start leaves either no mark or every one.
    """
    rows = SeedRows(stored, _seed_name, _folded)
    found = {name: row for seed in seeds if (row := rows.shipped(name := _seed_name(seed))) is not None}
    if any(row.shipped_as for row in stored):
        return found
    taken = {row.key for row in found.values()}
    earlier: dict[tuple[str, str], Substrate] = {}
    for row in stored:
        if row.key not in taken:
            earlier.setdefault(_name_before_the_update(row), row)
    for seed in seeds:
        name = _seed_name(seed)
        if rows.linked(name) is None and (row := earlier.pop(_name_before_the_update(seed), None)) is not None:
            found[name] = row
    return found


def run_seed_substrates() -> None:
    """Create the standard substrate catalog from YAML seed data (idempotent)."""
    repo = get_substrate_repo()
    data = load_yaml("substrates.yaml")
    raw_substrates: list[dict[str, Any]] = data.get("substrates", [])
    seeds = [Substrate.model_validate(raw) for raw in raw_substrates]

    # The global (seeded) substrates, never a tenant's mix.
    stored = repo.get_global_substrates()
    shipped = _find_shipped(stored, seeds)
    rows = SeedRows(stored, _seed_name, _folded)

    unmarked = {row.key or "": name for name, row in shipped.items() if row.shipped_as is None}
    if unmarked:
        repo.mark_substrates_shipped(unmarked)

    created = 0
    for substrate in seeds:
        seed_name = _seed_name(substrate)
        if seed_name in shipped:
            continue
        holder = rows.linked(seed_name)
        if holder is not None:
            left_alone(col.SUBSTRATES, seed_name, holder)
            continue

        substrate.shipped_as = seed_name
        rows.add(repo.create_substrate(substrate))
        created += 1
        logger.info(
            "substrate_seeded",
            type=substrate.type.value,
            name_de=substrate.name_de,
            brand=substrate.brand,
        )

    logger.info(
        "seed_substrates_complete",
        created=created,
        total=len(raw_substrates),
    )


if __name__ == "__main__":
    from app.config.logging import setup_logging

    setup_logging()
    from app.migrations.arango_setup import run_setup

    run_setup()
    run_seed_substrates()
