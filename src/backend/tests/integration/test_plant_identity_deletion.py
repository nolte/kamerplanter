"""REQ-055 §9.5, PS-SEC-014 (F-39) — who can delete a profile, with what, and what a deletion leaves behind."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from app.common.enums import TenantRole
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.data_access.external.step_up_code_store import MemoryStepUpCodeStore
from app.data_access.external.step_up_throttle import MemoryStepUpThrottleStore
from app.domain.engines.login_throttle_engine import LoginThrottleEngine
from app.domain.engines.password_engine import PasswordEngine
from app.domain.engines.token_engine import TokenEngine
from app.domain.services.auth_service import AuthService
from app.domain.services.step_up_service import StepUpVerifier
from app.domain.services.step_up_targets import StepUpTargetAuthorizer
from tests.integration.test_plant_identity_api import Garden, _error, database, db  # noqa: F401 - two are fixtures
from tests.support.plant_identity_world import ME, A, profile_of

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
