"""F-62 (#3393) - the seed links fish with shared species only.

An edge from a shared fish onto a garden's own species belonged to no garden, and no import takes one.
"""

from __future__ import annotations

import pytest

from app.data_access.arango import collections as col
from app.migrations.seed_fish_species import _seed_compatibility_edges
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the seed writes edges on a real server"),
]


def test_the_seed_links_shared_species_only() -> None:
    name = run_database_name("seed_fish_species_reach")
    system, db = create_database(name)
    try:
        band = {"germination_temp_min_c": 18, "germination_temp_max_c": 26}
        for key, tenant in (("shared", ""), ("legacy", None), ("own", "garden")):
            row = {"_key": key, "scientific_name": key, "scientific_name_normalized": key, **band}
            db.collection(col.SPECIES).insert(row if tenant is None else {**row, "tenant_key": tenant})
        db.collection(col.FISH_SPECIES).insert(
            {"_key": "fish", "temperature_optimal_min_c": 18, "temperature_optimal_max_c": 26}
        )
        assert _seed_compatibility_edges(db) == 2
        ends = {edge["_to"] for edge in db.collection(col.COMPATIBLE_FISH_PLANT)}
        assert ends == {"species/shared", "species/legacy"}
    finally:
        system.delete_database(name)
