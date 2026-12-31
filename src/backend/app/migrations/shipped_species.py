"""Which species ship with Kamerplanter, answered from the seed files (#3472).

One rule for every bulk job that sends species names to an external source: a row of the
global catalogue counts as shipped when its name is in the seed files. The stored
``origin`` cannot answer that, in either direction: a CSV import before #1110 wrote
``system`` like the seed loaders do, and v0006 marked shipped species of
``adventskalender.yaml`` as ``tenant``.
"""

from __future__ import annotations

from functools import cache

from app.domain.calculators.scientific_name import normalize_scientific_name
from app.migrations.yaml_loader import SEED_DATA_DIR, load_yaml_path


@cache
def shipped_species_names() -> frozenset[str]:
    """Normalized names of every seeded species, read once per process."""
    names: set[str] = set()
    for path in (
        SEED_DATA_DIR / "species.yaml",
        SEED_DATA_DIR / "adventskalender.yaml",
        *sorted(SEED_DATA_DIR.glob("plant_info*.yaml")),
    ):
        data = load_yaml_path(path, fast=True)  # an admin page waits; the default loader takes about 5 s
        section = "species" if path.name == "species.yaml" else "new_species"
        names.update(normalize_scientific_name(entry["scientific_name"]) for entry in data.get(section) or [])
    return frozenset(names)


def is_shipped_species_name(scientific_name: str) -> bool:
    """Whether a global species of this name ships; the caller reads global rows only."""
    return normalize_scientific_name(scientific_name) in shipped_species_names()
