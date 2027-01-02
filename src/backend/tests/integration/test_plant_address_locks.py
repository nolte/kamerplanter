"""F-42 — the addresses of an erased garden stay taken for 90 days, and nothing says whose they were (PS-PI-018)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.common import dependencies
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango import plant_address_locks
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.data_access.arango.tenant_erasure_executor import ArangoTenantErasureExecutor
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.migrations.versions.v0126_plant_address_locks import migration
from app.tasks.retention_tasks import purge_plant_identity_addresses
from tests.integration.test_plant_identity_api import _error, database, db  # noqa: F401 - two are fixtures
from tests.integration.test_tenant_erasure_reach import _delete_through, _service
from tests.support.plant_identity_http import Garden
from tests.support.plant_identity_world import A, B, put

pytestmark = pytest.mark.usefixtures("arango_db")

DAY = timedelta(days=1)


@pytest.fixture(autouse=True)
def _world(db, monkeypatch):  # noqa: F811
    for name in (col.PLANT_ADDRESS_LOCKS, col.TENANT_ERASURE_RECORDS):
        db.collection(name).truncate()
    db.collection(col.TENANTS).update({"_key": A, "slug": A})  # the erasure's tests type the key as the slug
    monkeypatch.setattr(settings, "erasure_tombstone_salt", "the-salt-of-the-tests-the-salt-of-the-tests")
    monkeypatch.setattr(dependencies, "get_plant_identity_repo", lambda: ArangoPlantIdentityRepository(db))


def _erase(db, entry_point: str = "tenant_management") -> dict[str, object]:  # noqa: F811
    return _delete_through(db, entry_point, A)


@pytest.fixture(autouse=True)
def _locking(db, monkeypatch):  # noqa: F811
    """``_service`` of the erasure's own tests, with what ``get_tenant_service`` adds."""
    from tests.integration import test_tenant_erasure_reach as reach

    def built(arango: Any):
        service = _service(arango)
        service._lock_profile_addresses = lambda key, now: ArangoPlantIdentityRepository(arango).lock_addresses_of(
            tenant_key=key, now=now
        )
        return service

    monkeypatch.setattr(reach, "_service", built)
    return built


def _rows(db) -> dict[str, datetime]:  # noqa: F811
    return {row["_key"]: datetime.fromisoformat(row["expires_at"]) for row in db.collection(col.PLANT_ADDRESS_LOCKS)}


def _until(db, slug: str) -> datetime | None:  # noqa: F811
    return _rows(db).get(plant_address_locks._engine().mark_of(slug))


def _furnish(db) -> None:  # noqa: F811
    """Garden A: an address in use, one that still leads on, one given up 80 days ago, a deleted profile's, and the
    address of a profile the platform blocks."""
    garden = Garden(db)
    garden.call("POST", "p1", public_slug="given-up")
    garden.call("PUT", "p1", "/slug", public_slug="leads-on", old_slug_mode="invalidate")
    garden.call("PUT", "p1", "/slug", public_slug="in-use")
    garden.call("POST", "p2", public_slug="deleted-one")
    garden.call("DELETE", "p2", confirm_slug="deleted-one")
    garden.call("POST", "p3", public_slug="blocked-one")
    db.collection(col.PLANT_IDENTITIES).update_match(
        {"public_slug": "blocked-one"}, {"status": "suspended", "status_reason": "operator"}
    )
    now = datetime.now(UTC)
    db.collection(col.PLANT_IDENTITIES).update_match(
        {"public_slug": "deleted-one"}, {"deleted_at": (now - 60 * DAY).isoformat()}
    )
    (row,) = db.collection(col.PLANT_IDENTITIES).find({"public_slug": "in-use"})
    for entry in row["slug_history"]:
        if entry["slug"] == "given-up":
            entry["valid_until"] = (now + 10 * DAY).isoformat()
    db.collection(col.PLANT_IDENTITIES).update({"_key": row["_key"], "slug_history": row["slug_history"]})


HELD = ("in-use", "leads-on", "given-up", "deleted-one", "blocked-one")


def test_every_address_of_an_erased_garden_stays_taken_for_its_time(db) -> None:  # noqa: F811
    _furnish(db)
    started = datetime.now(UTC)
    assert _erase(db)["outcome"] == "completed"
    assert db.collection(col.PLANT_IDENTITIES).count() == 0
    left = {slug: _until(db, slug) - started for slug in HELD}
    days = {slug: round(time / DAY) for slug, time in left.items()}
    assert days == {"in-use": 90, "leads-on": 90, "given-up": 10, "deleted-one": 30, "blocked-one": 90}
    assert len(_rows(db)) == len(HELD)
    other = Garden(db, B)
    for slug in HELD:
        assert _error(other.call("POST", "b1", public_slug=slug)) == (409, "identity.slug_taken"), slug
    other.call("POST", "b1", public_slug="of-b")
    refused = other.call("PUT", "b1", "/slug", public_slug="in-use")
    assert _error(refused) == (409, "identity.slug_taken")
    assert db.collection(col.PLANT_IDENTITIES).find({"tenant_key": B}).next()["public_slug"] == "of-b"


def test_the_refusal_is_the_one_for_an_address_somebody_has(db) -> None:  # noqa: F811
    Garden(db).call("POST", "p1", public_slug="mona")
    other = Garden(db, B)
    somebody = other.call("POST", "b1", public_slug="mona").json()
    _erase(db)
    nobody = other.call("POST", "b1", public_slug="mona").json()
    of_the_request = ("error_id", "timestamp")
    assert {k: v for k, v in somebody.items() if k not in of_the_request} == {
        k: v for k, v in nobody.items() if k not in of_the_request
    }


def test_a_proposal_and_an_import_go_around_a_locked_address(db) -> None:  # noqa: F811
    Garden(db).call("POST", "p1", public_slug="mona")
    _erase(db)
    proposed = Garden(db, B).suggest(display_name="Mona").json()["suggestions"]
    assert len(proposed) == 3
    assert "mona" not in proposed
    assert ArangoPlantIdentityRepository(db).taken_slugs(["mona", "free"]) == {"mona"}


def test_a_row_says_nothing_about_the_garden(db, capfd) -> None:  # noqa: F811
    _furnish(db)
    profiles = [row["_key"] for row in db.collection(col.PLANT_IDENTITIES)]
    capfd.readouterr()
    _erase(db)
    rows = list(db.collection(col.PLANT_ADDRESS_LOCKS))
    assert {frozenset(row) for row in rows} == {frozenset({"_key", "_id", "_rev", "expires_at"})}
    private = (*HELD, *profiles, A, "p1", "p2", "p3", "me")
    assert not [word for word in private if word in str([{**row, "_id": None, "_rev": None} for row in rows])]
    logged = "".join(capfd.readouterr())
    assert not [word for word in (*HELD, *(row["_key"] for row in rows)) if word in logged]


def test_after_its_time_an_address_is_free_and_the_row_is_gone(db) -> None:  # noqa: F811
    Garden(db).call("POST", "p1", public_slug="mona")
    _erase(db)
    key = plant_address_locks._engine().mark_of("mona")
    now = datetime.now(UTC)
    locks = db.collection(col.PLANT_ADDRESS_LOCKS)
    locks.update({"_key": key, "expires_at": (now + timedelta(minutes=5)).isoformat()})
    assert purge_plant_identity_addresses()["locks"] == 0
    locks.update({"_key": key, "expires_at": (now - timedelta(seconds=1)).isoformat()})
    assert Garden(db, B).call("POST", "b1", public_slug="mona").status_code == 201, "before the nightly task too"
    assert purge_plant_identity_addresses()["locks"] == 1
    assert _rows(db) == {}


def test_an_erasure_that_stops_and_starts_again_moves_no_end(db, monkeypatch, _locking) -> None:  # noqa: F811
    _furnish(db)
    real = ArangoTenantErasureExecutor.run_tenant_erasure

    def stops(*_: Any, **__: Any) -> None:
        raise ConnectionError("in the middle")

    monkeypatch.setattr(ArangoTenantErasureExecutor, "run_tenant_erasure", stops)
    assert _erase(db)["outcome"] != "completed"
    first = _rows(db)
    assert len(first) == len(HELD), "before the profiles go"
    monkeypatch.setattr(ArangoTenantErasureExecutor, "run_tenant_erasure", real)
    record = TenantErasureEngine.record_key(A)
    db.collection(col.TENANT_ERASURE_RECORDS).update({"_key": record, "next_attempt_at": None, "claimed_at": None})
    _locking(db).resume_tenant_erasures(now=datetime.now(UTC) + 2 * DAY)
    assert db.collection(col.PLANT_IDENTITIES).count() == 0
    assert _rows(db) == first


@pytest.mark.parametrize("origin", ["tenant_management", "platform_admin"])
def test_both_ways_to_delete_a_garden_lock(db, origin) -> None:  # noqa: F811
    put(db, col.TENANTS, _key="platform", slug="platform", name="P", tenant_type="organization", is_platform=True)
    Garden(db).call("POST", "p1", public_slug="mona")
    assert _erase(db, origin)["outcome"] == "completed"
    assert _until(db, "mona") is not None


def test_the_account_deletion_of_a_sole_owner_locks_too(db, _locking) -> None:  # noqa: F811
    Garden(db).call("POST", "p1", public_slug="mona")
    service = _locking(db)
    assert service.erase_personal_tenant_of("me", A).outcome == "erased"
    assert db.collection(col.PLANT_IDENTITIES).count() == 0
    assert _until(db, "mona") is not None


def test_what_an_older_version_left_of_a_garden_is_locked_before_it_goes(db) -> None:  # noqa: F811
    Garden(db).call("POST", "p1", public_slug="mona")
    db.collection(col.TENANTS).delete(A)
    assert purge_plant_identity_addresses()["leftovers"] >= 1
    assert db.collection(col.PLANT_IDENTITIES).count() == 0
    assert _until(db, "mona") is not None


def test_the_application_hands_the_lock_to_the_erasure(db, monkeypatch) -> None:  # noqa: F811
    monkeypatch.setattr(dependencies, "get_db", lambda: db)
    Garden(db).call("POST", "p1", public_slug="mona")
    service = dependencies.get_tenant_service()
    assert service._lock_profile_addresses is not None
    service._lock_profile_addresses(A, datetime.now(UTC))
    assert _until(db, "mona") is not None


def test_with_another_secret_the_addresses_are_free_early_and_the_rows_still_go(db, monkeypatch) -> None:  # noqa: F811
    Garden(db).call("POST", "p1", public_slug="mona")
    _erase(db)
    monkeypatch.setattr(settings, "erasure_tombstone_salt", "another-salt-another-salt-another-salt")
    repo = ArangoPlantIdentityRepository(db)
    assert repo.taken_slugs(["mona"]) == set()
    assert repo.purge_address_locks(now=datetime.now(UTC) + 91 * DAY) == 1


def test_the_migration_creates_what_the_start_would_and_takes_it_back(db) -> None:  # noqa: F811
    db.delete_collection(col.PLANT_ADDRESS_LOCKS)
    assert migration.up(db, dry_run=True).changed == 0
    assert not db.has_collection(col.PLANT_ADDRESS_LOCKS)
    assert (migration.up(db).changed, migration.up(db).changed) == (1, 0)
    assert migration.down(db, dry_run=True).changed == 0
    assert db.has_collection(col.PLANT_ADDRESS_LOCKS)
    assert (migration.down(db).changed, migration.down(db).changed) == (1, 0)
    assert migration.up(db).changed == 1
