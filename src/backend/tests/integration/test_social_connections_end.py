"""REQ-055 PS-PRI-051/-052, NFR-011 R-30 (F-46) — linked accounts when a person or a garden goes, and at night."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.common import dependencies
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango.personal_data_repository import ArangoPersonalDataRepository
from app.domain.engines.data_export_engine import DataExportEngine
from app.tasks.retention_tasks import purge_social_connections
from tests.integration import test_personal_tenant_erasure_reach as accounts
from tests.integration import test_tenant_erasure_reach as gardens
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_world import A, B, audit
from tests.support.seed_boot import create_database
from tests.support.social_world import CLIENT_SECRET, DOMAIN, TOKEN, SocialWorld

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture(scope="module")
def database():
    name = run_database_name("social_connections_end")
    system, db = create_database(name)
    yield db
    system.delete_database(name)


@pytest.fixture
def world(database, monkeypatch) -> SocialWorld:
    monkeypatch.setattr(settings, "social_enabled", True)
    monkeypatch.setattr(settings, "erasure_tombstone_salt", "the-salt-of-the-tests-the-salt-of-the-tests")
    world = SocialWorld.lay_out(database)
    database.collection(col.TENANT_ERASURE_RECORDS).truncate()
    database.collection(col.TENANTS).update({"_key": A, "slug": A})  # the erasure's tests type the key as the slug
    monkeypatch.setattr(dependencies, "get_db", lambda: database)
    monkeypatch.setattr(dependencies, "get_social_connection_service", lambda: world.service)
    return world


def _everything(db: Any, text: str) -> list[str]:
    """Every document of these collections that still holds ``text``."""
    return [
        document["_id"]
        for name in (col.SOCIAL_CONNECTIONS, col.SOCIAL_AUDIT_EVENTS, col.PLANT_IDENTITIES)
        for document in db.collection(name).all()
        if text in str(document)
    ]


def _erase_account(world: SocialWorld, user_key: str) -> None:
    """The erasure with its real executor, and with what ``get_privacy_service`` hands in for linked accounts."""
    service = accounts._privacy_service(world.db)
    service._end_social_connections = dependencies.get_privacy_service()._end_social_connections
    asyncio.run(service.erase_account(user_key))


def test_the_erasure_of_the_person_withdraws_and_deletes_what_this_person_linked(world) -> None:
    mine, of_garden = world.link("p1", by="grower"), world.link(None, by="lead")
    _erase_account(world, "grower")
    assert [withdrawn.token for withdrawn in world.provider.withdrawn] == [TOKEN]
    assert world.stored(mine.key) is None
    assert _everything(world.db, "'grower'") == []
    assert world.stored(of_garden.key)["status"] == "active"
    assert world.db.collection(col.PLANT_IDENTITIES).has(world.identities["p1"])


def test_a_service_that_fails_does_not_hold_up_the_erasure(world) -> None:
    mine = world.link("p1", by="grower")
    world.provider.when_asked = lambda: 1 / 0
    _erase_account(world, "grower")
    assert world.stored(mine.key) is None


def test_the_erasure_of_the_garden_withdraws_and_deletes_all_its_accounts(world) -> None:
    mine = [world.link("p1"), world.link(None, by="lead")]
    other = world.link("b1", by="stranger", tenant=B)
    service = gardens._service(world.db)
    service._end_social_connections = dependencies.get_tenant_service()._end_social_connections
    original, gardens._service = gardens._service, lambda _db: service
    try:
        assert gardens._delete_through(world.db, "tenant_management", A)["outcome"] == "completed"
    finally:
        gardens._service = original
    assert len(world.provider.withdrawn) == 2
    assert [world.stored(connection.key) for connection in mine] == [None, None]
    assert world.stored(other.key)["status"] == "active"
    # The registration at the server is the operator's, and another garden uses it.
    assert world.repo.get_app(world.app.key) is not None


def test_the_answer_to_a_data_request_names_the_account_and_says_what_is_left_out(world) -> None:
    connection = world.link("p1", by="grower")
    world.link("p2", by="lead")
    (source,) = [s for s in DataExportEngine.USER_DATA_MANIFEST if s.collection == col.SOCIAL_CONNECTIONS]
    (row,) = ArangoPersonalDataRepository(world.db).collect_for_user(source, "grower", [A])
    assert (row["_key"], row["account"]["acct"], row["instance_domain"]) == (connection.key, f"mona@{DOMAIN}", DOMAIN)
    assert not [field for field in row if "token" in field or "encrypted" in field]
    for secret in (TOKEN, CLIENT_SECRET, world.stored(connection.key)["access_token_encrypted"]):
        assert secret not in str(row)
    assert "left out" in source.label
    assert source.disclosure_gap is None


def test_the_nightly_task_removes_what_ended_thirty_days_ago(world) -> None:
    ended, recent = world.link("p1"), world.link("p2")
    for connection in (ended, recent):
        world.client("lead")("POST", "/fake/disconnect", connection_key=connection.key)
    asked = len(world.provider.withdrawn)
    long_ago = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    world.db.collection(col.SOCIAL_CONNECTIONS).update({"_key": ended.key, "revoked_at": long_ago})
    done = purge_social_connections.run()
    assert done == {"settled": 0, "removed": 1, "apps": 0, "renewed": 0, "unreadable": 0}
    assert (world.stored(ended.key), world.stored(recent.key)["status"]) == (None, "revoked")
    assert len(world.provider.withdrawn) == asked
    assert [row["action"] for row in audit(world.db)].count("connection.revoked") == 2


def test_at_night_it_works_without_any_key_while_linked_accounts_are_off(world, monkeypatch) -> None:
    monkeypatch.undo()
    monkeypatch.setattr(dependencies, "get_db", lambda: world.db)
    for name in ("fernet_key", "social_fernet_key"):
        monkeypatch.setattr(settings, name, "")
    monkeypatch.setattr(settings, "social_enabled", False)
    connection = world.link("p1", by="grower")
    assert purge_social_connections.run()["unreadable"] == 2
    service = dependencies.get_social_connection_service()
    assert service.providers == []
    service.end_all_of_user("grower")
    assert world.stored(connection.key).get("access_token_encrypted") is None
