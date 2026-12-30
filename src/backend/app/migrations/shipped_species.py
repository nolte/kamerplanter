"""The scientific names of the species that ship with Kamerplanter, read from the seed files.

The stored row cannot prove that a species ships: a CSV import before #1110 wrote
``origin = system`` without an owner, exactly like the seed loaders do. The seed files can.
"""

from __future__ import annotations

from functools import cache

from app.domain.calculators.scientific_name import normalize_scientific_name
from app.migrations.yaml_loader import SEED_DATA_DIR, load_yaml_path


@cache
def shipped_species_names() -> frozenset[str]:
    """Normalized names of every seeded species. Parsing takes seconds, so once per process."""
    entries = list(load_yaml_path(SEED_DATA_DIR / "species.yaml")["species"])
    for path in (*sorted(SEED_DATA_DIR.glob("plant_info*.yaml")), SEED_DATA_DIR / "adventskalender.yaml"):
        entries.extend(load_yaml_path(path).get("new_species") or [])
    return frozenset(normalize_scientific_name(entry["scientific_name"]) for entry in entries)
