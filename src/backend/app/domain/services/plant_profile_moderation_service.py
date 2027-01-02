"""The platform admin blocks a single plant profile, or lifts the block (REQ-055 §9.5, PS-PI-017, PS-SEC-012; F-42).

Nothing else: the operator deletes no profile and changes no text of a garden. What is shown here of a profile is what
the operator needs to act on a report, and no text of it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import structlog

from app.common.enums import (
    IdentityStatus,
    ProfileBlockReason,
    ProfileReleaseReason,
    SecurityAuditAction,
)
from app.common.exceptions import IdentityMissingError
from app.common.log_privacy import log_tenant
from app.common.types import PlantIdentityKey
from app.domain.engines.plant_identity_engine import PlantIdentityEngine
from app.domain.interfaces.plant_identity_repository import IPlantIdentityRepository
from app.domain.models.plant_identity import IdentityChange, PlantIdentity
from app.domain.models.security_audit import SecurityAuditEntry
from app.domain.models.user import User
from app.domain.services.security_audit_service import SecurityAuditService
from app.domain.services.step_up_service import StepUpVerifier

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ModerationRequest:
    """Who acts, and how they confirm it."""

    requester: User
    password: str | None
    code: str | None
    reauth_token: str | None
    authenticated_with_api_key: bool
    client_ip: str | None


class PlantProfileModerationService:
    def __init__(
        self,
        repo: IPlantIdentityRepository,
        step_up_verifier: StepUpVerifier,
        security_audit: SecurityAuditService,
        *,
        sign_in_required: bool,
    ) -> None:
        self._repo = repo
        self._step_up_verifier = step_up_verifier
        self._security_audit = security_audit
        self._sign_in_required = sign_in_required

    def find(self, address: str) -> PlantIdentity:
        """The profile at an address, also one that nobody can see, and what is left of a blocked and deleted one.

        Raises:
            IdentityMissingError: there is nothing at this address that could be blocked or released.
        """
        identity = self._repo.find_by_address(address.strip().lower())
        if identity is None or (
            identity.status == IdentityStatus.DELETED and not PlantIdentityEngine.is_block_marker(identity)
        ):
            raise IdentityMissingError
        return identity

    def list_blocked(self, *, offset: int, limit: int) -> list[PlantIdentity]:
        return self._repo.list_blocked(offset=offset, limit=limit)

    def block(
        self, identity_key: PlantIdentityKey, reason: ProfileBlockReason, request: ModerationRequest
    ) -> PlantIdentity:
        """Nobody outside the garden sees the profile any more, nor its pictures. Its chosen level stays stored."""
        return self._act(
            identity_key,
            lambda identity, _has_left: PlantIdentityEngine.block(identity, reason),
            SecurityAuditAction.PLANT_PROFILE_BLOCKED,
            request,
        )

    def release(
        self, identity_key: PlantIdentityKey, reason: ProfileReleaseReason, request: ModerationRequest
    ) -> PlantIdentity:
        """Lift the block, at the profile or at what is left of a deleted one."""
        return self._act(
            identity_key,
            lambda identity, has_left: PlantIdentityEngine.release(identity, reason, plant_removed=has_left),
            SecurityAuditAction.PLANT_PROFILE_RELEASED,
            request,
        )

    def _act(
        self,
        identity_key: PlantIdentityKey,
        change: Callable[[PlantIdentity, bool], IdentityChange],
        action: SecurityAuditAction,
        request: ModerationRequest,
    ) -> PlantIdentity:
        """In light mode nobody signs in, so there is no sign-in to confirm (as when deleting a profile)."""
        requester = request.requester
        if self._sign_in_required:
            self._step_up_verifier.verify(
                requester,
                action="plant_identity_moderation",
                target=identity_key,
                echo_ok=None,
                password=request.password,
                code=request.code,
                reauth_token=request.reauth_token,
                authenticated_with_api_key=request.authenticated_with_api_key,
                client_ip=request.client_ip,
            )
        actor_key = requester.key or ""

        def entry(identity: PlantIdentity, done: IdentityChange) -> SecurityAuditEntry:
            return SecurityAuditService.profile_moderation_entry(
                action=action,
                actor_user_key=actor_key,
                tenant_key=identity.tenant_key,
                identity_key=identity_key,
                reason=str(done.details.operator_reason) if done.details else "",
            )

        identity, written = self._repo.change_as_operator(identity_key, change, actor_key=actor_key, audit=entry)
        self._security_audit.announce(written)
        logger.info("plant_profile_moderated", tenant=log_tenant(identity.tenant_key), action=action.value)
        return identity
