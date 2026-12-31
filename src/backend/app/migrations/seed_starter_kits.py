"""Seed data for REQ-020 Onboarding Starter Kits.

All data is loaded from seed_data/starter_kits.yaml.
"""

import structlog

from app.common.dependencies import get_db
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.domain.models.starter_kit import StarterKit
from app.migrations.seed_upsert_helpers import load_species_key_map
from app.migrations.yaml_loader import load_yaml

logger = structlog.get_logger()


def run_seed_starter_kits() -> None:
    """Seed starter kits into the database. Idempotent."""
    db = get_db()
    # Seed helper works with raw dicts (find_by_field + create), so opt into
    # raw mode to satisfy the typed base API's fail-fast guard (FR-002 A3).
    repo = BaseArangoRepository(db, col.STARTER_KITS, raw=True)
    data = load_yaml("starter_kits.yaml")

    # scientific_name → _key over the global catalogue: a global kit never points at a tenant's own species
    # (#2857 SEC-001).
    species_key_map = load_species_key_map(db)

    kits = data.get("starter_kits", [])
    created = 0
    updated = 0

    for kit_data in kits:
        # Resolve species_names to species_keys
        species_names = kit_data.pop("species_names", [])
        resolved_keys = [species_key_map[n] for n in species_names if n in species_key_map]
        kit_data["species_keys"] = resolved_keys

        for name in species_names:
            if name not in species_key_map:
                logger.warning("species_not_found_for_kit", name=name, kit=kit_data["kit_id"])

        existing = repo.find_by_field("kit_id", kit_data["kit_id"])
        if not existing:
            kit = StarterKit(**kit_data)
            repo.create(kit)
            created += 1
            logger.info("starter_kit_created", kit_id=kit_data["kit_id"], species=len(resolved_keys))
        else:
            # The file is the only writer of a kit (no API or service caller), so a stored one follows it in every
            # field: a warning added later reaches existing installations (#3456).
            existing_doc = existing[0]
            changed = {field: value for field, value in kit_data.items() if existing_doc.get(field) != value}
            if changed:
                db.collection(col.STARTER_KITS).update({"_key": existing_doc["_key"], **changed})
                updated += 1
                logger.info("starter_kit_updated", kit_id=kit_data["kit_id"], fields=sorted(changed))

    if created or updated:
        logger.info("starter_kits_seeded", created=created, updated=updated, total=len(kits))
