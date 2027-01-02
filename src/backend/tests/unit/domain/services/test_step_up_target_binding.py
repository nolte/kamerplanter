"""#1884 — a step-up code or re-authentication token confirms the target it was obtained for, only.

Before #1884 the digest was ``HMAC(key, "user_key:action:code")``: a token the admin
obtained to verify user A also verified user B within its five minutes, one obtained
to unlink provider X also unlinked provider Y. The verifier now binds the target of
every act on something other than the requester's own account
(:data:`TARGETED_ACTIONS`), and the factor is issued only for a target that exists and
the requester may act on (operator decision D2, :class:`StepUpTargetAuthorizer`).
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.common.enums import AdminScope, TenantRole
from app.common.exceptions import (
    DuplicateError,
    ForbiddenError,
    KamerplanterError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)
from app.data_access.external.step_up_code_store import MemoryStepUpCodeStore
from app.data_access.external.step_up_throttle import MemoryStepUpThrottleStore
from app.domain.models.auth import AuthProvider
from app.domain.models.membership import Membership
from app.domain.models.oidc_config import OidcProviderConfig
from app.domain.models.tenant import Tenant
from app.domain.models.tenant_erasure import TenantErasureRecord
from app.domain.models.user import User
from app.domain.services.step_up_service import TARGETED_ACTIONS, StepUpVerifier
from app.domain.services.step_up_targets import StepUpTargetAuthorizer, oidc_provider_target
from tests.support.step_up import AdmitEveryTarget

IP = "203.0.113.7"


def _federated(key: str = "admin-1") -> User:
    return User.model_validate({"_key": key, "email": f"{key}@example.org", "display_name": "A", "password_hash": None})


def _verifier(policy=None) -> StepUpVerifier:
    return StepUpVerifier(
        MemoryStepUpThrottleStore(),
        code_store=MemoryStepUpCodeStore(),
        reauth_store=MemoryStepUpCodeStore(),
        code_secret="s" * 32,
        target_policy=policy if policy is not None else AdmitEveryTarget(),
    )


def _verify(verifier: StepUpVerifier, user: User, *, action: str, target: str | None, code=None, token=None) -> str:
    return verifier.verify(
        user,
        action=action,  # type: ignore[arg-type]
        target=target,
        echo_ok=None,
        password=None,
        code=code,
        reauth_token=token,
        authenticated_with_api_key=False,
        client_ip=IP,
    )


# ── the binding ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("action", sorted(TARGETED_ACTIONS))
def test_a_reauth_token_for_target_a_is_refused_for_target_b_and_not_spent(action: str) -> None:
    verifier, admin = _verifier(), _federated()
    token = verifier.issue_reauth_token(admin, action=action, target="target-A")  # type: ignore[arg-type]

    with pytest.raises(UnauthorizedError):
        _verify(verifier, admin, action=action, target="target-B", token=token)

    # Not consumed by the mismatch: the act on A still goes through with it.
    assert _verify(verifier, admin, action=action, target="target-A", token=token) == "oidc_reauth"


@pytest.mark.parametrize("action", sorted(TARGETED_ACTIONS))
def test_a_mailed_code_for_target_a_is_refused_for_target_b_and_not_spent(action: str) -> None:
    verifier, admin = _verifier(), _federated()
    code, _ = verifier.issue_code(
        admin, action=action, target="target-A", authenticated_with_api_key=False, client_ip=IP
    )  # type: ignore[arg-type]

    with pytest.raises(UnauthorizedError):
        _verify(verifier, admin, action=action, target="target-B", code=code)

    assert _verify(verifier, admin, action=action, target="target-A", code=code) == "email_code"


def test_the_target_does_not_collide_with_the_separator() -> None:
    """``new:<slug>`` holds the separator; ``a:b`` + code must not equal ``a`` + ``b:code``."""
    verifier, admin = _verifier(), _federated()
    token = verifier.issue_reauth_token(admin, action="oidc_provider_change", target="new:a")

    with pytest.raises(UnauthorizedError):
        _verify(verifier, admin, action="oidc_provider_change", target="new", token=f"a:{token}")


# ── the shape: a targeted act names its target, another names none ──────────


@pytest.mark.parametrize("action", sorted(TARGETED_ACTIONS))
@pytest.mark.parametrize("target", [None, "", "   "])
def test_a_targeted_act_without_a_target_is_refused_at_issuance(action: str, target: str | None) -> None:
    verifier, admin = _verifier(), _federated()

    with pytest.raises(ValidationError):
        verifier.issue_code(admin, action=action, target=target, authenticated_with_api_key=False, client_ip=IP)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        verifier.admit_reauth(admin, action=action, target=target, authenticated_with_api_key=False, client_ip=IP)  # type: ignore[arg-type]


def test_an_act_on_the_own_account_naming_a_target_is_refused_at_issuance() -> None:
    verifier, user = _verifier(), _federated()

    with pytest.raises(ValidationError):
        verifier.issue_code(
            user, action="account_erasure", target="someone", authenticated_with_api_key=False, client_ip=IP
        )


@pytest.mark.parametrize("target", ["users/u-2", "a/b"])
def test_a_document_id_is_no_target(target: str) -> None:
    """Review O-2: a ``/`` would reach the repository as a document id of another collection (500)."""
    policy = MagicMock()
    with pytest.raises(ValidationError):
        _verifier(policy).issue_code(
            _federated(), action="admin_account_update", target=target, authenticated_with_api_key=False, client_ip=IP
        )
    policy.authorize.assert_not_called()


def test_a_too_long_target_is_refused_at_issuance() -> None:
    with pytest.raises(ValidationError):
        _verifier().issue_code(
            _federated(), action="provider_unlink", target="x" * 257, authenticated_with_api_key=False, client_ip=IP
        )


@pytest.mark.parametrize(("action", "target"), [("admin_account_update", None), ("account_erasure", "u-2")])
def test_verify_with_the_wrong_shape_is_a_programming_error(action: str, target: str | None) -> None:
    """The act's own code passes its target; the wrong shape never reaches a check."""
    with pytest.raises(ValueError, match="target"):
        _verify(_verifier(), _federated(), action=action, target=target, code="12345678")


def test_without_a_target_policy_no_factor_is_issued_for_a_targeted_act() -> None:
    verifier = StepUpVerifier(MemoryStepUpThrottleStore(), code_store=MemoryStepUpCodeStore(), code_secret="s" * 32)

    with pytest.raises(ForbiddenError):
        verifier.issue_code(
            _federated(), action="admin_account_update", target="u-2", authenticated_with_api_key=False, client_ip=IP
        )
    # An act on the own account is unaffected.
    verifier.issue_code(
        _federated(), action="account_erasure", target=None, authenticated_with_api_key=False, client_ip=IP
    )


def test_the_policy_is_asked_with_the_stripped_target_before_the_code_is_issued() -> None:
    policy = MagicMock()
    policy.authorize.side_effect = NotFoundError("User", "u-9")
    verifier = _verifier(policy)

    with pytest.raises(NotFoundError):
        verifier.issue_code(
            _federated(), action="admin_account_update", target="  u-9 ", authenticated_with_api_key=False, client_ip=IP
        )

    policy.authorize.assert_called_once()
    assert policy.authorize.call_args.kwargs == {"action": "admin_account_update", "target": "u-9"}
    assert verifier._code_store._entries == {}  # type: ignore[attr-defined]


def test_the_api_key_refusal_comes_before_the_target_is_looked_at() -> None:
    """A leaked key learns nothing about which targets exist."""
    policy = MagicMock()
    with pytest.raises(ForbiddenError):
        _verifier(policy).issue_code(
            _federated(), action="admin_account_update", target="u-9", authenticated_with_api_key=True, client_ip=IP
        )
    policy.authorize.assert_not_called()


# ── the authorizer: exists, and the requester's to act on (D2) ──────────────


class _World:
    def __init__(self, *, platform_admin: bool = True, tenant_role: TenantRole | None = None) -> None:
        self.admin = _federated("admin-1")
        users = {"admin-1": self.admin, "u-2": _federated("u-2")}
        memberships: dict[tuple[str, str], Membership] = {}
        if platform_admin:
            memberships[("admin-1", "platform")] = Membership(
                user_key="admin-1", tenant_key="platform", role=TenantRole.LEAD
            )
        if tenant_role is not None:
            memberships[("admin-1", "t-1")] = Membership(
                user_key="admin-1", tenant_key="t-1", role=tenant_role, admin_scopes=[AdminScope.MANAGEMENT]
            )
        tenants = {
            "t-1": Tenant.model_validate(
                {"_key": "t-1", "name": "G", "slug": "g", "tenant_type": "organization", "owner_user_key": "o"}
            ),
            "platform": Tenant.model_validate(
                {
                    "_key": "platform",
                    "name": "P",
                    "slug": "platform",
                    "tenant_type": "organization",
                    "owner_user_key": "o",
                    "is_platform": True,
                }
            ),
        }
        self.erasures: dict[str, TenantErasureRecord] = {}
        configs = {
            "cfg-1": OidcProviderConfig.model_validate(
                {"_key": "cfg-1", "slug": "corp", "display_name": "Corp", "issuer_url": "https://idp", "client_id": "c"}
            )
        }
        user_repo = MagicMock(**{"get_by_key.side_effect": users.get})
        # #2009 — the membership a platform admin may remove, by its key.
        by_key = {
            "m-1": Membership(_key="m-1", user_key="u-2", tenant_key="t-1", role=TenantRole.LEAD),
            # #2032 — a membership of another tenant, which the tenant administrator of t-1 does not administer.
            "m-2": Membership(_key="m-2", user_key="u-2", tenant_key="t-2", role=TenantRole.LEAD),
        }
        membership_repo = MagicMock(
            **{
                "get_by_user_and_tenant.side_effect": lambda u, t: memberships.get((u, t)),
                "get_by_key.side_effect": by_key.get,
            }
        )
        tenant_repo = MagicMock(**{"get_by_key.side_effect": tenants.get})
        erasure_repo = MagicMock(**{"get.side_effect": self.erasures.get})
        providers = MagicMock(
            **{
                "list_by_user.side_effect": lambda u: (
                    [AuthProvider(key="link-1", user_key=u, provider="google", provider_user_id="s")]
                    if u == "admin-1"
                    else []
                )
            }
        )
        oidc = MagicMock(
            **{
                "get_by_key.side_effect": configs.get,
                "get_by_slug.side_effect": lambda s: next((c for c in configs.values() if c.slug == s), None),
            }
        )
        self.policy = StepUpTargetAuthorizer(
            user_repo=user_repo,
            membership_repo=membership_repo,
            tenant_repo=tenant_repo,
            tenant_erasure_repo=erasure_repo,
            auth_provider_repo=providers,
            oidc_config_repo=oidc,
            identity_tenant={"pi-1": "t-1", "pi-2": "t-2"}.get,
        )

    def authorize(self, action: str, target: str) -> None:
        self.policy.authorize(self.admin, action=action, target=target)


@pytest.mark.parametrize(
    ("action", "target"),
    [
        ("admin_account_update", "u-2"),
        ("admin_account_erasure", "u-2"),
        ("tenant_deletion", "t-1"),
        ("provider_unlink", "link-1"),
        ("oidc_provider_change", "cfg-1"),
        ("oidc_provider_change", "new:other"),
        ("admin_tenant_update", "t-1"),
        ("admin_membership_removal", "m-1"),
        ("admin_membership_role_change", "m-1"),
        ("admin_membership_add", "t-1|u-2"),
        # #2138 — a platform admin exports any tenant and imports into a new one.
        ("tenant_export", "t-1"),
        ("tenant_import", "archive:" + "a" * 32),
    ],
)
def test_a_platform_admin_obtains_a_factor_for_an_existing_target(action: str, target: str) -> None:
    _World().authorize(action, target)


@pytest.mark.parametrize(
    ("action", "target"),
    [
        ("admin_account_update", "u-2"),
        ("admin_account_update", "u-404"),
        ("admin_account_erasure", "u-2"),
        ("oidc_provider_change", "cfg-1"),
        ("oidc_provider_change", "new:other"),
        ("tenant_deletion", "t-1"),
        ("tenant_deletion", "t-404"),
        ("admin_tenant_update", "t-1"),
        ("admin_tenant_update", "t-404"),
        ("admin_membership_removal", "m-1"),
        ("admin_membership_removal", "m-404"),
        ("admin_membership_role_change", "m-1"),
        ("admin_membership_role_change", "m-404"),
        ("admin_membership_add", "t-1|u-2"),
        ("admin_membership_add", "t-404|u-404"),
        ("tenant_export", "t-404"),
        ("tenant_import", "archive:" + "a" * 32),
    ],
)
def test_who_is_no_platform_admin_is_refused_before_existence_is_told(action: str, target: str) -> None:
    """403 for an existing and a missing target alike: the refusal is no existence oracle."""
    with pytest.raises(ForbiddenError):
        _World(platform_admin=False).authorize(action, target)


@pytest.mark.parametrize(
    ("action", "target", "error"),
    [
        ("admin_account_update", "u-404", NotFoundError),
        ("admin_account_erasure", "u-404", NotFoundError),
        ("admin_account_erasure", "admin-1", ForbiddenError),
        ("tenant_deletion", "t-404", NotFoundError),
        ("tenant_deletion", "platform", ForbiddenError),
        ("provider_unlink", "link-of-someone-else", NotFoundError),
        ("oidc_provider_change", "cfg-404", NotFoundError),
        ("oidc_provider_change", "new:corp", DuplicateError),
        ("oidc_provider_change", "new:Not A Slug", ValidationError),
        ("admin_tenant_update", "t-404", NotFoundError),
        ("admin_tenant_update", "platform", ForbiddenError),
        ("admin_membership_removal", "m-404", NotFoundError),
        ("admin_membership_role_change", "m-404", NotFoundError),
        ("admin_membership_add", "t-404|u-2", NotFoundError),
        ("admin_membership_add", "t-1|u-404", NotFoundError),
        ("admin_membership_add", "t-1", ValidationError),
        ("tenant_export", "t-404", NotFoundError),
        ("tenant_import", "garden", ValidationError),
        ("tenant_import", "new:garden", ValidationError),
        ("admin_membership_add", "t-1|", ValidationError),
        ("admin_membership_add", "|u-2", ValidationError),
        ("admin_membership_add", "t-1|u-2|extra", ValidationError),
    ],
)
def test_a_target_the_act_would_refuse_gets_no_factor(action: str, target: str, error: type[Exception]) -> None:
    with pytest.raises(error):
        _World().authorize(action, target)


@pytest.mark.parametrize(
    "content", [b"", b"PK\x03\x04 an archive", bytes(range(256)) * 64], ids=["empty", "short", "16k"]
)
def test_the_authorizer_admits_the_import_target_the_service_and_the_record_state(content: bytes) -> None:
    """SCR-003 (#3140) — one source for ``archive:<32 hex>``: what the upload verifies, the record states and the
    factor is issued for are the same string, so a mailed code for the stated target confirms the archive."""
    import hashlib
    import io
    from datetime import UTC, datetime

    from app.api.v1.tenant_exports.schemas import TenantImportResponse
    from app.domain.models.tenant_export import TenantImportRequest, import_step_up_target
    from app.domain.services.tenant_export_service import TenantImportView, upload_sha256

    digest = upload_sha256(io.BytesIO(content))
    target = import_step_up_target(digest)
    stated = TenantImportResponse.from_view(
        TenantImportView(
            request=TenantImportRequest(
                requested_by_user_key="admin-1",
                source_format="kamerplanter-tenant-export/2",
                archive_sha256=digest,
                requested_at=datetime(2026, 12, 6, 12, tzinfo=UTC),
            ),
            confirmed_until=None,
        )
    ).step_up_target

    assert digest == hashlib.sha256(content).hexdigest()
    assert stated == target == "archive:" + digest[:32]
    _World().authorize("tenant_import", target)


@pytest.mark.parametrize(
    "target",
    ["archive:", "archive:" + "a" * 31, "archive:" + "a" * 33, "archive:" + "A" * 32, "Archive:" + "a" * 32],
)
def test_the_authorizer_refuses_every_import_target_the_service_cannot_produce(target: str) -> None:
    with pytest.raises(ValidationError):
        _World().authorize("tenant_import", target)


def test_a_tenant_lead_with_management_obtains_a_factor_for_its_own_tenant() -> None:
    _World(platform_admin=False, tenant_role=TenantRole.LEAD).authorize("tenant_deletion", "t-1")


@pytest.mark.parametrize(
    ("action", "target"),
    [
        ("admin_tenant_update", "t-1"),
        ("admin_membership_removal", "m-1"),
        ("admin_membership_role_change", "m-1"),
        ("admin_membership_add", "t-1|u-2"),
    ],
)
def test_a_tenant_lead_obtains_no_factor_for_the_platform_admin_acts_on_its_tenant(action: str, target: str) -> None:
    """#2009 — deactivating a tenant and the admin removal are platform-admin acts, not tenant management."""
    with pytest.raises(ForbiddenError):
        _World(platform_admin=False, tenant_role=TenantRole.LEAD).authorize(action, target)


def test_a_grower_does_not() -> None:
    with pytest.raises(ForbiddenError):
        _World(platform_admin=False, tenant_role=TenantRole.GROWER).authorize("tenant_deletion", "t-1")


def test_an_open_erasure_of_a_removed_tenant_is_still_a_target() -> None:
    """A deletion an earlier attempt left partial is resumed by the same act."""
    world = _World()
    world.erasures["ter_t-gone"] = TenantErasureRecord(
        tenant_key="t-gone", tenant_type="organization", origin="platform_admin", status="partially_completed"
    )
    world.authorize("tenant_deletion", "t-gone")

    world.erasures["ter_t-gone"] = world.erasures["ter_t-gone"].model_copy(update={"status": "completed"})
    with pytest.raises(NotFoundError):
        world.authorize("tenant_deletion", "t-gone")


def test_the_oidc_target_of_a_creation_is_the_prefixed_slug() -> None:
    assert oidc_provider_target(None, slug="corp") == "new:corp"
    assert oidc_provider_target("cfg-1") == "cfg-1"
    with pytest.raises(ValueError):
        oidc_provider_target(None)


# ── #2032: the tenant administrator's own acts on a membership ───────────────

_TENANT_MEMBER_ACTS = ["tenant_member_removal", "tenant_member_role_change"]


@pytest.mark.parametrize("action", _TENANT_MEMBER_ACTS)
@pytest.mark.parametrize("role", [TenantRole.VIEWER, TenantRole.LEAD])
def test_the_holder_of_the_management_scope_obtains_a_factor_for_a_membership_of_its_tenant(
    action: str, role: TenantRole
) -> None:
    """Axis 2, not a rank (REQ-049): the secretary — a viewer holding management — administers members."""
    _World(platform_admin=False, tenant_role=role).authorize(action, "m-1")


@pytest.mark.parametrize("action", _TENANT_MEMBER_ACTS)
@pytest.mark.parametrize("target", [pytest.param("m-2", id="another tenant's"), pytest.param("m-404", id="unknown")])
def test_a_membership_of_another_tenant_and_an_unknown_one_are_one_answer(action: str, target: str) -> None:
    """403 for both: the tenant is read off the membership, so "not yours" is decided before "unknown"."""
    with pytest.raises(ForbiddenError):
        _World(platform_admin=False, tenant_role=TenantRole.LEAD).authorize(action, target)


@pytest.mark.parametrize("action", _TENANT_MEMBER_ACTS)
def test_without_the_management_scope_or_a_membership_there_is_no_factor(action: str) -> None:
    world = _World(platform_admin=False, tenant_role=TenantRole.LEAD)
    world.policy._memberships.get_by_user_and_tenant.side_effect = lambda u, t: (  # noqa: SLF001
        Membership(user_key=u, tenant_key=t, role=TenantRole.LEAD, admin_scopes=[AdminScope.TECHNICAL])
    )
    with pytest.raises(ForbiddenError):
        world.authorize(action, "m-1")

    outsider = _World(platform_admin=False)  # no membership in t-1 at all
    with pytest.raises(ForbiddenError):
        outsider.authorize(action, "m-1")
    # A platform admin who is no member of the tenant acts through the platform routes, not these.
    with pytest.raises(ForbiddenError):
        _World(platform_admin=True).authorize(action, "m-1")


@pytest.mark.parametrize("eligible", [True, False])
def test_a_light_mode_takeover_factor_is_issued_only_to_an_account_that_may_decide(eligible: bool) -> None:
    """#1855 R2 review — no code is mailed to an account the decision would refuse anyway."""
    world = _World()
    tenants = {
        "system-tenant": Tenant.model_validate(
            {"_key": "system-tenant", "name": "G", "slug": "g", "owner_user_key": "system-user"}
        )
    }
    world.policy._tenants = MagicMock(**{"get_by_key.side_effect": tenants.get})
    asked: list[str | None] = []

    def decide(requester: User) -> bool:
        asked.append(requester.key)
        return eligible

    world.policy._takeover_eligibility = decide

    if eligible:
        world.authorize("light_mode_takeover", "system-tenant")
    else:
        with pytest.raises(ForbiddenError):
            world.authorize("light_mode_takeover", "system-tenant")
    assert asked == ["admin-1"]
    with pytest.raises(NotFoundError):  # another target is never the light-mode garden
        world.authorize("light_mode_takeover", "t-1")


# ── F-39: the profile of a plant ─────────────────────────────────────────────


def _member(world: _World, role: TenantRole, *, is_active: bool = True) -> None:
    membership = Membership(_key="m-9", user_key="admin-1", tenant_key="t-1", role=role, is_active=is_active)
    world.policy._memberships.get_by_user_and_tenant.side_effect = lambda u, t: membership if t == "t-1" else None


def test_a_lead_obtains_a_factor_for_a_profile_of_its_garden() -> None:
    world = _World()
    _member(world, TenantRole.LEAD)
    world.authorize("plant_identity_deletion", "pi-1")


@pytest.mark.parametrize("target", ["pi-2", "pi-404"])
def test_a_profile_of_another_garden_and_an_unknown_one_are_one_answer(target: str) -> None:
    world = _World()
    _member(world, TenantRole.LEAD)
    with pytest.raises(NotFoundError, match="PlantIdentity"):
        world.authorize("plant_identity_deletion", target)


def test_a_grower_and_a_former_lead_obtain_no_factor_for_a_profile() -> None:
    world = _World()
    _member(world, TenantRole.GROWER)
    with pytest.raises(ForbiddenError):
        world.authorize("plant_identity_deletion", "pi-1")
    _member(world, TenantRole.LEAD, is_active=False)
    with pytest.raises(NotFoundError):
        world.authorize("plant_identity_deletion", "pi-1")


# ── F-46: a linked account ───────────────────────────────────────────────────


def _garden_account(world: _World, tenant_key: str | None = "t-1") -> None:
    world.policy._garden_account_tenant = lambda key: tenant_key if key == "c-1" else None


@pytest.mark.parametrize(
    ("action", "target"), [("social_connection_create", "t-1"), ("social_connection_disconnect", "c-1")]
)
def test_only_a_lead_obtains_a_factor_for_an_account_of_the_garden(action: str, target: str) -> None:
    world = _World()
    _garden_account(world)
    _member(world, TenantRole.LEAD)
    world.authorize(action, target)
    _member(world, TenantRole.GROWER)
    with pytest.raises(ForbiddenError):
        world.authorize(action, target)
    _member(world, TenantRole.LEAD, is_active=False)
    with pytest.raises(KamerplanterError) as refused:
        world.authorize(action, target)
    assert refused.value.status_code == 404


@pytest.mark.parametrize(
    ("action", "target"),
    [
        ("social_connection_create", "t-2"),
        ("social_connection_disconnect", "c-1"),
        ("social_connection_disconnect", "c-9"),
    ],
)
def test_another_garden_or_its_account_obtains_no_factor_and_says_so_of_nothing(action: str, target: str) -> None:
    world = _World()
    _garden_account(world, "t-2")
    _member(world, TenantRole.LEAD)
    with pytest.raises(KamerplanterError) as refused:
        world.authorize(action, target)
    assert refused.value.status_code == 404
