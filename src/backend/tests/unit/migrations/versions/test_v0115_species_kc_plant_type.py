"""v0115 (F-36): catalogue species without a Kc plant type get the one their Steckbrief states, on a fake volume.

The fake answers the scan and applies the update with the statements' own rules; the real AQL runs in
``tests/integration/test_v0115_species_kc_plant_type.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from app.common.enums import KcPlantType
from app.domain.models.species import Species
from app.migrations import seed_steckbrief_consistency as ssc
from app.migrations.framework.report import IrreversibleMigrationError
from app.migrations.versions.v0115_species_kc_plant_type import migration


class _FakeDb:
    def __init__(self, species: dict[str, dict[str, Any]]) -> None:
        self.species = species
        self.aql = _FakeAql(self)

    def has_collection(self, name: str) -> bool:
        return name == "species"


class _FakeAql:
    def __init__(self, db: _FakeDb) -> None:
        self.db = db
        self.before_apply: Callable[[], None] | None = None

    def execute(self, query: str, bind_vars: dict[str, Any] | None = None, **_: Any) -> Any:
        bind_vars = bind_vars or {}
        assert bind_vars["@species"] == "species"
        field = bind_vars["field"]
        if query == migration.SCAN:
            return iter(
                {
                    "key": key,
                    "scientific_name": doc["scientific_name"],
                    "is_global": not doc.get("tenant_key"),
                    "typed": doc.get(field) is not None,
                }
                for key, doc in sorted(self.db.species.items())
                if doc["scientific_name"] in bind_vars["names"]
            )
        if query == migration.APPLY:
            if self.before_apply is not None:
                self.before_apply()
            written = 0
            for key in bind_vars["keys"]:
                doc = self.db.species.get(key)
                if doc is None or doc.get(field) is not None or doc.get("tenant_key"):
                    continue
                doc[field] = bind_vars["target"]
                written += 1
            return iter([written])
        raise AssertionError(f"unexpected query: {query[:60]}")


def _volume() -> _FakeDb:
    return _FakeDb(
        {
            "sp_currant": {"scientific_name": "Ribes rubrum", "tenant_key": ""},
            "sp_apple": {"scientific_name": "Malus domestica", "tenant_key": None},
            "sp_bean": {"scientific_name": "Phaseolus vulgaris"},
            "sp_set_by_admin": {"scientific_name": "Cucumis sativus", "tenant_key": "", "kc_plant_type": "herb"},
            "sp_tenant_tomato": {"scientific_name": "Solanum lycopersicum", "tenant_key": "t_a"},
            "sp_monstera": {"scientific_name": "Monstera deliciosa", "tenant_key": ""},
        }
    )


def _types(db: _FakeDb) -> dict[str, str | None]:
    return {key: doc.get("kc_plant_type") for key, doc in db.species.items()}


EXPECTED = {
    "sp_currant": "berry",
    "sp_apple": "tree",
    "sp_bean": "legumes",
    "sp_set_by_admin": "herb",
    "sp_tenant_tomato": None,
    "sp_monstera": None,
}


class TestFrozenTable:
    def test_it_holds_only_rows_of_the_kc_table(self) -> None:
        assert len(migration.PLANT_TYPES) == 81
        assert set(migration.PLANT_TYPES.values()) <= {member.value for member in KcPlantType}

    def test_the_frozen_field_is_a_field_of_the_species_model(self) -> None:
        assert migration.FIELD in Species.model_fields

    def test_at_this_version_it_is_what_the_seed_files_carry(self) -> None:
        """Taken from the seed at this version. Remove this test when a Steckbrief changes a type later:
        the table stays frozen, the change then travels with its own migration."""
        seed = ssc.load_seed_plant_types(ssc.repo_root() / "src/backend/app/migrations/seed_data")
        carried = {rows[0][0]: rows[0][1] for rows in seed.values() if rows[0][1] is not None}

        assert carried == migration.PLANT_TYPES


class TestUp:
    def test_empty_catalogue_species_get_their_type_and_nothing_else_is_written(self) -> None:
        db = _volume()

        report = migration.up(db)  # type: ignore[arg-type]

        assert _types(db) == EXPECTED
        assert (report.scanned, report.changed) == (5, 3)
        assert report.details["buckets"]["kept_typed"]["listed"] == ["sp_set_by_admin"]
        assert report.details["buckets"]["skipped_tenant_species"]["listed"] == ["sp_tenant_tomato"]
        assert report.details["per_type"] == {"berry": 1, "legumes": 1, "tree": 1}

    def test_the_dry_run_writes_nothing(self) -> None:
        db = _volume()
        before = _types(db)

        report = migration.up(db, dry_run=True)  # type: ignore[arg-type]

        assert _types(db) == before
        assert (report.changed, report.details["will_write"]) == (0, 3)

    def test_a_second_run_writes_nothing(self) -> None:
        db = _volume()
        migration.up(db)  # type: ignore[arg-type]

        again = migration.up(db)  # type: ignore[arg-type]

        assert _types(db) == EXPECTED
        assert again.changed == 0
        assert "typed_from_steckbrief" not in again.details["buckets"]

    def test_a_species_typed_between_scan_and_write_is_skipped(self) -> None:
        db = _volume()
        db.aql.before_apply = lambda: db.species["sp_currant"].update(kc_plant_type="shrub")

        report = migration.up(db)  # type: ignore[arg-type]

        assert db.species["sp_currant"]["kc_plant_type"] == "shrub"
        assert (report.changed, report.details["skipped_changed_since_scan"]) == (2, 1)

    def test_a_volume_without_the_collection_is_a_no_op(self) -> None:
        class _Empty:
            def has_collection(self, name: str) -> bool:
                return False

        report = migration.up(_Empty())  # type: ignore[arg-type]

        assert (report.scanned, report.changed) == (0, 0)


def test_down_is_refused() -> None:
    assert migration.reversible is False
    with pytest.raises(IrreversibleMigrationError):
        migration.down(_volume())  # type: ignore[arg-type]
