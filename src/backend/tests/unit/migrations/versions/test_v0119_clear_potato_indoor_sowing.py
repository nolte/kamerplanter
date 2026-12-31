"""Tests for v0119_clear_potato_indoor_sowing (#3467) against a fake ArangoDB."""

from __future__ import annotations

from typing import Any

import pytest

from app.data_access.arango import collections as col
from app.migrations.versions.v0119_clear_potato_indoor_sowing import migration
from app.migrations.yaml_loader import load_yaml

_FIELD = "sowing_indoor_weeks_before_last_frost"


class _FakeDb:
    def __init__(self, *species: dict[str, Any]) -> None:
        self.rows = {row["_key"]: row for row in species}
        self.writes = 0
        self.aql = self

    def has_collection(self, name: str) -> bool:
        return name == col.SPECIES and bool(self.rows)

    def execute(self, query: str, bind_vars: dict[str, Any] | None = None):
        if query.startswith("UPDATE"):
            assert bind_vars is not None and _FIELD in query and "keepNull: true" in query
            self.rows[bind_vars["key"]][_FIELD] = bind_vars["value"]
            self.writes += 1
            return iter([])
        return iter([dict(row) for row in self.rows.values()])


def _potato(key: str = "sp-potato", **fields: Any) -> dict[str, Any]:
    return {
        "_key": key,
        "scientific_name": "Solanum tuberosum",
        "origin": "system",
        "tenant_key": "",
        _FIELD: 5,
        **fields,
    }


def test_clears_the_seeded_value_once_and_down_restores_it() -> None:
    db = _FakeDb(_potato())

    assert migration.up(db).changed == 1
    assert db.rows["sp-potato"][_FIELD] is None
    assert migration.up(db).changed == 0

    assert migration.down(db).changed == 1
    assert db.rows["sp-potato"][_FIELD] == 5


@pytest.mark.parametrize(
    "fields",
    [{"tenant_key": "tenant-a"}, {"origin": "tenant"}, {_FIELD: 4}, {"scientific_name": "Solanum lycopersicum"}],
    ids=["tenant-owned", "user-created", "changed value", "other species"],
)
def test_leaves_every_other_row_alone(fields: dict[str, Any]) -> None:
    db = _FakeDb(_potato(**fields))

    assert migration.up(db).changed == 0
    assert db.writes == 0


def test_dry_run_and_an_empty_database_write_nothing() -> None:
    db = _FakeDb(_potato())

    assert migration.up(db, dry_run=True).details == {"rows": 1}
    assert db.writes == 0
    assert migration.up(_FakeDb()).changed == 0


def test_no_seed_file_brings_the_value_back() -> None:
    enrichment = load_yaml("plant_info_outdoor_2.yaml")["species_enrichment"]["Solanum tuberosum"]
    row = next(r for r in load_yaml("species.yaml")["species"] if r["scientific_name"] == "Solanum tuberosum")

    assert _FIELD not in enrichment
    assert row.get(_FIELD) is None
