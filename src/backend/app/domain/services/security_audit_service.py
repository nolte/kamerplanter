"""Writes the persistent security-audit log (MT-014, #2111).

The one write path: every service function that changes a tenant membership, its
role or its scopes hands the change here (``TenantService._audit_membership``),
and ``tests/unit/guards/test_membership_mutations_write_the_security_audit.py``
holds that for the class. A platform admin's change of an account's trust flags
(``UserService._audit_account``) and every change of a tenant's lifecycle - a
suspension, a reactivation, an accepted or withdrawn deletion
(``TenantService._audit_tenant``) - come here too;
``tests/unit/guards/test_account_and_tenant_mutations_write_the_security_audit.py``
holds that class. The row keeps the opaque account keys (NFR-011 R-38,
pseudonymised on an account erasure); the log line beside it carries only the
salted references (``log_subject`` / ``log_tenant``, #1781).

A write that fails **raises**: a role change whose record could not be written
must not stand silently, and the callers write the record after the change so a
failure surfaces as a 500 the operator sees rather than a gap nobody notices.

Source code is English only (NFR-003).
"""

from __future__ import annotations

from datetime import UTC, datetime

import structlog

from app.common.enums import SecurityAuditAction, SecurityAuditVia
from app.common.log_privacy import log_subject, log_tenant
from app.common.request_context import current_request_id
from app.domain.interfaces.security_audit_repository import ISecurityAuditRepository
from app.domain.models.plan import PlanLimitChange
from app.domain.models.security_audit import SecurityAuditEntry

logger = structlog.get_logger()

#: How long a row is kept, counted from ``created_at`` (NFR-011 R-38): two years - long enough to
#: reconstruct who was given or lost access to a tenant across a normal incident-review and
#: complaint horizon, short enough that it never becomes a standing profile of a person
#: (the erasure audit R-06 keeps its proof three years, the tenant-erasure record five).
SECURITY_AUDIT_RETENTION_DAYS = 730

#: The most rows one read returns (the admin read route and ``list_recent``).
MAX_READ_LIMIT = 200


class SecurityAuditService:
    def __init__(self, repo: ISecurityAuditRepository) -> None:
        self._repo = repo

    def record_membership_change(
        self,
        *,
        action: SecurityAuditAction,
        via: SecurityAuditVia,
        actor_user_key: str,
        target_user_key: str,
        tenant_key: str,
        membership_key: str | None = None,
        old_role: str | None = None,
        new_role: str | None = None,
        old_scopes: list[str] | None = None,
        new_scopes: list[str] | None = None,
    ) -> SecurityAuditEntry:
        """Append one row and write the structlog line beside it."""
        entry = self.membership_entry(
            action=action,
            via=via,
            actor_user_key=actor_user_key,
            target_user_key=target_user_key,
            tenant_key=tenant_key,
            membership_key=membership_key,
            old_role=old_role,
            new_role=new_role,
            old_scopes=old_scopes,
            new_scopes=new_scopes,
        )
        return self._write(entry)

    @staticmethod
    def membership_entry(
        *,
        action: SecurityAuditAction,
        via: SecurityAuditVia,
        actor_user_key: str,
        target_user_key: str,
        tenant_key: str,
        membership_key: str | None = None,
        old_role: str | None = None,
        new_role: str | None = None,
        old_scopes: list[str] | None = None,
        new_scopes: list[str] | None = None,
    ) -> SecurityAuditEntry:
        """The row of one membership change, **not yet written** (#2118).

        Split from the write so a founder's row can be written inside the transaction that creates the
        tenant it names (``ITenantRepository.create_with_lead_membership``): a tenant that exists without its
        audit row, or the reverse, is what the transaction rules out.
        """
        return SecurityAuditEntry(
            action=action,
            via=via,
            actor_user_key=actor_user_key,
            target_user_key=target_user_key,
            tenant_key=tenant_key,
            membership_key=membership_key,
            old_role=old_role,
            new_role=new_role,
            old_scopes=old_scopes,
            new_scopes=new_scopes,
            request_id=current_request_id(),
            created_at=datetime.now(UTC),
        )

    @staticmethod
    def announce(entry: SecurityAuditEntry) -> None:
        """The structlog line of a written row (pseudonymised: no account or tenant key)."""
        logger.warning(
            "security_audit_recorded",
            action=SecurityAuditAction(entry.action).value,
            via=SecurityAuditVia(entry.via).value,
            actor=log_subject(entry.actor_user_key),
            target=log_subject(entry.target_user_key),
            tenant=log_tenant(entry.tenant_key),
            old_role=entry.old_role,
            new_role=entry.new_role,
        )

    def record_account_change(
        self,
        *,
        action: SecurityAuditAction,
        via: SecurityAuditVia,
        actor_user_key: str,
        target_user_key: str,
    ) -> SecurityAuditEntry:
        """Append the row of one change of an account's trust flag (#2111); it names no tenant.

        The action says the before and after (``account_deactivated`` = active -> inactive), so the row
        carries no value of the account - no address, no name.
        """
        return self._write(
            SecurityAuditEntry(
                action=action,
                via=via,
                actor_user_key=actor_user_key,
                target_user_key=target_user_key,
                request_id=current_request_id(),
                created_at=datetime.now(UTC),
            )
        )

    def record_tenant_change(
        self,
        *,
        action: SecurityAuditAction,
        via: SecurityAuditVia,
        actor_user_key: str,
        tenant_key: str,
        old_plan_key: str | None = None,
        plan_key: str | None = None,
        archive_sha256: str | None = None,
        outcome: str | None = None,
    ) -> SecurityAuditEntry:
        """Append the row of one change of a whole tenant's lifecycle (#2111) or plan (#2142).

        It names no target account. A plan assignment carries the previous and the new plan key; a tenant
        import the archive's SHA-256 and its outcome (#2138).
        """
        return self._write(
            SecurityAuditEntry(
                action=action,
                via=via,
                actor_user_key=actor_user_key,
                tenant_key=tenant_key,
                old_plan_key=old_plan_key,
                plan_key=plan_key,
                archive_sha256=archive_sha256,
                outcome=outcome,
                request_id=current_request_id(),
                created_at=datetime.now(UTC),
            )
        )

    def record_plan_change(
        self,
        *,
        action: SecurityAuditAction,
        actor_user_key: str,
        plan_key: str,
        changed_fields: list[str] | None = None,
        limit_changes: list[PlanLimitChange] | None = None,
    ) -> SecurityAuditEntry:
        """Append the row of one change of the plan catalogue (REQ-056 §7.6, #2142).

        Names the plan and, for a change, the fields that changed. A changed limit also carries its old
        and new value and flags a change that lifts the limit (SEC-005); a name or description change
        carries no value. Never a tenant.
        """
        return self._write(
            SecurityAuditEntry(
                action=action,
                via=SecurityAuditVia.PLATFORM_ADMIN,
                actor_user_key=actor_user_key,
                plan_key=plan_key,
                changed_fields=changed_fields,
                limit_changes=limit_changes,
                request_id=current_request_id(),
                created_at=datetime.now(UTC),
            )
        )

    @staticmethod
    def profile_moderation_entry(
        *,
        action: SecurityAuditAction,
        actor_user_key: str,
        tenant_key: str,
        identity_key: str,
        reason: str,
    ) -> SecurityAuditEntry:
        """The row of a platform admin blocking a plant profile or lifting the block, **not yet written** (REQ-055).

        It is written in the transaction of the change (``IPlantIdentityRepository.change_as_operator``): a block that
        nobody can look up, and a row about a block that is none, are both ruled out.
        """
        return SecurityAuditEntry(
            action=action,
            via=SecurityAuditVia.PLATFORM_ADMIN,
            actor_user_key=actor_user_key,
            tenant_key=tenant_key,
            plant_identity_key=identity_key,
            reason=reason,
            request_id=current_request_id(),
            created_at=datetime.now(UTC),
        )

    def record_takeover_decision(
        self,
        *,
        action: SecurityAuditAction,
        actor_user_key: str,
        tenant_key: str | None,
        platform_admin_granted: bool | None = None,
        step_up_method: str | None = None,
        reason: str | None = None,
    ) -> SecurityAuditEntry:
        """Append the row of one light-to-full take-over decision, refusal or failed undo (REQ-027 §7a, #1855).

        ``takeover_accepted`` / ``takeover_declined`` carry ``platform_admin_granted`` and the step-up
        method that confirmed them (SEC-005); ``takeover_refused`` / ``takeover_undo_failed`` the reason.
        """
        return self._write(
            SecurityAuditEntry(
                action=action,
                via=SecurityAuditVia.LIGHT_MODE_TAKEOVER,
                actor_user_key=actor_user_key,
                target_user_key=actor_user_key,
                tenant_key=tenant_key,
                platform_admin_granted=platform_admin_granted,
                step_up_method=step_up_method,
                reason=reason,
                request_id=current_request_id(),
                created_at=datetime.now(UTC),
            )
        )

    def record_system_account_sealed(
        self, *, system_user_key: str, revoked_counts: dict[str, int]
    ) -> SecurityAuditEntry:
        """Append the aggregate row of a full-mode start sealing the light-mode system account (#1855 SEC-005)."""
        return self._write(
            SecurityAuditEntry(
                action=SecurityAuditAction.SYSTEM_ACCOUNT_SEALED,
                via=SecurityAuditVia.MODE_SWITCH,
                actor_user_key=system_user_key,
                target_user_key=system_user_key,
                revoked_counts=revoked_counts,
                request_id=current_request_id(),
                created_at=datetime.now(UTC),
            )
        )

    def _write(self, entry: SecurityAuditEntry) -> SecurityAuditEntry:
        entry.key = self._repo.record(entry)
        self.announce(entry)
        return entry

    def list_recent(self, *, tenant_key: str | None = None, limit: int = 100) -> list[SecurityAuditEntry]:
        return self._repo.list_recent(tenant_key=tenant_key, limit=max(1, min(limit, MAX_READ_LIMIT)))
