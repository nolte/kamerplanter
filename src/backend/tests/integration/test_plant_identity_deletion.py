"""REQ-055 §9.5, PS-SEC-014 (F-39) — who can delete a profile, with what, and what a deletion leaves behind."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common import dependencies
from app.common.enums import TenantRole
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.external.step_up_code_store import MemoryStepUpCodeStore
from app.data_access.external.step_up_throttle import MemoryStepUpThrottleStore
from app.domain.engines.login_throttle_engine import LoginThrottleEngine
from app.domain.engines.password_engine import PasswordEngine
from app.domain.engines.token_engine import TokenEngine
from app.domain.models.plant_identity import PlantIdentity
from app.domain.services.auth_service import AuthService
from app.domain.services.step_up_service import StepUpVerifier
from app.domain.services.step_up_targets import StepUpTargetAuthorizer
from tests.integration.test_plant_identity_api import (  # noqa: F401 - two are fixtures
    PERSON,
    Garden,
    _error,
    database,
    db,
)
from tests.support.plant_identity_world import ME, A, B, audit, profile_of

pytestmark = pytest.mark.usefixtures("arango_db")

WITHOUT_PASSWORD = ME.model_copy(update={"password_hash": None})


def _verifier(db, role: TenantRole = TenantRole.LEAD) -> StepUpVerifier:  # noqa: F811
    """The real verifier and the real rule for who gets a factor; only accounts and memberships are doubles."""
    memberships = MagicMock()
    memberships.get_by_user_and_tenant.side_effect = lambda user, tenant: (
        SimpleNamespace(is_active=True, role=role) if (user, tenant) == ("me", A) else None
    )
    policy = StepUpTargetAuthorizer(
        user_repo=MagicMock(),
        membership_repo=memberships,
        tenant_repo=MagicMock(),
        tenant_erasure_repo=None,
        auth_provider_repo=MagicMock(),
        oidc_config_repo=MagicMock(),
        identity_tenant=ArangoPlantIdentityRepository(db).tenant_of,
    )
    return StepUpVerifier(
        MemoryStepUpThrottleStore(),
        PasswordEngine(),
        code_store=MemoryStepUpCodeStore(),
        code_secret="s" * 32,
        target_policy=policy,
    )


def _accounts(verifier: StepUpVerifier, mail: MagicMock) -> AuthService:
    users = MagicMock()
    users.get_or_raise.return_value = WITHOUT_PASSWORD
    return AuthService(
        user_repo=users,
        auth_provider_repo=MagicMock(),
        refresh_token_repo=MagicMock(),
        password_engine=PasswordEngine(),
        token_engine=TokenEngine("s" * 40, "HS256"),
        throttle_engine=LoginThrottleEngine(),
        email_service=mail,
        frontend_url="http://localhost:5173",
        access_token_expire_minutes=15,
        refresh_token_expire_days=30,
        session_token_expire_hours=24,
        step_up_verifier=verifier,
    )


def test_a_lead_without_a_password_deletes_with_a_mailed_code(db) -> None:  # noqa: F811
    verifier, mail = _verifier(db), MagicMock()
    garden = Garden(db, user=WITHOUT_PASSWORD, step_up=verifier)
    profile = garden.call("POST", "p1", public_slug="mona").json()
    _accounts(verifier, mail).send_step_up_code(
        "me",
        action="plant_identity_deletion",
        target=profile["key"],
        authenticated_with_api_key=False,
        client_ip=None,
    )
    sent = mail.send_step_up_code_email.call_args.kwargs
    assert "profile" in sent["purpose"]
    assert garden.call("DELETE", "p1", confirm_slug="mona", step_up_code="00000000").status_code == 401
    assert profile_of(db, "p1") is not None
    assert garden.call("DELETE", "p1", confirm_slug="mona", step_up_code=sent["code"]).status_code == 204
    assert _error(garden.call("GET", "p1")) == (404, "identity.not_found")


# ── The operator's block outlasts a deletion (operator decision 2027-01-01) ───


def _block(db, plant: str = "p1") -> None:  # noqa: F811
    """What F-42 will do."""
    db.collection(col.PLANT_IDENTITIES).update_match(
        {"plant_instance_key": plant}, {"status": "suspended", "status_reason": "operator"}
    )


def _left(db, plant: str = "p1") -> list[dict[str, Any]]:  # noqa: F811
    """What deleted profiles of the plant left, oldest first."""
    found = db.collection(col.PLANT_IDENTITIES).find({"former_plant_instance_key": plant})
    return sorted(found, key=lambda row: row["deleted_at"])


def test_deleting_a_blocked_profile_removes_what_it_said_and_keeps_the_block(db) -> None:  # noqa: F811
    garden = Garden(db)
    garden.call("POST", "p1", public_slug="mona", bio="Hallo", links=[{"label": "x", "url": "https://example.org"}])
    _block(db)
    assert garden.call("DELETE", "p1", confirm_slug="mona").status_code == 204
    (marker,) = _left(db)
    assert {name for name in marker if not name.startswith("_")} == {
        "tenant_key",
        "former_plant_instance_key",
        "public_slug",
        "held_slugs",
        "status",
        "status_reason",
        "deleted_at",
        "updated_at",
    }
    assert (marker["status"], marker["status_reason"]) == ("deleted", "operator")
    assert garden.list().json() == []


def test_a_new_profile_of_a_blocked_plant_is_blocked_however_often_it_is_deleted(db) -> None:  # noqa: F811
    garden = Garden(db)
    garden.call("POST", "p1", public_slug="mona")
    _block(db)
    for round_ in range(3):
        slug = garden.call("GET", "p1").json()["public_slug"]
        assert garden.call("DELETE", "p1", confirm_slug=slug).status_code == 204
        created = garden.call("POST", "p1", public_slug=f"again-{round_}")
        assert created.status_code == 201
        assert (created.json()["status"], created.json()["status_reason"]) == ("suspended", "operator")
        assert _error(garden.call("POST", "p1", "/status", status="active")) == (422, "identity.invalid_transition")
        # One bearer of the block at a time: F-42 lifts it at one place.
        assert not any("status_reason" in row for row in _left(db))
    assert audit(db)[-1]["details"] == {"to_status": "suspended", "reason": "operator"}
    assert garden.call("POST", "p2").json()["status"] == "active"


def test_the_block_outlasts_the_address(db) -> None:  # noqa: F811
    garden = Garden(db)
    repo, now = ArangoPlantIdentityRepository(db), datetime.now(UTC)
    for plant in ("p1", "p2"):
        garden.call("POST", plant, public_slug=f"{plant}-old")
        garden.call("PUT", plant, "/slug", public_slug=plant * 2)
        _block(db, plant)
        garden.call("DELETE", plant, confirm_slug=plant * 2)
    repo.purge_addresses(now=now + timedelta(days=89))
    assert repo.taken_slugs(["p1p1", "p2p2"]) == {"p1p1", "p2p2"}
    repo.purge_addresses(now=now + timedelta(days=91))
    assert repo.taken_slugs(["p1p1"]) == {"p1p1"}, "an older address still redirected: the tombstone waits for it"
    for days in (366, 367, 400):
        repo.purge_addresses(now=now + timedelta(days=days))
    for plant in ("p1", "p2"):
        (marker,) = _left(db, plant)
        assert (marker["status_reason"], marker["held_slugs"], marker.get("public_slug")) == ("operator", [], None)
        assert PlantIdentity.model_validate(marker).held_slugs == []
    assert repo.taken_slugs(["p1p1", "p1-old"]) == set()
    assert garden.call("POST", "p1").json()["status"] == "suspended"
    repo.purge_addresses(now=now + timedelta(days=401))
    assert _left(db, "p1") == []


def test_the_block_ends_with_the_plant(db) -> None:  # noqa: F811
    garden = Garden(db)
    for plant in ("p1", "p2"):
        garden.call("POST", plant, public_slug=f"{plant}-x")
        _block(db, plant)
    garden.call("DELETE", "p1", confirm_slug="p1-x")
    for plant in ("p1", "p2"):  # the marker of a deleted profile, and a profile that is still blocked
        ArangoPlantInstanceRepository(db).delete(plant)
        (left,) = _left(db, plant)
        assert "status_reason" not in left
        assert left["public_slug"] == f"{plant}-x"
    ArangoPlantIdentityRepository(db).purge_addresses(now=datetime.now(UTC) + timedelta(days=91))
    assert db.collection(col.PLANT_IDENTITIES).count() == 0


def test_a_blocked_profile_keeps_its_address_and_gets_no_higher_level(db) -> None:  # noqa: F811
    garden = Garden(db, public=True)
    garden.call("POST", "p1", public_slug="mona", bio="Hallo")
    garden.call("PUT", "p1", "/visibility", visibility="unlisted")
    _block(db)
    for part, body in (("/slug", {"public_slug": "other"}), ("/visibility", {"visibility": "public"})):
        assert _error(garden.call("PUT", "p1", part, **body)) == (422, "identity.invalid_transition")
    assert garden.call("PATCH", "p1", bio=None, display_name="Lisa").json()["bio"] is None
    lowered = garden.call("PUT", "p1", "/visibility", visibility="internal")
    assert (lowered.status_code, lowered.json()["visibility"]) == (200, "internal")
    assert _error(garden.call("PUT", "p1", "/visibility", visibility="unlisted")) == (
        422,
        "identity.invalid_transition",
    )
    assert profile_of(db, "p1")["public_slug"] == "mona"


# ── Without a sign-in there is none to confirm (operator decision 2027-01-01) ─


@pytest.fixture
def wired(db, monkeypatch):  # noqa: F811
    """The service as the application builds it, in a given mode, before any start of the API."""
    db.collection(col.SYSTEM_META).truncate()

    def in_mode(mode: str, **values: Any):
        for name, value in {"kamerplanter_mode": mode, **values}.items():
            monkeypatch.setattr(settings, name, value)
        monkeypatch.setattr(dependencies, "get_db", lambda: db)
        monkeypatch.setattr(dependencies, "get_step_up_verifier", lambda: _verifier(db))
        return dependencies.get_plant_identity_service()

    return in_mode


def test_in_light_mode_the_typed_address_is_enough(db, wired) -> None:  # noqa: F811
    garden = Garden(db, user=WITHOUT_PASSWORD, built=wired("light"))
    garden.call("POST", "p1", public_slug="mona")
    assert _error(garden.call("DELETE", "p1", confirm_slug="lisa")) == (422, "identity.confirm_slug_mismatch")
    assert garden.call("DELETE", "p1").status_code == 422
    assert profile_of(db, "p1") is not None
    assert garden.call("DELETE", "p1", confirm_slug="mona").status_code == 204


@pytest.mark.parametrize(
    ("user", "api_key", "status"),
    [(PERSON, False, 401), (WITHOUT_PASSWORD, False, 401), (PERSON, True, 403), (WITHOUT_PASSWORD, True, 403)],
    ids=["password", "no password", "API key", "API key, no password"],
)
def test_with_sign_in_the_typed_address_is_never_enough(db, wired, user, api_key, status) -> None:  # noqa: F811
    garden = Garden(db, user=user, api_key=api_key, built=wired("full"))
    garden.call("POST", "p1", public_slug="mona")
    for claim in ({}, {"X-Kamerplanter-Mode": "light"}):
        refused = garden.call("DELETE", "p1", headers=claim, confirm_slug="mona")
        assert refused.status_code == status
    assert garden.call("DELETE", "p1", confirm_slug="mona", mode="light").status_code == 422
    assert profile_of(db, "p1") is not None


@pytest.mark.parametrize("mode", ["full", "light"])
@pytest.mark.parametrize("level", ["unlisted", "public"])
def test_no_setting_opens_a_level_before_a_start_recorded_it(db, wired, mode, level) -> None:  # noqa: F811
    garden = Garden(db, built=wired(mode, social_public_profiles_enabled=True))
    garden.call("POST", "p1")
    refused = garden.call("PUT", "p1", "/visibility", visibility=level)
    assert _error(refused) == (422, "identity.public_profiles_disabled")
    assert profile_of(db, "p1")["visibility"] == "internal"
    dependencies.get_public_profile_switch().record_start()
    opened = Garden(db, built=wired(mode, social_public_profiles_enabled=True))
    assert opened.call("PUT", "p1", "/visibility", visibility=level).json()["effective_visibility"] == level


# ── Addresses are not collected by deleting ───────────────────────────────────


def test_deleting_and_starting_anew_does_not_collect_addresses(db, monkeypatch) -> None:  # noqa: F811
    monkeypatch.setattr(settings, "social_max_identities_per_tenant", 3)
    garden = Garden(db)
    garden.call("POST", "p2")
    assert garden.call("POST", "p1", public_slug="one").status_code == 201
    assert garden.call("DELETE", "p1", confirm_slug="one").status_code == 204
    garden.call("POST", "p1", public_slug="three")
    garden.call("PUT", "p1", "/slug", public_slug="four")
    garden.call("DELETE", "p1", confirm_slug="four")  # two deleted profiles, three addresses
    refused = garden.call("POST", "p1", public_slug="five")
    assert _error(refused) == (422, "PLANT_IDENTITY_ADDRESS_LIMIT_REACHED")
    assert ArangoPlantIdentityRepository(db).taken_slugs(["five"]) == set()
    assert garden.call("PATCH", "p2", bio="x").status_code == 200
    assert Garden(db, B).call("POST", "b1").status_code == 201
    ArangoPlantIdentityRepository(db).purge_addresses(now=datetime.now(UTC) + timedelta(days=91))
    assert garden.call("POST", "p1", public_slug="five").status_code == 201


def test_a_proposed_address_counts_like_a_question(db, monkeypatch) -> None:  # noqa: F811
    """``mona-2`` says that somebody has ``mona``."""
    monkeypatch.setattr(settings, "rate_limit_identity_slug_taken", "2/hour")
    garden = Garden(db)
    assert [garden.call("POST", plant).status_code for plant in ("p1", "p2", "p3")] == [201, 201, 429]
    assert garden.call("POST", "p3", public_slug="free-one").status_code == 429
