"""F-39 — v0125 on a volume from before: collections and indexes, no profile, and back again."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from app.data_access.arango import collections as col
from app.migrations.framework.report import MigrationError
from app.migrations.versions.v0125_plant_identities import migration
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_world import ME, A, lay_out, service_over
from tests.support.seed_boot import create_database

pytestmark = pytest.mark.usefixtures("arango_db")

BOTH = {col.PLANT_IDENTITIES, col.SOCIAL_AUDIT_EVENTS}


@pytest.fixture
def old_volume() -> Iterator[Any]:
    name = run_database_name("v0125")
    system, db = create_database(name)
    lay_out(db)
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
    assert set(report.details["collections"]) == BOTH
    assert report.changed == 0
    assert _collections(old_volume) == set()


def test_up_creates_the_collections_the_start_would_and_no_profile(old_volume) -> None:
    assert migration.up(old_volume).changed > 2
    created = _indexes(old_volume)
    assert (("held_slugs[*]",), True, False) in created[col.PLANT_IDENTITIES]
    assert old_volume.collection(col.PLANT_IDENTITIES).count() == 0
    col.ensure_collections(old_volume)
    assert _indexes(old_volume) == created
    assert migration.up(old_volume).changed == 0


def test_up_adds_an_index_that_is_missing(old_volume) -> None:
    migration.up(old_volume)
    identities = old_volume.collection(col.PLANT_IDENTITIES)
    held = next(i for i in identities.indexes() if i["fields"] == ["held_slugs[*]"])
    identities.delete_index(held["id"])
    assert migration.up(old_volume).details["indexes"] == ["plant_identities:held_slugs[*]"]


def test_an_index_that_is_not_unique_does_not_count_as_the_unique_one(old_volume) -> None:
    migration.up(old_volume)
    identities = old_volume.collection(col.PLANT_IDENTITIES)
    held = next(i for i in identities.indexes() if i["fields"] == ["held_slugs[*]"])
    identities.delete_index(held["id"])
    identities.add_persistent_index(fields=["held_slugs[*]"], unique=False)
    assert migration.up(old_volume).details["indexes"] == ["plant_identities:held_slugs[*]"]
    assert (("held_slugs[*]",), True, False) in _indexes(old_volume)[col.PLANT_IDENTITIES]
    assert migration.up(old_volume).changed == 0


def test_down_removes_both_while_they_are_empty(old_volume) -> None:
    migration.up(old_volume)
    assert migration.down(old_volume, dry_run=True).changed == 0
    assert _collections(old_volume) == BOTH
    assert migration.down(old_volume).changed == 2
    assert _collections(old_volume) == set()
    assert migration.down(old_volume).changed == 0


def test_down_refuses_to_destroy_a_profile(old_volume) -> None:
    migration.up(old_volume)
    service_over(old_volume).create("p1", {}, tenant_key=A, actor=ME)
    with pytest.raises(MigrationError, match="plant_identities"):
        migration.down(old_volume)
    assert old_volume.collection(col.PLANT_IDENTITIES).count() == 1
