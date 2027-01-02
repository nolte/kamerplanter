"""F-42 — the platform admin blocks a single profile and lifts the block (REQ-055 §9.5, PS-PI-017, PS-SEC-012)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.common import dependencies
from app.common.auth import get_authenticated_with_api_key, get_current_user, get_is_platform_admin
from app.common.exceptions import NotFoundError
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.external.step_up_code_store import MemoryStepUpCodeStore
from app.data_access.external.step_up_throttle import MemoryStepUpThrottleStore
from app.domain.engines.password_engine import PasswordEngine
from app.domain.services.step_up_service import StepUpVerifier
from app.domain.services.step_up_targets import StepUpTargetAuthorizer
from app.main import app
from tests.integration.test_plant_identity_api import _error, database, db  # noqa: F401 - two are fixtures
from tests.support.plant_identity_http import PASSWORD, PERSON, Garden
from tests.support.plant_identity_public import DATA, PAGE, visitor, whole
from tests.support.plant_identity_world import A, audit, profile_of

pytestmark = pytest.mark.usefixtures("arango_db")

ADMIN = PERSON.model_copy(update={"key": "operator"})
URL = "/api/v1/admin/plant-profiles"


def _verifier(db) -> StepUpVerifier:  # noqa: F811
    memberships = MagicMock()
    memberships.get_by_user_and_tenant.side_effect = lambda user, tenant: (
        SimpleNamespace(is_active=True, role="lead") if user == "operator" else None
    )
    policy = StepUpTargetAuthorizer(
        user_repo=MagicMock(),
        membership_repo=memberships,
        tenant_repo=MagicMock(),
        tenant_erasure_repo=None,
        auth_provider_repo=MagicMock(),
        oidc_config_repo=MagicMock(),
        identity_exists=ArangoPlantIdentityRepository(db).exists,
    )
    return StepUpVerifier(
        MemoryStepUpThrottleStore(),
        PasswordEngine(),
        code_store=MemoryStepUpCodeStore(),
        code_secret="s" * 32,
        target_policy=policy,
    )


class Operator:
    def __init__(self, db, *, admin: bool = True, api_key: bool = False) -> None:  # noqa: F811
        app.dependency_overrides[get_current_user] = lambda: ADMIN
        app.dependency_overrides[get_is_platform_admin] = lambda: admin
        app.dependency_overrides[get_authenticated_with_api_key] = lambda: api_key
        self._http = TestClient(app, raise_server_exceptions=False)

    def act(self, key: str, what: str, reason: str, **step_up: Any):
        body = {"reason": reason, "current_password": PASSWORD, **step_up}
        return self._http.post(f"{URL}/{key}/{what}", json={k: v for k, v in body.items() if v is not None})

    def list(self, **params: Any):
        return self._http.get(URL, params=params)


@pytest.fixture
def operator(db, monkeypatch):  # noqa: F811
    verifier = _verifier(db)
    monkeypatch.setattr(dependencies, "get_db", lambda: db)
    monkeypatch.setattr(dependencies, "get_step_up_verifier", lambda: verifier)
    db.collection(col.SECURITY_AUDIT_LOG).truncate()
    yield Operator(db)
    app.dependency_overrides.clear()


@pytest.fixture
def garden(db) -> Garden:  # noqa: F811
    garden = Garden(db, public=True)
    garden.call("POST", "p1", public_slug="mona", bio="Hallo")
    garden.call("PUT", "p1", "/visibility", visibility="public")
    return garden


def test_a_block_ends_the_page_and_a_release_brings_back_what_the_garden_chose(db, operator, garden) -> None:  # noqa: F811
    key, epoch = profile_of(db, "p1")["_key"], profile_of(db, "p1")["publication_epoch"]
    blocked = operator.act(key, "block", "spam")
    assert blocked.status_code == 200, blocked.text
    assert (blocked.json()["status"], blocked.json()["is_blocked"]) == ("suspended", True)
    no = whole(visitor(db).get(f"{DATA}nobody"))
    assert whole(visitor(db).get(f"{DATA}mona")) == no
    stored = profile_of(db, "p1")
    assert (stored["visibility"], stored["status_reason"]) == ("public", "operator")
    assert stored["publication_epoch"] > epoch, "the addresses of its pictures end"
    assert garden.call("GET", "p1").json()["effective_visibility"] == "internal"
    assert garden.call("POST", "p1", "/status", status="active").status_code == 422
    assert operator.act(key, "release", "mistake").json()["status"] == "active"
    assert visitor(db).get(f"{PAGE}mona").status_code == 200


def test_both_acts_are_written_down_twice(db, operator, garden) -> None:  # noqa: F811
    key = profile_of(db, "p1")["_key"]
    operator.act(key, "block", "harassment")
    operator.act(key, "release", "resolved")
    told = [row for row in audit(db) if row["action"] == "operator.suspend"]
    assert [(row["actor"]["kind"], row["details"]["operator_reason"]) for row in told] == [
        ("operator", "harassment"),
        ("operator", "resolved"),
    ]
    logged = sorted(db.collection(col.SECURITY_AUDIT_LOG), key=lambda row: row["created_at"])
    assert [(r["action"], r["reason"], r["plant_identity_key"], r["tenant_key"], r["via"]) for r in logged] == [
        ("plant_profile_blocked", "harassment", key, A, "platform_admin"),
        ("plant_profile_released", "resolved", key, A, "platform_admin"),
    ]
    assert {row["actor_user_key"] for row in logged} == {"operator"}


@pytest.mark.parametrize("what", ["block", "release"])
def test_nobody_acts_without_the_right_and_a_confirmation(db, operator, garden, what) -> None:  # noqa: F811
    key = profile_of(db, "p1")["_key"]
    reason = {"block": "spam", "release": "mistake"}[what]
    before = profile_of(db, "p1")
    assert operator.act(key, what, reason, current_password="wrong").status_code == 401
    assert operator.act(key, what, reason, current_password=None).status_code == 401
    assert operator.act(key, what, "because").status_code == 422
    assert operator.act(key, what, reason, comment="mona is bad").status_code == 422
    assert Operator(db, api_key=True).act(key, what, reason).status_code == 403
    nobody = Operator(db, admin=False)
    assert (nobody.act(key, what, reason).status_code, nobody.list().status_code) == (403, 403)
    assert profile_of(db, "p1") == before
    assert db.collection(col.SECURITY_AUDIT_LOG).count() == 0


def test_a_confirmation_for_one_profile_opens_no_other(db, operator, garden) -> None:  # noqa: F811
    verifier = dependencies.get_step_up_verifier()
    without = ADMIN.model_copy(update={"password_hash": None})
    garden.call("POST", "p2", public_slug="lisa")
    first, second = profile_of(db, "p1")["_key"], profile_of(db, "p2")["_key"]
    factor = {"authenticated_with_api_key": False, "client_ip": None}
    code, *_ = verifier.issue_code(without, action="plant_identity_moderation", target=first, **factor)
    app.dependency_overrides[get_current_user] = lambda: without
    used = {"current_password": None, "step_up_code": code}
    assert operator.act(second, "block", "spam", **used).status_code == 401
    assert operator.act(first, "block", "spam", **used).status_code == 200
    with pytest.raises(NotFoundError):
        verifier.issue_code(without, action="plant_identity_moderation", target="nobody", **factor)


def test_in_light_mode_nobody_signs_in_to_confirm(db, operator, garden, monkeypatch) -> None:  # noqa: F811
    monkeypatch.setattr(settings, "kamerplanter_mode", "light")
    key = profile_of(db, "p1")["_key"]
    assert operator.act(key, "block", "other", current_password=None).status_code == 200


def test_steps_that_do_not_exist(db, operator, garden) -> None:  # noqa: F811
    key = profile_of(db, "p1")["_key"]
    assert _error(operator.act(key, "release", "mistake")) == (422, "identity.invalid_transition")
    operator.act(key, "block", "spam")
    assert _error(operator.act(key, "block", "spam")) == (422, "identity.invalid_transition")
    assert operator.act("nobody", "block", "spam").status_code == 404


@pytest.mark.parametrize("before", ["active", "paused", "archived"])
def test_a_release_returns_to_the_state_before_the_block(db, operator, garden, before) -> None:  # noqa: F811
    """A block says nothing about what the garden wanted: a paused profile does not start again by it."""
    key = profile_of(db, "p1")["_key"]
    if before != "active":
        assert garden.call("POST", "p1", "/status", status=before).status_code == 200
    operator.act(key, "block", "spam")
    assert operator.act(key, "release", "mistake").json()["status"] == before
    stored = profile_of(db, "p1")
    assert stored.get("status_reason") == (None if before == "active" else "user")
    assert "status_before_block" not in stored
    assert [row["details"]["to_status"] for row in audit(db) if row["action"] == "operator.suspend"] == [
        "suspended",
        before,
    ]


@pytest.mark.parametrize("what", ["block", "release"])
def test_an_act_that_cannot_be_written_down_does_not_happen(db, operator, garden, what) -> None:  # noqa: F811
    key = profile_of(db, "p1")["_key"]
    if what == "release":
        operator.act(key, "block", "spam")
    before = (profile_of(db, "p1"), audit(db))
    db.delete_collection(col.SECURITY_AUDIT_LOG)
    try:
        refused = operator.act(key, what, {"block": "spam", "release": "mistake"}[what])
    finally:
        db.create_collection(col.SECURITY_AUDIT_LOG)
    assert refused.status_code == 500
    assert (profile_of(db, "p1"), audit(db)) == before


def test_the_operator_finds_an_address_whatever_its_case(db, operator, garden) -> None:  # noqa: F811
    assert [row["public_slug"] for row in operator.list(address=" MoNa ").json()] == ["mona"]


def test_a_released_profile_whose_plant_left_goes_to_the_archive(db, operator, garden) -> None:  # noqa: F811
    key = profile_of(db, "p1")["_key"]
    operator.act(key, "block", "spam")
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "removed_on": "2026-12-01"})
    assert operator.act(key, "release", "resolved").json()["status"] == "archived"


def test_the_block_of_a_deleted_profile_is_found_and_lifted(db, operator, garden) -> None:  # noqa: F811
    key = profile_of(db, "p1")["_key"]
    operator.act(key, "block", "spam")
    assert garden.call("DELETE", "p1", confirm_slug="mona").status_code == 204
    (row,) = operator.list().json()
    assert (row["key"], row["public_slug"], row["is_blocked"], row["is_deleted"]) == (key, "mona", True, True)
    assert operator.list(address="mona").json() == [row]
    lifted = operator.act(key, "release", "resolved").json()
    assert (lifted["status"], lifted["is_blocked"], lifted["is_deleted"]) == ("deleted", False, True)
    assert operator.list().json() == []
    assert _error(operator.list(address="mona")) == (404, "identity.not_found")
    assert garden.call("POST", "p1").json()["status"] == "active"
    ArangoPlantIdentityRepository(db).purge_addresses(now=datetime.now(UTC) + timedelta(days=91))
    assert not db.collection(col.PLANT_IDENTITIES).has(key), "nothing keeps it after its address is free"


def test_a_block_that_has_no_address_any_more_can_still_be_lifted(db, operator, garden) -> None:  # noqa: F811
    key = profile_of(db, "p1")["_key"]
    operator.act(key, "block", "spam")
    garden.call("DELETE", "p1", confirm_slug="mona")
    repo = ArangoPlantIdentityRepository(db)
    repo.purge_addresses(now=datetime.now(UTC) + timedelta(days=91))
    (row,) = operator.list().json()
    assert (row["key"], row["public_slug"]) == (key, None)
    assert operator.act(key, "release", "resolved").status_code == 200
    repo.purge_addresses(now=datetime.now(UTC) + timedelta(days=91))
    assert not db.collection(col.PLANT_IDENTITIES).has(key)


def test_what_the_operator_sees_names_no_garden_and_no_text(db, operator, garden) -> None:  # noqa: F811
    found = operator.list(address="mona")
    assert found.json()[0]["is_blocked"] is False
    assert set(found.json()[0]) == {"key", "public_slug", "status", "is_blocked", "is_deleted", "updated_at"}
    assert not any(word in found.text for word in (A, "Hallo", "p1"))


def test_the_plant_of_a_blocked_profile_can_still_leave(db, operator, garden) -> None:  # noqa: F811
    operator.act(profile_of(db, "p1")["_key"], "block", "spam")
    ArangoPlantInstanceRepository(db).delete("p1")
    assert operator.list().json() == []
