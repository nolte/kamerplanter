"""The states of a linked account (REQ-055 PS-MAS-024, PS-MAS-025; F-46)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.common.enums import (
    SocialActorKind,
    SocialAuditAction,
    SocialConnectionReason,
    SocialConnectionScope,
    SocialConnectionStatus,
)
from app.common.exceptions import ConnectionEndedError, ConnectionInvalidTransitionError
from app.common.request_context import current_request_id
from app.domain.models.plant_identity import (
    SocialActor,
    SocialAuditDetails,
    SocialAuditEvent,
    SocialAuditSubject,
)
from app.domain.models.social_connection import SocialConnection, SocialConnectionChange


class SocialConnectionEngine:
    @classmethod
    def paused(cls, connection: SocialConnection, *, now: datetime) -> SocialConnectionChange:
        """By a person of the garden. What is paused already stays as it is."""
        if cls._is_paused_by_hand(connection):
            return SocialConnectionChange(connection, None)
        cls._require(connection, SocialConnectionStatus.ACTIVE)
        paused = {"status": SocialConnectionStatus.PAUSED, "status_reason": SocialConnectionReason.USER}
        return cls._changed(connection, SocialAuditAction.CONNECTION_PAUSED, now, paused)

    @classmethod
    def resumed(cls, connection: SocialConnection, *, now: datetime) -> SocialConnectionChange:
        """Only a pause by hand ends by hand: the other reasons end with what caused them."""
        if connection.status == SocialConnectionStatus.ACTIVE:
            return SocialConnectionChange(connection, None)
        if not cls._is_paused_by_hand(connection):
            cls._require(connection, None)
        active = {"status": SocialConnectionStatus.ACTIVE, "status_reason": None}
        return cls._changed(connection, SocialAuditAction.CONNECTION_RESUMED, now, active)

    @classmethod
    def revoked(cls, connection: SocialConnection, *, now: datetime) -> SocialConnectionChange:
        """The permission is gone here. That the service was not told is the truth until it answered."""
        if connection.is_ended:
            return SocialConnectionChange(connection, None)
        ended = {
            "status": SocialConnectionStatus.REVOKED,
            "status_reason": SocialConnectionReason.REMOTE_REVOKE_FAILED,
            "access_token_encrypted": None,
            "identity_key": None,
            "former_identity_key": connection.identity_key,
            "revoked_at": now,
        }
        return cls._changed(connection, SocialAuditAction.CONNECTION_REVOKED, now, ended)

    @staticmethod
    def audit_event(
        action: SocialAuditAction,
        *,
        connection_key: str,
        tenant_key: str,
        scope: SocialConnectionScope | None,
        now: datetime,
        actor_key: str | None,
    ) -> SocialAuditEvent:
        """Without an account the application itself acted."""
        return SocialAuditEvent(
            tenant_key=tenant_key,
            occurred_at=now,
            actor=SocialActor(kind=SocialActorKind.USER if actor_key else SocialActorKind.SYSTEM, user_key=actor_key),
            action=action,
            subject=SocialAuditSubject(type="social_connection", key=connection_key),
            details=SocialAuditDetails(connection_scope=scope),
            request_id=current_request_id(),
        )

    @staticmethod
    def _is_paused_by_hand(connection: SocialConnection) -> bool:
        return (
            connection.status == SocialConnectionStatus.PAUSED
            and connection.status_reason == SocialConnectionReason.USER
        )

    @staticmethod
    def _require(connection: SocialConnection, status: SocialConnectionStatus | None) -> None:
        if connection.is_ended:
            raise ConnectionEndedError
        if connection.status != status:
            raise ConnectionInvalidTransitionError(connection.status)

    @staticmethod
    def _changed(
        connection: SocialConnection, action: SocialAuditAction, now: datetime, changes: dict[str, Any]
    ) -> SocialConnectionChange:
        fields = {name: getattr(connection, name) for name in SocialConnection.model_fields}
        return SocialConnectionChange(SocialConnection.model_validate({**fields, **changes, "updated_at": now}), action)
