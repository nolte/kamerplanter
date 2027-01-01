"""F-39 (#2141) - what an older version leaves of the profiles when it removes a plant, a garden or an account.

The older version knows neither collection. After the update the night brings each leftover to the end the running
version would have given it, and touches nothing whose plant, garden and account exist.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.common import dependencies
from app.common.enums import IdentityStatus, IdentityStatusReason
from app.data_access.arango import collections as col
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.domain.models.privacy import ANONYMIZED_MARKER
from app.tasks.retention_tasks import purge_plant_identity_addresses
from tests.integration.test_plant_identity_api import Garden, database, db  # noqa: F401 - two are fixtures
from tests.support.plant_identity_world import A, B, audit, profile_of

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture
def garden(db) -> Garden:  # noqa: F811
    db.collection(col.USERS).insert({"_key": "me", "email": "me@example.org"}, overwrite=True)
    made = Garden(db)
    for plant in ("p1", "p2"):
        assert made.call("POST", plant, public_slug=f"{plant}-mona", bio="privat").status_code == 201
    yield made
    db.collection(col.USERS).delete("me", ignore_missing=True)


def _night(db) -> int:  # noqa: F811
    return ArangoPlantIdentityRepository(db).settle_leftovers(now=datetime.now(UTC))


def _everything(db) -> tuple[list, list]:  # noqa: F811
    profiles = sorted(db.collection(col.PLANT_IDENTITIES).all(), key=lambda row: row["_key"])
    return profiles, audit(db)


def test_a_profile_without_its_plant_ends_like_one_deleted_with_it(db, garden) -> None:  # noqa: F811
    kept = profile_of(db, "p2")
    db.collection(col.PLANT_INSTANCES).delete("p1")
    assert ArangoPlantIdentityRepository(db).count_live(tenant_key=A) == 2
    assert _night(db) == 1
    assert profile_of(db, "p1") is None
    left = next(iter(db.collection(col.PLANT_IDENTITIES).find({"former_plant_instance_key": "p1"})))
    assert (left["status"], left["held_slugs"], "bio" in left, "created_by" in left) == (
        "deleted",
        ["p1-mona"],
        False,
        False,
    )
    assert audit(db)[-1]["details"]["reason"] == IdentityStatusReason.PLANT_REMOVED
    assert ArangoPlantIdentityRepository(db).count_live(tenant_key=A) == 1
    assert profile_of(db, "p2") == kept
    assert _night(db) == 0


@pytest.mark.parametrize("deleted_before", [False, True])
def test_the_block_of_a_plant_that_is_gone_ends(db, garden, deleted_before) -> None:  # noqa: F811
    db.collection(col.PLANT_IDENTITIES).update(
        {"_key": profile_of(db, "p1")["_key"], "status": "suspended", "status_reason": "operator"}
    )
    if deleted_before:
        assert garden.call("DELETE", "p1", confirm_slug="p1-mona").status_code == 204
        assert _night(db) == 0  # the plant is there: the marker stays
    db.collection(col.PLANT_INSTANCES).delete("p1")
    assert _night(db) == 1
    left = next(iter(db.collection(col.PLANT_IDENTITIES).find({"former_plant_instance_key": "p1"})))
    assert (left["status"], left.get("status_reason")) == (IdentityStatus.DELETED, None)
    assert _night(db) == 0


def test_a_garden_that_is_gone_takes_its_profiles_and_their_log_along(db, garden) -> None:  # noqa: F811
    assert Garden(db, B).call("POST", "b1", bio="privat").status_code == 201
    of_a = [row for row in audit(db) if row["tenant_key"] == A]
    db.collection(col.TENANTS).delete(B)
    assert _night(db) == 2
    assert profile_of(db, "b1") is None
    assert audit(db) == of_a
    assert profile_of(db, "p1")["bio"] == "privat"
    assert _night(db) == 0


def test_an_account_that_is_gone_is_named_no_more(db, garden) -> None:  # noqa: F811
    db.collection(col.USERS).delete("me")
    assert _night(db) == 4
    assert {profile_of(db, plant)["created_by"] for plant in ("p1", "p2")} == {ANONYMIZED_MARKER}
    assert {(row["actor"]["user_key"], row["actor"]["kind"]) for row in audit(db)} == {(ANONYMIZED_MARKER, "user")}
    assert profile_of(db, "p1")["bio"] == "privat"
    assert _night(db) == 0


def test_nothing_is_touched_while_plant_garden_and_account_exist(db, garden) -> None:  # noqa: F811
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "removed_on": "2026-05-01"})
    before = _everything(db)
    assert _night(db) == 0
    assert _everything(db) == before


def test_a_garden_that_is_being_imported_is_left_alone(db, garden) -> None:  # noqa: F811
    """An import writes the rows of a garden one collection after the other."""
    db.collection(col.PLANT_INSTANCES).delete("p1")
    db.collection(col.TENANTS).update({"_key": A, "status": "importing"})
    assert _night(db) == 0
    db.collection(col.TENANTS).update({"_key": A, "status": "suspended"})
    assert _night(db) == 1


def test_the_nightly_task_does_it(db, garden, monkeypatch) -> None:  # noqa: F811
    monkeypatch.setattr(dependencies, "get_plant_identity_repo", lambda: ArangoPlantIdentityRepository(db))
    db.collection(col.PLANT_INSTANCES).delete("p1")
    assert purge_plant_identity_addresses()["leftovers"] == 1
