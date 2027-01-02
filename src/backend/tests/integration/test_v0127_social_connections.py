"""F-46 — v0127 on a volume from before: collections and indexes, no linked account, and back again."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from app.data_access.arango import collections as col
from app.migrations.framework.report import MigrationError
from app.migrations.versions.v0127_social_connections import migration
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import create_database

pytestmark = pytest.mark.usefixtures("arango_db")

BOTH = {col.SOCIAL_CONNECTIONS, col.SOCIAL_PROVIDER_APPS}
ONE_ACCOUNT_A_PLANT = ("identity_key", "provider_key")


@pytest.fixture
def old_volume() -> Iterator[Any]:
    name = run_database_name("v0127")
    system, db = create_database(name)
    for collection in BOTH:
        db.delete_collection(collection)
    yield db
    system.delete_database(name)


def _collections(db: Any) -> set[str]:
    return {row["name"] for row in db.collections()} & BOTH


def _indexes(db: Any) -> dict[str, set[tuple[tuple[str, ...], bool, bool]]]:
    return {
        name: {(tuple(i["fields"]), i["unique"], i["sparse"]) for i in db.collection(name).indexes()[1:]}
        for name in BOTH
    }


def test_a_dry_run_names_and_creates_nothing(old_volume) -> None:
    report = migration.up(old_volume, dry_run=True)
    assert (set(report.details["collections"]), report.changed) == (BOTH, 0)
    assert _collections(old_volume) == set()


def test_up_creates_what_the_start_would_and_nobodys_account(old_volume) -> None:
    assert migration.up(old_volume).changed > 2
    created = _indexes(old_volume)
    assert (ONE_ACCOUNT_A_PLANT, True, True) in created[col.SOCIAL_CONNECTIONS]
    assert [old_volume.collection(name).count() for name in BOTH] == [0, 0]
    col.ensure_collections(old_volume)
    assert _indexes(old_volume) == created
    assert migration.up(old_volume).changed == 0


def test_an_index_that_is_not_unique_does_not_count_as_the_unique_one(old_volume) -> None:
    migration.up(old_volume)
    connections = old_volume.collection(col.SOCIAL_CONNECTIONS)
    unique = next(i for i in connections.indexes() if tuple(i["fields"]) == ONE_ACCOUNT_A_PLANT)
    connections.delete_index(unique["id"])
    connections.add_persistent_index(fields=list(ONE_ACCOUNT_A_PLANT), unique=False, sparse=True)
    assert migration.up(old_volume).details["indexes"] == ["social_connections:identity_key,provider_key"]
    assert (ONE_ACCOUNT_A_PLANT, True, True) in _indexes(old_volume)[col.SOCIAL_CONNECTIONS]


def test_down_removes_both_only_while_they_are_empty(old_volume) -> None:
    migration.up(old_volume)
    assert migration.down(old_volume, dry_run=True).changed == 0
    assert _collections(old_volume) == BOTH
    old_volume.collection(col.SOCIAL_PROVIDER_APPS).insert({"_key": "spa_fake_plants.example_1"})
    with pytest.raises(MigrationError, match="social_provider_apps"):
        migration.down(old_volume)
    assert _collections(old_volume) == BOTH
    old_volume.collection(col.SOCIAL_PROVIDER_APPS).truncate()
    assert (migration.down(old_volume).changed, migration.down(old_volume).changed) == (2, 0)
    assert _collections(old_volume) == set()
