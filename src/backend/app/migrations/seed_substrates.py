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
from app.data_access.arango.substrate_repository import ArangoSubstrateRepository
from app.domain.engines.catalogue_identity import NATURAL_KEYS, comparison_key, rows_by_seed_name
from app.domain.models.substrate import Substrate
from app.migrations.yaml_loader import load_yaml

logger = structlog.get_logger()


def _seed_name(substrate: Substrate) -> str:
    """The parts of the natural key in one string: a substrate has no single field that names it."""
    row = substrate.model_dump(mode="json")
    return " | ".join(comparison_key(row[part.field]) for part in NATURAL_KEYS["substrates"].parts)


def _existing_substrates(repo: ArangoSubstrateRepository) -> dict[str, Substrate]:
    """The global (seeded) substrates by seed name, never a tenant's mix."""
    return rows_by_seed_name(repo.get_global_substrates(), _seed_name)


def run_seed_substrates() -> None:
    """Create the standard substrate catalog from YAML seed data (idempotent)."""
    repo = get_substrate_repo()
    data = load_yaml("substrates.yaml")
    raw_substrates: list[dict[str, Any]] = data.get("substrates", [])

    existing = _existing_substrates(repo)

    created = 0
    for raw in raw_substrates:
        substrate = Substrate.model_validate(raw)
        seed_name = _seed_name(substrate)
        stored = existing.get(seed_name)
        if stored is not None:
            if stored.shipped_as is None:
                stored.shipped_as = seed_name
                repo.update_substrate(stored.key or "", stored)
            continue

        substrate.shipped_as = seed_name
        existing[seed_name] = repo.create_substrate(substrate)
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
