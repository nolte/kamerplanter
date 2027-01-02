"""REQ-055 PS-PRI-051/-052, NFR-011 R-30 (F-46) — linked accounts when a person or a garden goes, and at night."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from threading import Event
from time import monotonic
from typing import Any
from unittest.mock import MagicMock

import pytest
from structlog.testing import capture_logs

from app.common import dependencies
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango import social_connection_lifecycle
from app.data_access.arango.personal_data_repository import ArangoPersonalDataRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.domain.engines.data_export_engine import DataExportEngine
from app.tasks.retention_tasks import purge_social_connections
from tests.integration import test_personal_tenant_erasure_reach as accounts
from tests.integration import test_tenant_erasure_reach as gardens
from tests.integration.test_social_connections import NO_STEP_UP
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_world import A, B, audit, service_over
from tests.support.seed_boot import create_database
from tests.support.social_world import CLIENT_SECRET, DOMAIN, SPOILED, TOKEN, SocialWorld, person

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


# ── A document that is no connection any more ─────────────────────────


@pytest.mark.parametrize(
    "go",
    [
        pytest.param(lambda world: world.service.end_all_of_user("grower"), id="user"),
        pytest.param(lambda world: world.service.end_all_of_tenant(A), id="garden"),
        pytest.param(lambda world: ArangoPlantInstanceRepository(world.db).delete("p1"), id="plant"),
        pytest.param(
            lambda world: service_over(world.db).delete(
                "p1", confirm_slug="mona-p1", tenant_key=A, requester=person("lead"), **NO_STEP_UP
            ),
            id="profile",
        ),
        pytest.param(lambda world: _purge_without_the_profile(world), id="night"),
    ],
)
def test_one_that_cannot_be_read_loses_its_permission_and_holds_nothing_up(world, monkeypatch, go) -> None:
    log = MagicMock()
    monkeypatch.setattr(social_connection_lifecycle, "logger", log)
    broken = world.link("p1", by="grower")
    world.damage(broken.key)
    healthy = world.link("p2", by="grower")
    go(world)
    stored = world.stored(broken.key)
    assert "access_token_encrypted" not in stored
    assert (stored["status"], stored["status_reason"]) == ("revoked", "remote_revoke_failed")
    assert stored["revoked_at"]
    assert (stored.get("identity_key"), stored["former_identity_key"]) == (None, world.identities["p1"])
    revoked = [row for row in audit(world.db) if row["action"] == "connection.revoked"]
    assert broken.key in {row["subject"]["key"] for row in revoked}
    logged = str(log.mock_calls)
    assert "social_connection_unreadable" in logged
    assert "account.url" in logged
    for value in (SPOILED, TOKEN):
        assert value not in logged
    assert world.stored(healthy.key)["status"] in ("active", "revoked")


def _purge_without_the_profile(world: SocialWorld) -> None:
    world.db.collection(col.PLANT_IDENTITIES).delete(world.identities["p1"])
    assert world.service.purge(now=datetime.now(UTC))["settled"] == 1


@pytest.mark.parametrize("ending", ["end_all_of_user", "end_all_of_tenant"])
def test_the_others_end_as_well_and_their_services_are_told(world, ending: str) -> None:
    world.damage(world.link("p1", by="grower").key)
    healthy = world.link("p2", by="grower")
    getattr(world.service, ending)({"end_all_of_user": "grower", "end_all_of_tenant": A}[ending])
    assert world.stored(healthy.key)["status"] == "revoked"
    assert len(world.provider.withdrawn) == 1


def test_a_permission_an_ended_one_still_holds_goes_with_the_person(world) -> None:
    connection = world.link("p1", by="grower")
    world.set_status(connection.key, "revoked")  # as no version writes it: an ended connection has no permission
    world.service.end_all_of_user("grower")
    assert "access_token_encrypted" not in world.stored(connection.key)


def test_a_step_of_the_night_that_fails_leaves_the_others_done_and_is_reported(world, monkeypatch) -> None:
    ended = world.link("p1")
    world.client("lead")("POST", "/fake/disconnect", connection_key=ended.key)

    def fail(**_: Any) -> int:
        raise RuntimeError("no")

    monkeypatch.setattr(world.repo, "settle_leftovers", fail)
    monkeypatch.setattr(world.repo, "secrets", fail)
    with capture_logs() as logs, pytest.raises(RuntimeError, match="no"):
        world.service.purge(now=datetime.now(UTC) + timedelta(days=31))
    assert world.stored(ended.key) is None
    assert world.repo.get_app(world.app.key) is None
    assert [log["step"] for log in logs if log["event"] == "social_connections_purge_step_failed"] == [
        "settle",
        "renew",
    ]


# ── Several servers ───────────────────────────────────────────────────


def test_a_server_that_hangs_takes_no_time_from_the_others(world) -> None:
    hanging = world.link("p1", token="hangs")
    healthy = world.link("p2", app=world.register(domain="herbs.example"))
    release = Event()
    world.provider.when_asked = lambda: world.provider.withdrawn[-1].token == "hangs" and release.wait(20)
    world.revoke_seconds = 2.0
    began = monotonic()
    world.service.end_all_of_tenant(A)
    assert monotonic() - began < 10
    release.set()
    assert {withdrawn.instance for withdrawn in world.provider.withdrawn} == {DOMAIN, "herbs.example"}
    assert world.stored(hanging.key)["status_reason"] == "remote_revoke_failed"
    assert world.stored(healthy.key).get("status_reason") is None


# ── Registrations ─────────────────────────────────────────────────────


def test_a_registration_nobody_needs_is_gone_after_thirty_days(world) -> None:
    now = datetime.now(UTC)
    assert world.service.purge(now=now + timedelta(days=29))["apps"] == 0
    connection = world.link("p1")
    assert world.service.purge(now=now + timedelta(days=31))["apps"] == 0
    world.client("lead")("POST", "/fake/disconnect", connection_key=connection.key)
    assert world.service.purge(now=now + timedelta(days=32))["apps"] == 1
    assert world.repo.get_app(world.app.key) is None
    assert world.register().app_version == 1
