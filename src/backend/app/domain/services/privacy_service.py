"""Service orchestrator for REQ-025 privacy & data subject rights."""

from __future__ import annotations

import asyncio
import html
import json
import secrets
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING

import structlog
from pydantic import BaseModel

from app.common.decoys import decoy_document_key, email_digest
from app.common.enums import TenantRole
from app.common.exceptions import (
    AccountBeingErasedError,
    ConsentTextOutdatedError,
    DuplicateError,
    ErasureIncompleteError,
    FeatureNotConfiguredError,
    ForbiddenError,
    InvalidTokenError,
    KamerplanterError,
    NotFoundError,
    ValidationError,
    WriteConflictError,
)
from app.common.held_count import held_undated_count
from app.common.log_privacy import log_subject, log_tenant, loggable_ip, redact_subject
from app.common.types import UserKey
from app.domain.engines.consent_engine import ConsentEngine
from app.domain.engines.data_export_engine import DataExportEngine
from app.domain.engines.encryption_engine import EncryptionEngine
from app.domain.engines.erasure_engine import UNAVAILABLE_LOG_SUBJECT, ErasureEngine
from app.domain.engines.password_engine import PasswordEngine
from app.domain.engines.storage.export_bundle_key import loggable_storage_key, mask_export_bundle_keys
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.domain.engines.token_engine import TokenEngine
from app.domain.interfaces.api_key_repository import IApiKeyRepository
from app.domain.interfaces.attachment_repository import IAttachmentRepository
from app.domain.interfaces.auth_provider_repository import IAuthProviderRepository
from app.domain.interfaces.consent_repository import IConsentRepository
from app.domain.interfaces.data_export_repository import IDataExportRepository
from app.domain.interfaces.email_change_repository import IEmailChangeRepository
from app.domain.interfaces.email_service import IEmailService
from app.domain.interfaces.erasure_executor import IErasureExecutor
from app.domain.interfaces.erasure_repository import IErasureRepository
from app.domain.interfaces.legal_retention_repository import ILegalRetentionRepository
from app.domain.interfaces.membership_repository import IMembershipRepository
from app.domain.interfaces.object_storage_adapter import IObjectStorageAdapter
from app.domain.interfaces.personal_data_repository import IPersonalDataRepository, IPersonalTimeSeriesRepository
from app.domain.interfaces.pest_image_repository import IPestImageRepository
from app.domain.interfaces.pest_prototype_store import IPestPrototypeStore
from app.domain.interfaces.processing_restriction_repository import (
    IProcessingRestrictionRepository,
)
from app.domain.interfaces.reference_index_store import IReferenceIndexStore
from app.domain.interfaces.refresh_token_repository import IRefreshTokenRepository
from app.domain.interfaces.user_repository import IUserRepository
from app.domain.models.auth import AuthProviderType
from app.domain.models.privacy import (
    AccountErasureReport,
    ConsentRecord,
    ConsentWithPurpose,
    DataControllerInfo,
    DataExportRequest,
    DataSourceDefinition,
    EmailChangeRequest,
    ErasureOrigin,
    ErasureRequest,
    ErasureStepUp,
    OrganisationErasurePreview,
    OrganisationSettlement,
    PersonalTenantErasure,
    PersonalTenantErasurePreview,
    PrivacyPolicyInfo,
    ProcessingRestriction,
    RestrictionReason,
    RetentionCategoryInfo,
    RightInfo,
)
from app.domain.models.user import User, is_tombstone_email
from app.domain.services.departing_name_service import DepartingNameService
from app.domain.services.notification_retention_service import BATCH_SIZE, MAX_BATCHES
from app.domain.services.retention_service import RetentionService
from app.domain.services.step_up_service import (
    StepUpConfirmation,
    StepUpVerifier,
    default_step_up_verifier,
    echo_matches,
)

if TYPE_CHECKING:
    from app.domain.services.tenant_service import TenantService

logger = structlog.get_logger()

#: The tenant whose ``lead`` membership makes a platform admin (REQ-049 §2.5).
_PLATFORM_TENANT_KEY = "platform"


def _persistable(fields: dict[str, object]) -> dict[str, object]:
    """Serialise a named-field write the way the full-model path serialises.

    ``update_fields`` hands its dict to the driver untouched — that is its
    documented caller obligation — while ``_to_doc`` runs a full model through
    pydantic. A raw ``datetime`` therefore reaches python-arango and raises
    ``Object of type datetime is not JSON serializable``; and a value that
    serialised *differently* would be worse, because the same field would then
    round-trip as one type when written narrowly and another when written whole.
    """
    return {key: _persistable_value(value) for key, value in fields.items()}


def _persistable_value(value: object) -> object:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, list) and any(isinstance(item, BaseModel) for item in value):
        return [item.model_dump(mode="json") if isinstance(item, BaseModel) else item for item in value]
    return value


async def _single_chunk(payload: bytes) -> AsyncIterator[bytes]:
    """Adapt a fully-built bundle to the adapter's streaming ``put_object``."""
    yield payload


@dataclass(frozen=True)
class ErasureRecordPurgeResult:
    """Outcome of one NFR-011 R-06 purge run (#1772, #1773 review GDPR-006)."""

    #: Completed, tombstoned records past the period that were hard-deleted.
    purged: int
    #: Completed records past the period still carrying a plaintext ``user_key``;
    #: kept, because they may be the only trace of an unfulfilled Art. 17 duty.
    #: ``None`` when the count itself failed: unknown, never reported as zero (#1955).
    held_without_tombstone: int | None


class ExportBundleUnavailableError(RuntimeError):
    """No Art. 15 bundle could be produced for a request.

    Carried as the ``error_message`` of the ``failed`` record so the requester
    sees a reason rather than a request that never moves.
    """


# Encryption-engine imported only to keep the dependency-injection signature
# explicit and to make the existing engine reusable for token-hashing in future
# work. Direct hashing for short-lived tokens uses TokenEngine.hash_token.
_ENCRYPTION_ENGINE_REUSE_HINT = EncryptionEngine


class PrivacyService:
    """Orchestrates GDPR rights (Art. 15/16/17/18/20/21) for a user.

    Heavy work runs in Celery (``app.tasks.retention_tasks``): export
    processing is dispatched by :meth:`request_data_export`, hard-delete
    after the NFR-011 R-01 grace period runs via the daily
    ``retention.execute_scheduled_erasures`` beat task (NFR-011).
    """

    PRIVACY_POLICY_VERSION = "1.0"
    PRIVACY_POLICY_EFFECTIVE_DATE = date(2026, 4, 27)
    # NFR-011 R-01 / R-05 / R-07 periods are not class constants: they are read
    # from their settings through ``self._retention`` (#1782), the same service
    # the Art. 13 summary names them from.
    # SEC-001 staleness guard: an ``in_progress`` erasure is only re-picked when
    # its last update is older than this window. The erasure beat task runs
    # daily, so 6 h is well beyond a single healthy run yet short enough to
    # recover a crashed worker on the next day's run.
    ERASURE_STALE_AFTER_HOURS = 6
    # #1666 — retry lifecycle of a failing scheduled erasure. The n-th failed
    # attempt defers the next one by ``2 ** (n - 1)`` days, capped: a transient
    # outage is retried the next night, a persistent failure stops repeating the
    # full erasure nightly. ``ERASURE_RETRY_SLACK`` absorbs the beat's own
    # jitter so a one-day backoff does not miss the next 04:00 run by seconds.
    ERASURE_RETRY_MAX_DELAY_DAYS = 7
    ERASURE_RETRY_SLACK = timedelta(hours=1)
    #: The failed attempt that is logged at error a second time (escalation).
    #: Between the first failure and this one the failures log at info.
    ERASURE_ESCALATE_AFTER_ATTEMPTS = 5

    def __init__(
        self,
        export_repo: IDataExportRepository,
        consent_repo: IConsentRepository,
        restriction_repo: IProcessingRestrictionRepository,
        erasure_repo: IErasureRepository,
        email_change_repo: IEmailChangeRepository,
        user_repo: IUserRepository,
        refresh_token_repo: IRefreshTokenRepository,
        data_export_engine: DataExportEngine,
        erasure_engine: ErasureEngine,
        consent_engine: ConsentEngine,
        password_engine: PasswordEngine,
        token_engine: TokenEngine,
        email_service: IEmailService,
        frontend_url: str,
        data_controller_name: str = "Kamerplanter Operator",
        data_controller_email: str = "privacy@kamerplanter.example",
        storage_adapter: IObjectStorageAdapter | None = None,
        attachment_repo: IAttachmentRepository | None = None,
        membership_repo: IMembershipRepository | None = None,
        departing_names: DepartingNameService | None = None,
        end_social_connections: Callable[[str], None] | None = None,
        reference_index_store: IReferenceIndexStore | None = None,
        pest_image_repo: IPestImageRepository | None = None,
        pest_prototype_store: IPestPrototypeStore | None = None,
        personal_data_repo: IPersonalDataRepository | None = None,
        erasure_executor: IErasureExecutor | None = None,
        tenant_service: TenantService | None = None,
        tombstone_salt: str = "",
        retention: RetentionService | None = None,
        step_up_verifier: StepUpVerifier | None = None,
        light_mode: bool = False,
        auth_provider_repo: IAuthProviderRepository | None = None,
        api_key_repo: IApiKeyRepository | None = None,
        legal_retention_repo: ILegalRetentionRepository | None = None,
        time_series_repo: IPersonalTimeSeriesRepository | None = None,
    ) -> None:
        # #1848 — what a revert of a hijacked e-mail change takes back besides the
        # address: sign-in links and API keys created since the change was requested.
        self._auth_provider_repo = auth_provider_repo
        self._api_key_repo = api_key_repo
        self._export_repo = export_repo
        self._consent_repo = consent_repo
        self._restriction_repo = restriction_repo
        self._erasure_repo = erasure_repo
        self._email_change_repo = email_change_repo
        self._user_repo = user_repo
        self._refresh_token_repo = refresh_token_repo
        self._data_export_engine = data_export_engine
        self._erasure_engine = erasure_engine
        self._consent_engine = consent_engine
        self._token_engine = token_engine
        self._email_service = email_service
        self._frontend_url = frontend_url
        self._data_controller_name = data_controller_name
        self._data_controller_email = data_controller_email
        # REQ-025 Phase 0 / 0.5 erasure dependencies (NFR-013 object storage,
        # REQ-034 reference index). Optional so existing callers keep working;
        # the DI provider wires them for the real hard-delete pipeline.
        self._storage_adapter = storage_adapter
        self._attachment_repo = attachment_repo
        self._membership_repo = membership_repo
        self._departing_names = departing_names
        #: REQ-055 PS-PRI-052 — destroys the permission of every account the subject linked, and tells the service.
        self._end_social_connections = end_social_connections
        self._reference_index_store = reference_index_store
        # REQ-010 — pest-image link documents are an ArangoDB collection outside
        # the object-storage sweep; their bytes are hard-deleted by the
        # ``user_pest_reference_images`` storage rule, this repo drops the docs.
        self._pest_image_repo = pest_image_repo
        # #1759 — a promoted (or once-promoted, now demoted) contribution has a
        # DINOv2 prototype in the inference-service's ``pest_embeddings``. It is
        # deleted by contribution key before the link documents that carry the
        # keys are dropped; a failure raises like Phase 0.5. Optional so
        # non-erasure callers stay unaffected; ``erase_account`` refuses when a
        # pest-image repo is wired without it.
        self._pest_prototype_store = pest_prototype_store
        # REQ-025 Art. 15 — the read side of the declared export manifest.
        # Optional so non-export callers (and the many tests that construct a
        # PrivacyService for one unrelated method) stay unaffected; when it is
        # absent an export run fails *visibly* rather than silently delivering
        # nothing, which is the whole point of #1645.
        self._personal_data_repo = personal_data_repo
        # #2165 — the time-series half of the same read side: the personal garden's
        # sensor readings (TimescaleDB). Optional for the same reason; a run that has
        # a personal garden to disclose and no reader fails visibly.
        self._time_series_repo = time_series_repo
        # REQ-025 Art. 17 — the write side of the declared erasure plan (#1664)
        # and the NFR-011 §4 salt its tombstone hashes are built from. Optional
        # for the same reason as above; :meth:`erase_account` refuses to start
        # without either, before it touches anything.
        self._erasure_executor = erasure_executor
        # REQ-025 Art. 17 / #1788 — the account erasure erases the subject's
        # personal tenant through the tenant-erasure inventory (#1769), also
        # when other members use it (#1824). Optional like the executor: a
        # deployment without it cannot erase an account and is refused before
        # anything changes.
        self._tenant_service = tenant_service
        self._tombstone_salt = tombstone_salt
        # NFR-011 R-02 / R-06 periods (#1772): the erasure-record purge and the
        # Art. 13 retention summary read the same computation, so the summary
        # cannot name a period the purge does not apply. Defaults to the
        # settings-backed service.
        self._retention = retention if retention is not None else RetentionService()
        # Review SEC-003 — in light mode (REQ-027) every caller is the one system
        # account, so no request may erase it (as ``TenantService.delete_tenant``).
        self._light_mode = light_mode
        # NFR-011 R-16..R-18 / R-06a (#1789, #1793): the purges of what a tenant
        # deletion keeps. Optional like the executor; the purge refuses without it.
        self._legal_retention_repo = legal_retention_repo
        # #1813 / #1814 / #1816 — the one throttled step-up of every irreversible account act.
        self._step_up_verifier = step_up_verifier or default_step_up_verifier(password_engine)

    # ── Art. 15 / 20: data export ──────────────────────────────────

    def request_data_export(self, user_key: UserKey) -> DataExportRequest:
        """Create a new export job. Validates that no active export exists."""
        existing = self._export_repo.list_active_by_user(user_key)
        errors = self._data_export_engine.validate_export_request(user_key, existing)
        if errors:
            raise ValidationError("; ".join(errors))

        export = DataExportRequest(
            user_key=user_key,
            status="pending",
            requested_at=datetime.now(UTC),
            download_count=0,
        )
        created = self._export_repo.create(export)
        logger.info(
            "privacy_export_requested",
            subject=self.log_subject(user_key),
            export_key=created.key,
        )
        if created.key:
            self._dispatch_export_processing(created.key, user_key)
        return created

    def _dispatch_export_processing(self, export_key: str, user_key: str) -> None:
        """Enqueue the export worker (NFR-011).

        Lazy import avoids a hard import cycle (tasks import dependencies
        which import services) and keeps Celery optional at
        service-construction time. A broker outage must not fail the API
        request — the record stays ``pending`` and is re-dispatched by the
        hourly ``retention.redispatch_stale_pending_exports`` beat task.
        """
        try:
            from app.tasks.retention_tasks import process_data_export

            process_data_export.delay(export_key)
            logger.info("privacy_export_dispatch", export_key=export_key)
        except Exception as exc:  # noqa: BLE001 — broker outage is survivable
            logger.error(
                "privacy_export_dispatch_failed",
                export_key=export_key,
                error=self._loggable_error(exc, user_key),
                error_type=type(exc).__name__,
            )

    def get_export_status(
        self,
        user_key: UserKey,
        export_key: str,
    ) -> DataExportRequest:
        """Return an export job, enforcing ownership."""
        export = self._export_repo.get_or_raise(export_key)
        if export.user_key != user_key:
            raise NotFoundError("DataExportRequest", export_key)
        return export

    def list_user_exports(self, user_key: UserKey) -> list[DataExportRequest]:
        """List all exports for the user (newest first)."""
        return self._export_repo.list_by_user(user_key)

    def prepare_export_download(
        self,
        user_key: UserKey,
        export_key: str,
    ) -> DataExportRequest:
        """Validate an export is downloadable and bump the download counter."""
        export = self.get_export_status(user_key, export_key)
        if export.status != "completed":
            # #1645 — a bare status name tells the requester nothing. When the
            # run recorded why it failed, the refusal carries that reason.
            detail = f" {export.error_message}" if export.error_message else ""
            raise ValidationError(f"Export is not ready for download (status='{export.status}').{detail}")
        if export.expires_at and export.expires_at < datetime.now(UTC):
            raise ValidationError("Download link has expired.")
        if not export.file_path:
            raise ValidationError("Export file is not available.")

        # An atomic increment, not a full-model write-back: if
        # ``expire_data_exports`` ran between the read above and this write, a
        # write-back would resurrect ``completed`` and a ``file_path`` whose
        # object was just deleted (#1662 SCR-005).
        if export.key:
            export = self._export_repo.increment_download_count(export.key)
        logger.info(
            "privacy_export_download",
            subject=self.log_subject(user_key),
            export_key=export.key,
            download_count=export.download_count,
        )
        return export

    # ── Art. 16: email change ──────────────────────────────────────

    def request_email_change(
        self,
        user_key: UserKey,
        new_email: str,
        *,
        password: str | None,
        step_up_code: str | None,
        step_up_token: str | None,
        authenticated_with_api_key: bool,
        client_ip: str | None,
    ) -> EmailChangeRequest:
        """Initiate a two-step email-change flow with token verification — behind the step-up (#1841).

        Moving the account onto another address is an account takeover in two
        steps: whoever reads the new mailbox can reset the password. Until #1841
        this ran on a bare session — also one resolved from an API key — and the
        owner was told nothing. Now, in this order:

        1. the shared :class:`StepUpVerifier` (keyword-only arguments without
           defaults, so a new caller cannot skip it): a signed-in session of a
           person (403), the current password or — for an account without one —
           the mailed one-time code (401, ``STEP_UP_CODE_REQUIRED``), throttled in
           the account's one step-up budget (429). It runs before the address is
           **looked up**, so without the step-up the route is no oracle for which
           addresses are taken. Only the stateless checks — not the own address,
           not the reserved tombstone domain (422) — come before it (/code-review
           of #1862): they reveal nothing and spend no code;
        2. the lookup and the genuine / suppressed-taken branch (#957);
        3. the account's **current** address is told that a change to the new one
           was requested (REQ-025 AK-06) — in both branches, so they stay
           indistinguishable to the requester.

        A pending request is withdrawn when the owner takes the account back — a
        password reset or change, or signing out everywhere
        (``AuthService._cancel_pending_email_changes``). The new address gets its
        own link (``/email-change/{token}``, #1848) without any requester-chosen
        text (#1856); after the confirmation the previous address can take the
        account back (:meth:`revert_email_change`).
        """
        user = self._user_repo.get_or_raise(user_key)
        # Stateless checks first (/code-review of #1862): they compare the typed
        # address with the requester's own and with a fixed reserved domain, so they
        # reveal nothing the requester does not already know — and refusing them
        # before the step-up spends no mailed code and no throttled attempt.
        if user.email == new_email:
            raise ValidationError("New email must differ from the current address.")
        # Same reserved domain as on the registration path (#1525 SCR-014): moving an
        # account into it would occupy the address a future soft-delete needs, and
        # `users.email` is uniquely indexed.
        if is_tombstone_email(new_email):
            raise ValidationError("This email domain is reserved and cannot be used.")
        # The step-up before the lookup: ``get_by_email`` is what could tell a taken
        # address from a free one, so it never runs without the step-up.
        self._step_up_verifier.verify(
            user,
            action="email_change",
            target=None,
            echo_ok=None,
            password=password,
            code=step_up_code,
            reauth_token=step_up_token,
            authenticated_with_api_key=authenticated_with_api_key,
            client_ip=client_ip,
        )

        # Both branches below tell the current address; sent here so the two
        # cannot drift apart (the notice is the same work in either).
        self._notify_current_address_of_email_change(user, new_email)

        # Taken, or held for the revert of another account's confirmed change
        # (/code-review of #1893) — the same answer either way.
        held = self._email_change_repo.find_revert_reservation(new_email, datetime.now(UTC).isoformat())
        if self._user_repo.get_by_email(new_email) is not None or (held is not None and held.user_key != user_key):
            return self._suppress_taken_email_change(user_key, user, new_email)

        raw_token = secrets.token_urlsafe(32)
        token_hash = self._token_engine.hash_token(raw_token)
        now = datetime.now(UTC)

        change = EmailChangeRequest(
            user_key=user_key,
            new_email=new_email,
            verification_token_hash=token_hash,
            status="pending",
            requested_at=now,
            expires_at=self._retention.email_change_expires_at(now),
        )
        created = self._email_change_repo.create(change)

        # The confirmation link to the NEW address — its own page, not the account
        # verification one (#1848), and no display name: the address is unverified (#1856).
        try:
            self._email_service.send_email_change_email(
                to_email=new_email,
                token=raw_token,
                frontend_url=self._frontend_url,
            )
        except NotImplementedError:
            # Console adapter / test stubs may not implement every method.
            logger.warning("email_change_email_send_skipped", subject=self.log_subject(user_key))

        logger.info(
            "privacy_email_change_requested",
            subject=self.log_subject(user_key),
            request_key=created.key,
        )
        return created

    def _suppress_taken_email_change(
        self,
        user_key: UserKey,
        user: User,
        new_email: str,
    ) -> EmailChangeRequest:
        """Answer an email change to an address someone else already owns.

        This branch used to ``raise DuplicateError("User", "email", new_email)``
        under a comment reading "Generic error to prevent account enumeration".
        It is not generic: the global handler renders it as **409** with
        ``User with email='<address>' already exists.`` plus a ``details[].reason``
        repeating the address — an explicit statement that the address is
        registered, to any authenticated caller, for any address they care to
        type in. The comment promising the opposite is what let it survive, the
        same way it did for registration in #901.

        The honest answer is the one REQ-025 §Art. 16 describes: accept the
        request as pending, exactly as for a free address, and tell the address
        that was targeted. So:

        * **Nothing is written.** A persisted request would be confirmable, and
          confirming it would move this account onto an address another account
          already holds — a duplicate-identity bug behind an enumeration fix.
          The returned object is synthesised and never reaches the repository,
          so ``confirm_email_change`` answers the same
          ``InvalidTokenError("email-change token")`` a genuine request whose
          token was never received would answer.
        * **No verification mail goes to the new address.** It belongs to
          somebody else; sending them a token they could act on would be worse
          than the disclosure. They get told what was attempted instead.
        * The token is still generated and hashed, so the branch does the same
          work — the response is only indistinguishable if the clock agrees.

        What the caller can still learn: nothing from this endpoint. They learn
        the address is taken only if they *also* control it and read the notice,
        which they could have established by logging in.
        """
        now = datetime.now(UTC)

        # Generated and discarded — see the docstring. Not doing this work would
        # leave a measurable gap between the two branches.
        self._token_engine.hash_token(secrets.token_urlsafe(32))

        self._notify_email_change_target(new_email, user.display_name)

        logger.info(
            "privacy_email_change_suppressed",
            subject=self.log_subject(user_key),
            new_email_sha256=email_digest(new_email),
        )
        return EmailChangeRequest(
            _key=decoy_document_key(),
            user_key=user_key,
            new_email=new_email,
            # No token exists, because no request exists. The field is never
            # returned to the caller (``EmailChangeResponse`` has no such field).
            verification_token_hash="",
            status="pending",
            requested_at=now,
            expires_at=self._retention.email_change_expires_at(now),
        )

    def _notify_email_change_target(self, target_email: str, requester_display_name: str) -> None:
        """Tell an address that another account tried to move onto it.

        The requester's display name is *not* included: they are unauthenticated
        as far as the recipient is concerned, and echoing an attacker-chosen
        string into a third party's inbox turns this notice into a message
        channel.
        """
        body = (
            "<h2>Someone tried to use your email address</h2>"
            "<p>An account on Kamerplanter requested to change its email address "
            "to this one. Because the address is already registered here, the "
            "change was not carried out and nothing about your account has "
            "changed.</p>"
            "<p>If that was you, sign in with this address instead. If it was "
            "not, you do not need to do anything — but consider changing your "
            "password if you reused it elsewhere.</p>"
        )
        try:
            self._email_service.send_notification_email(
                to_email=target_email,
                subject="Kamerplanter — someone tried to use your email address",
                html_body=body,
            )
        except NotImplementedError:
            # Console adapter / test stubs may not implement every method.
            # Only NotImplementedError is swallowed, exactly as on the genuine
            # path below: if a real send failure produced a 500 there and a 201
            # here, the mail outage itself would become the oracle.
            logger.warning("email_change_target_notice_skipped")

    def _notify_current_address_of_email_change(self, user: User, new_email: str) -> None:
        """Tell the account's current address that a change to *new_email* was requested (REQ-025 AK-06, #1841).

        The owner learns of it while the change is still pending and the current
        address still receives password resets. The notice promises no undo link:
        there is none yet (#1848). *new_email* passed ``EmailStr`` validation and is
        escaped all the same — it is text the requester chose.
        """
        body = (
            "<h2>Your email address is about to change</h2>"
            "<p>A request to change the email address of your Kamerplanter account to "
            f"<strong>{html.escape(new_email)}</strong> was confirmed with your account's credentials. "
            "The change takes effect once the link sent to the new address is opened.</p>"
            "<p>If this was not you, reset your password now from the sign-in page — the reset mail still "
            "comes to this address, and resetting your password also cancels the pending change and signs out "
            "every session. Then contact the operator of this Kamerplanter installation.</p>"
        )
        try:
            self._email_service.send_notification_email(
                to_email=user.email,
                subject="Kamerplanter — a change of your email address was requested",
                html_body=body,
            )
        except NotImplementedError:
            # Only NotImplementedError, as for the target notice: a real send
            # failure must not answer differently in the two branches.
            logger.warning("email_change_owner_notice_skipped", subject=self.log_subject(user.key or ""))

    def _notify_old_address_of_email_change(
        self, old_email: str, new_email: str, user_key: str, *, revert_token: str, revert_expires_at: datetime
    ) -> None:
        """Tell the address an account just left that it was replaced, with the link that takes it back (#1841, #1848).

        A password reset now goes to the new address, so the notice cannot point
        at one. It carries the revert link instead: single use, valid until
        *revert_expires_at*, it restores this address (if still free), signs out
        every session and voids a reset token mailed to the new address.
        """
        revert_url = f"{self._frontend_url}/email-change/revert/{revert_token}"
        body = (
            "<h2>Your email address was changed</h2>"
            "<p>The email address of your Kamerplanter account was changed to "
            f"<strong>{html.escape(new_email)}</strong>. All sessions of the account were signed out.</p>"
            "<p>If you did not make this change, take your account back with the link below. It restores this "
            "address, signs out every session and cancels password reset links sent to the new address. "
            f"It works once, until {html.escape(revert_expires_at.strftime('%Y-%m-%d %H:%M UTC'))}.</p>"
            f'<p><a href="{html.escape(revert_url)}">This was not me — restore my email address</a></p>'
            "<p>Then reset your password from the sign-in page and contact the operator of this Kamerplanter "
            "installation.</p>"
        )
        try:
            self._email_service.send_notification_email(
                to_email=old_email,
                subject="Kamerplanter — your email address was changed",
                html_body=body,
            )
        except NotImplementedError:
            logger.warning("email_change_old_address_notice_skipped", subject=self.log_subject(user_key))
        except Exception as exc:  # noqa: BLE001 - sent after the change is committed (/code-review of #1862)
            # The address is already changed and every session revoked; a 500 here
            # would tell the requester the change failed when it did not. Logged
            # without the address and without the error text (it can name it).
            logger.error(
                "email_change_old_address_notice_failed",
                subject=self.log_subject(user_key),
                error_type=type(exc).__name__,
            )

    def confirm_email_change(self, raw_token: str) -> User:
        """Validate token, swap user.email, revoke all sessions and tell the old address (REQ-025 AK-06)."""
        token_hash = self._token_engine.hash_token(raw_token)
        change = self._email_change_repo.get_by_token_hash(token_hash)
        if change is None or change.status != "pending":
            raise InvalidTokenError("email-change token")
        if change.expires_at < datetime.now(UTC):
            change.status = "expired"
            if change.key:
                self._email_change_repo.update(change.key, change)
            raise InvalidTokenError("email-change token")

        # Claim the request before the address moves (security review of #1848,
        # SEC-001): a revert or a second confirmation racing this one saw
        # "pending" too; exactly one of them may act on it.
        if not change.key or not self._email_change_repo.claim_status(
            change.key, "pending", "confirmed", datetime.now(UTC).isoformat()
        ):
            raise InvalidTokenError("email-change token")

        user = self._user_repo.get_or_raise(change.user_key)

        old_email = user.email
        # Compare-and-set on the address (/code-review of #1893): only while the
        # account still has the address read above. A revert or another change
        # that moved it in between wins; this one gives its claim back.
        try:
            moved = self._user_repo.move_email(
                change.user_key,
                old_email,
                {
                    "email": str(change.new_email),
                    "email_verified": True,
                    "email_confirmed_at": datetime.now(UTC).isoformat(),
                },
            )
        except DuplicateError, WriteConflictError:
            # The new address was registered meanwhile (1210), or a concurrent write
            # held it (1200): the request stays pending, it is not burnt.
            self._email_change_repo.claim_status(change.key, "confirmed", "pending", datetime.now(UTC).isoformat())
            raise
        if moved is None:
            self._email_change_repo.claim_status(change.key, "confirmed", "pending", datetime.now(UTC).isoformat())
            raise InvalidTokenError("email-change token")
        user = moved
        self._refresh_token_repo.revoke_all_for_user(change.user_key)

        # The way back for the previous address (#1848): a single-use token, stored
        # only as a hash, valid for the R-07 revert window.
        # Recorded only while the request is still "confirmed": a revert that
        # superseded it in between must not be overwritten by a plain update, or
        # the superseded change would get a live revert link back (/code-review
        # of #1893). Without the record there is no link to send.
        confirmed_at = datetime.now(UTC)
        revert_token = secrets.token_urlsafe(32)
        revert_expires_at = self._retention.email_change_revert_expires_at(confirmed_at)
        recorded = self._email_change_repo.record_confirmation(
            change.key,
            previous_email=old_email,
            revert_token_hash=self._token_engine.hash_token(revert_token),
            revert_expires_at_iso=revert_expires_at.isoformat(),
            now_iso=confirmed_at.isoformat(),
        )
        if recorded:
            self._notify_old_address_of_email_change(
                old_email,
                change.new_email,
                change.user_key,
                revert_token=revert_token,
                revert_expires_at=revert_expires_at,
            )

        logger.info(
            "privacy_email_change_confirmed",
            subject=self.log_subject(change.user_key),
            old_email_sha256=email_digest(old_email),
            new_email_sha256=email_digest(user.email),
        )
        return user

    def revert_email_change(self, raw_token: str) -> User:
        """Take an account back onto the address a confirmed e-mail change left (REQ-025 Art. 16, #1848).

        The notice to the previous address carries the token. Without this, the
        owner of a hijacked account had no way back: the password reset goes to
        the new address, and no admin route can change an e-mail. Presenting the
        token — once, within the window — takes back what a takeover through the
        change could have left behind:

        * the previous address, restored as verified;
        * every session, signed out; a password-reset token (it went to the new
          address) voided; pending e-mail changes withdrawn;
        * sign-in links (other than the local password) and API keys created
          since the change was requested (security review, SEC-002/SEC-003);
        * the revert windows of changes confirmed *after* this one — an
          attacker's own second hop must not undo the revert with its own token
          (SEC-001). Earlier windows stay open, so an attacker's revert of a later
          change cannot void the owner's token.

        The address the account leaves again is told (SEC-004). Refused, with the
        token left unspent: the previous address now belongs to another account
        (422), the account is closed and queued for erasure (409, SEC-007).
        Unknown, spent and expired tokens answer the same 401.
        """
        token_hash = self._token_engine.hash_token(raw_token)
        change = self._email_change_repo.get_by_revert_token_hash(token_hash)
        now = datetime.now(UTC)
        if (
            change is None
            or change.key is None
            or change.status != "confirmed"
            or change.previous_email is None
            or change.revert_expires_at is None
            or change.revert_expires_at < now
        ):
            raise InvalidTokenError("email-change revert token")

        previous = str(change.previous_email)
        account = self._user_repo.get_or_raise(change.user_key)
        if not account.is_active:
            raise AccountBeingErasedError()
        holder = self._user_repo.get_by_email(previous)
        if holder is not None and holder.key != change.user_key:
            raise ValidationError("The previous email address is now used by another account.")
        # Single use, atomically: two reverts of one token, or a revert racing
        # another act on this request, cannot both proceed (SEC-001).
        if not self._email_change_repo.claim_status(change.key, "confirmed", "reverted", now.isoformat()):
            raise InvalidTokenError("email-change revert token")

        left_again = account.email
        # Later confirmations lose their revert link first — also one still in
        # flight, whose claim stamped confirmed_at (/code-review of #1893).
        if change.confirmed_at is not None:
            self._email_change_repo.supersede_confirmed_after(
                change.user_key, change.confirmed_at.isoformat(), now.isoformat()
            )
        # Compare-and-set on the address (/code-review of #1893): the reverts of
        # two chained changes, or a confirmation in flight, each read an address;
        # only the one whose read still holds writes. The loser gives its claim
        # back, so the owner's single-use token survives a lost race (409, retry).
        try:
            moved = self._user_repo.move_email(
                change.user_key,
                left_again,
                {
                    "email": previous,
                    "email_verified": True,
                    "email_confirmed_at": now.isoformat(),
                    "password_reset_token_hash": None,
                    "password_reset_expires": None,
                },
            )
        except DuplicateError as exc:
            self._email_change_repo.claim_status(change.key, "reverted", "confirmed", now.isoformat())
            raise ValidationError("The previous email address is now used by another account.") from exc
        except WriteConflictError:
            # A concurrent write held the address (1200): retryable, token kept.
            self._email_change_repo.claim_status(change.key, "reverted", "confirmed", now.isoformat())
            raise
        if moved is None:
            self._email_change_repo.claim_status(change.key, "reverted", "confirmed", now.isoformat())
            raise WriteConflictError("User", "the address changed while the revert ran; try the link again")
        user = moved
        self._refresh_token_repo.revoke_all_for_user(change.user_key)
        for pending in self._email_change_repo.list_pending_for_user(change.user_key):
            if pending.key:
                self._email_change_repo.claim_status(pending.key, "pending", "cancelled", now.isoformat())
        since = change.requested_at or change.confirmed_at or now
        dropped_links, revoked_keys = self._take_back_credentials_since(change.user_key, since)

        # Single use through the status: only a "confirmed" change reverts. The
        # hash is not nulled here — this repository merges, so a ``None`` would be
        # dropped (#1516); the R-07 task clears it with the window.
        change.status = "reverted"
        change.reverted_at = now
        self._email_change_repo.update(change.key, change)

        if left_again and left_again != previous:
            self._notify_address_left_by_revert(left_again, change.user_key)
        logger.info(
            "privacy_email_change_reverted",
            subject=self.log_subject(change.user_key),
            sign_in_links_dropped=dropped_links,
            api_keys_revoked=revoked_keys,
        )
        return user

    def _take_back_credentials_since(self, user_key: UserKey, since: datetime) -> tuple[int, int]:
        """Drop federated sign-in links and revoke API keys created at or after *since* (#1848).

        A takeover through the e-mail change can leave both behind: a Google/OIDC
        identity auto-linked to the hijacked (verified) address signs its holder
        in by ``sub`` without comparing the address again, and an API key reads and
        writes without any step-up. The local password is not a link to drop — the
        owner resets it. Older links and keys are the owner's own and stay.
        """
        dropped = 0
        if self._auth_provider_repo is not None:
            for link in self._auth_provider_repo.list_by_user(user_key):
                if link.key and link.provider != AuthProviderType.LOCAL and link.linked_at >= since:
                    self._auth_provider_repo.delete(link.key)
                    dropped += 1
        else:
            logger.warning("email_change_revert_links_unchecked", subject=self.log_subject(user_key))
        revoked = 0
        if self._api_key_repo is not None:
            for key in self._api_key_repo.list_by_user(user_key):
                if key.key and not key.revoked and key.created_at is not None and key.created_at >= since:
                    self._api_key_repo.revoke(key.key)
                    revoked += 1
        else:
            logger.warning("email_change_revert_api_keys_unchecked", subject=self.log_subject(user_key))
        return dropped, revoked

    def _notify_address_left_by_revert(self, address: str, user_key: str) -> None:
        """Tell the address a revert just moved the account off (security review of #1848, SEC-004).

        Fixed text only: the recipient may be the attacker or the owner's own
        second mailbox, and nothing a requester chose belongs in it.
        """
        body = (
            "<h2>Your Kamerplanter account moved back to its previous email address</h2>"
            "<p>The owner of the previous address used the link from the change notice to take the account "
            "back. This address no longer signs in to it, and every session was signed out.</p>"
            "<p>If you made the change and did not expect this, contact the operator of this Kamerplanter "
            "installation.</p>"
        )
        try:
            self._email_service.send_notification_email(
                to_email=address,
                subject="Kamerplanter — your account moved back to its previous email address",
                html_body=body,
            )
        except NotImplementedError:
            logger.warning("email_change_revert_notice_skipped", subject=self.log_subject(user_key))
        except Exception as exc:  # noqa: BLE001 - sent after the revert is committed
            logger.error(
                "email_change_revert_notice_failed",
                subject=self.log_subject(user_key),
                error_type=type(exc).__name__,
            )

    # ── Art. 17: erasure ───────────────────────────────────────────

    def request_erasure(
        self,
        user_key: UserKey,
        *,
        confirmation: StepUpConfirmation,
        authenticated_with_api_key: bool,
        client_ip: str | None,
    ) -> ErasureRequest:
        """Create an erasure request, soft-delete the user and revoke sessions.

        Hard-delete is scheduled the NFR-011 R-01 grace period into the future
        (``RETENTION_SOFT_DELETE_RETENTION_DAYS``, default 90). The actual
        deletion runs in a Celery task.

        The entry of both self-service routes, ``POST /privacy/erasure`` and
        ``DELETE /users/me`` (#1813). The step-up is the shared
        :class:`StepUpVerifier` (keyword-only, no defaults, so a new route cannot
        skip it): a signed-in session of a person, never an API key or a service
        account (403); the account's own e-mail typed back (422); the current
        password when the account has one (401) — throttled per account and
        address (429 ``STEP_UP_LOCKED``, #1816). A federated-only account confirms
        with the one-time code mailed to it (401 ``STEP_UP_CODE_REQUIRED`` without
        one, #1815); before #1815 the echo alone confirmed it.
        """
        self._refuse_in_light_mode()
        # #1843 — refused before the step-up is spent and before anything is
        # written. The account used to be closed at once, and a deployment that
        # cannot erase only failed later, in the daily beat: a locked-out subject
        # whose data nothing would remove. Same error shape as
        # :meth:`erase_account_now`; the process-bound derived-store checks
        # (reference index, pest prototypes) are left to the run, because the
        # grace-period erasure executes in the worker process, not this one.
        configuration_error = self._erasure_configuration_error(process_bound=False)
        if configuration_error is not None:
            raise FeatureNotConfiguredError("account_erasure", configuration_error)
        user = self._user_repo.get_or_raise(user_key)
        step_up = self._step_up_verifier.verify(
            user,
            action="account_erasure",
            target=None,
            echo_ok=echo_matches(confirmation.echo, user.email, case_insensitive=True),
            password=confirmation.password,
            code=confirmation.code,
            reauth_token=confirmation.reauth_token,
            authenticated_with_api_key=authenticated_with_api_key,
            client_ip=client_ip,
        )

        existing = self._erasure_repo.find_active_for_user(user_key)
        if existing is not None:
            # #1825 SEC-004: a request-time revocation that failed on the first
            # request is repeated when the subject asks again.
            self._revoke_personal_tenant_invitations(user_key)
            # #2166 — so is an organisation settlement that failed (it is best effort). Idempotent:
            # a settled organisation reads ``unaffected`` (the heir holds management) or is skipped
            # (already orphaned), so nothing is handed over or mailed twice.
            self._settle_organisations_at_request(user_key, now=datetime.now(UTC))
            raise ValidationError("An erasure request is already in progress.")

        now = datetime.now(UTC)
        erasure = self._new_erasure_request(
            user_key,
            now=now,
            hard_delete_at=self._retention.hard_delete_at(now),
            origin="self_service",
        )
        erasure.step_up = step_up
        created, created_here = self._create_scheduled_request(user_key, erasure)

        # Immediate effects: soft-delete the user and revoke all sessions.
        #
        # A *narrow* write (#1525 SCR-003). The full-model form read the user at the
        # top of this method, verified a bcrypt hash and created the erasure record
        # before writing — hundreds of milliseconds during which a parallel
        # `request_password_reset` could set `password_reset_token_hash`. Since
        # `ArangoUserRepository` became full-replace, writing the stale model back
        # would not just lose that value, it would **remove** the attribute.
        # `update_fields` re-reads the stored user inside the call.
        if user.key:
            self._user_repo.update_fields(user.key, {"is_active": False, "password_hash": None})
            self._refresh_token_repo.revoke_all_for_user(user.key)
        # REQ-025 AK-IE-06 — nobody joins the subject's personal tenant during
        # the grace. After the account is closed, so a failure here leaves a
        # recorded request and a closed account; the hard delete revokes again.
        self._revoke_personal_tenant_invitations(user_key)
        # #1824 Q-E1 — the other members of the personal tenant lose it with the
        # account; they hear of it now, with the whole grace left to export.
        if created_here:
            self._deliver_member_notice(created, now=now, delete_at=erasure.hard_delete_scheduled_at)
            # #2166 — the organisations are settled now, not at the hard delete up to 90 days later.
            # Only by the call that created the request: two concurrent requests would both read
            # the organisation before either wrote, and hand management over (audited, mailed) twice.
            self._settle_organisations_at_request(user_key, now=now)

        logger.info(
            "privacy_erasure_requested",
            subject=self.log_subject(user_key),
            erasure_key=created.key,
            hard_delete_at=erasure.hard_delete_scheduled_at,
        )
        # Hard-delete is performed by the daily beat task
        # ``retention.execute_scheduled_erasures`` (app/tasks/__init__.py).
        return created

    def _create_scheduled_request(self, user_key: UserKey, erasure: ErasureRequest) -> tuple[ErasureRequest, bool]:
        """Persist the self-service request under the per-subject key — one open record per account (#1843).

        ``find_active_for_user`` followed by an auto-keyed insert let two
        concurrent requests (``POST /privacy/erasure`` and ``DELETE /users/me``
        at once) each find none and create two open records for one account. The
        key is the deterministic one :meth:`_create_immediate_request` uses
        (#1767 SEC-003), so the second insert fails on the primary key; its
        caller is answered with the record the first one created — the request
        it asked for exists. A record under the key that is no longer open
        belongs to an erasure that already ran, and is refused.

        Returns the record and whether **this** call created it — only the
        creating call tells the other members of the personal tenant (#1824), so
        two concurrent requests mail them once.
        """
        key = self._erasure_engine.compute_request_key(user_key, self._tombstone_salt)
        try:
            return self._erasure_repo.create_with_key(erasure, key), True
        except (DuplicateError, WriteConflictError) as exc:
            existing = self._erasure_repo.get_by_key(key)
            if existing is None:
                # ``1200``: the other insert is not committed yet.
                raise WriteConflictError("ErasureRequest", "an erasure of this account is being requested") from exc
            if existing.user_key != user_key or existing.status == "completed":
                raise ValidationError("An erasure request is already in progress.") from exc
            return existing, False

    def _settle_organisations_at_request(self, user_key: UserKey, *, now: datetime) -> None:
        """Settle the subject's organisations when the erasure is requested (#2166, REQ-025 §3.1.3 rule 4).

        The account is closed at request time, so an organisation whose last ``management``
        holder it was had nobody able to administer it until the hard delete settled it
        (#2134) — up to ``RETENTION_SOFT_DELETE_RETENTION_DAYS`` later — and its members
        heard nothing. The settlement now runs here: the longest-serving lead takes over,
        or the organisation is orphaned into the tenant-deletion grace; the members are told.

        Nothing has to be restored on a withdrawal, because an account erasure request has
        none: there is no cancel route, the password hash is dropped with the request and the
        beat erases every due request whatever ``is_active`` says.

        Best effort towards the subject, like the member notice: the request and the closed
        account are already written, and :meth:`erase_account` runs the same idempotent
        settlement before its plan — it settles what failed here, and an organisation that
        lost its management again during the grace.
        """
        try:
            self._settle_organisations(user_key, now=now)
        except Exception as exc:  # noqa: BLE001 - the Art. 17 request stands; the hard delete settles again
            logger.error(
                "account_erasure.organisations_settlement_deferred",
                subject=self.log_subject(user_key),
                error_type=type(exc).__name__,
            )

    def _revoke_personal_tenant_invitations(self, user_key: UserKey) -> None:
        """REQ-025 AK-IE-06 — the one call both erasure entry points make when the erasure is requested."""
        tenant_service = self._tenant_service
        if tenant_service is None:  # pragma: no cover - refused by the configuration check
            raise FeatureNotConfiguredError("account_erasure", "No tenant service is wired.")
        tenant_service.revoke_invitations_into_personal_tenants_of(user_key)

    def _new_erasure_request(
        self,
        user_key: UserKey,
        *,
        now: datetime,
        hard_delete_at: datetime,
        origin: ErasureOrigin,
    ) -> ErasureRequest:
        """The erasure record every entry point persists — one shape, one inventory (#1767)."""
        return ErasureRequest(
            user_key=user_key,
            status="scheduled",
            origin=origin,
            requested_at=now,
            soft_deleted_at=now,
            hard_delete_scheduled_at=hard_delete_at,
            # De-duplicated: since REQ-050 one collection can carry several
            # anonymisation rules (plant_diary_entries has three user
            # references) and the confirmation lists categories, not rules.
            anonymized_collections=self._erasure_engine.anonymized_collection_names(),
            # REQ-025 AK-08a — the other half of the confirmation, off the same
            # inventory the erasure executes. It was declared on the model and
            # never filled, so the confirmation named no deleted category.
            deleted_collections=self._erasure_engine.deleted_collection_names(),
            # The third category (#1800): a record pseudonymised and retained under
            # its own period (R-04, R-06) rather than deleted or anonymised. Also
            # declared on the model and never filled before consent_records moved
            # out of deleted_collections — without this the confirmation would
            # simply drop the category instead of naming its new treatment.
            pseudonymized_collections=self._erasure_engine.pseudonymized_collection_names(),
            retained_reason=(
                "Harvest records (including quality assessments), treatment and inspection records are "
                "retained per CanG and PflSchG and will be pseudonymised. "
                "Your personal garden is deleted with everything in it, also when other people are members of it; "
                "they are notified when you request the deletion. Only a member who joins after the request keeps "
                "the garden, and what you entered in it stays for them, without your name. "
                "Diary entries in shared gardens stay with the plant record of their tenant; their author and "
                "AI-analysis references are anonymised (REQ-050 section 7.4)."
            ),
        )

    def erasure_preview(self, user_key: UserKey) -> list[PersonalTenantErasurePreview]:
        """The personal tenants an erasure of *user_key* takes with it, and how many others use each (AK-FK-06, #1824).

        Read-only. Scoped by construction to the tenants the account owns —
        the route passes the authenticated account, never a caller-chosen key.
        """
        tenant_service = self._tenant_service
        if tenant_service is None:  # pragma: no cover - the preview needs the same wiring as the erasure
            raise FeatureNotConfiguredError("account_erasure", "No tenant service is wired.")
        return tenant_service.personal_tenant_erasure_preview(user_key)

    def organisation_erasure_preview(self, user_key: UserKey) -> list[OrganisationErasurePreview]:
        """The organisations an erasure of *user_key* would change (#2134): last management, last member.

        Read-only and caller-scoped like :meth:`erasure_preview`; names the organisation and the
        outcome, never the members.
        """
        tenant_service = self._tenant_service
        if tenant_service is None:  # pragma: no cover - the preview needs the same wiring as the erasure
            raise FeatureNotConfiguredError("account_erasure", "No tenant service is wired.")
        return tenant_service.organisation_erasure_preview(user_key)

    def _deliver_member_notice(
        self,
        erasure: ErasureRequest,
        *,
        now: datetime,
        delete_at: datetime | None,
        immediate: bool = False,
        resend: bool = False,
    ) -> bool:
        """Tell the other members of the subject's personal tenants that those go with the account (#1824, #1960).

        Best effort towards the subject and **durable** on the request: the mail
        is sent after the account is closed, so one that cannot be sent never keeps
        the subject from exercising Art. 17 — but the outcome is written to the
        request, which the daily beat reads (:meth:`_send_pending_member_notices`).

        * every member told: ``members_notified_at`` and ``members_notified_count``
          are set — also with count 0 when nobody else uses the garden;
        * a member not reachable (no mail configured, SMTP failure, a failing read
          of the members): ``members_notice_failures`` is counted, the first
          attempt is stamped and an error is logged without the address; the
          members already told stay recorded (salted references, never an address)
          so the retry does not mail them twice.

        The text names neither the subject nor the garden — a personal tenant is
        named after its owner, so the name would identify them to people who may
        only know the garden — only the date (or that there is none), so the member
        can copy what they need in time. ``resend`` mails also the members told
        before: an administrator pulled the erasure forward, so the date they were
        given no longer holds.

        Returns ``True`` when nobody was left unmailed.
        """
        tenant_service = self._tenant_service
        if tenant_service is None:  # pragma: no cover - refused by the configuration check
            raise FeatureNotConfiguredError("account_erasure", "No tenant service is wired.")
        user_key = erasure.user_key
        body = self._member_notice_body(delete_at=delete_at, immediate=immediate)
        told = list(erasure.members_notified_pseudonyms)
        failures = 0
        sent = 0
        try:
            member_keys = tenant_service.other_active_members_of_personal_tenants_of(user_key)
        except Exception as exc:  # noqa: BLE001 - the request and the closed account are already written
            logger.error(
                "personal_tenant_erasure_notice_failed",
                subject=self.log_subject(user_key),
                stage="members",
                error_type=type(exc).__name__,
            )
            self._record_member_notice(erasure, now=now, told=told, failures=1, sent=0)
            return False
        for member_key in member_keys:
            reference = self.log_subject(member_key)
            # Without the log salt every member shares one reference: nobody can be skipped by it.
            dedupe = reference != UNAVAILABLE_LOG_SUBJECT
            if dedupe and reference in told and not resend:
                continue
            try:
                member = self._user_repo.get_by_key(member_key)
                if member is None or not member.email:
                    continue
                self._email_service.send_notification_email(
                    to_email=member.email,
                    subject="Kamerplanter — a shared personal garden will be deleted",
                    html_body=body,
                )
            except NotImplementedError:
                failures += 1
                logger.warning(
                    "personal_tenant_erasure_notice_not_sent", member=reference, reason="mail_not_configured"
                )
                continue
            except Exception as exc:  # noqa: BLE001 - never block an Art. 17 request on somebody else's mailbox
                failures += 1
                logger.error("personal_tenant_erasure_notice_failed", member=reference, error_type=type(exc).__name__)
                continue
            sent += 1
            if dedupe and reference not in told:
                told.append(reference)
        self._record_member_notice(erasure, now=now, told=told, failures=failures, sent=sent)
        return failures == 0

    @staticmethod
    def _member_notice_body(*, delete_at: datetime | None, immediate: bool) -> str:
        if immediate:
            # An administrator's deletion has no grace: say so rather than promise time.
            timing = "This is happening now; there was no grace period."
            advice = "Contact your administrator if you need anything from it."
        else:
            due = html.escape(f"on {delete_at.strftime('%Y-%m-%d')} (UTC)" if delete_at is not None else "shortly")
            timing = f"This will happen {due}."
            # The personal data export holds the member's own data, not the garden's sites, plants or diary
            # (docs: privacy guide) — so it is not offered as a way to keep them.
            advice = (
                "Data of the garden itself is not part of the personal data export, "
                "so copy anything you want to keep before then."
            )
        return (
            "<h2>A shared personal garden will be deleted</h2>"
            "<p>The owner of a personal garden you are a member of has asked Kamerplanter to delete their account. "
            "A personal garden is deleted together with its owner's account, including everything in it: "
            f"its sites, plants, diary entries and tasks. {timing}</p>"
            f"<p>{advice} Your own account is not affected.</p>"
        )

    def _record_member_notice(
        self, erasure: ErasureRequest, *, now: datetime, told: list[str], failures: int, sent: int
    ) -> None:
        """Write what the notice achieved onto the request (#1960); a failure to write is logged, never raised."""
        if erasure.key is None:
            return
        fields: dict[str, object] = {"members_notified_pseudonyms": told}
        if failures == 0:
            fields["members_notified_at"] = now
            fields["members_notified_count"] = max(len(told), erasure.members_notified_count or 0, sent)
            # Everybody is told: the references served the retry only. The record outlives the erasure by
            # years and must not keep a pseudonym of anybody else (they also are not exported or exposed).
            fields["members_notified_pseudonyms"] = []
        else:
            fields["members_notice_failures"] = erasure.members_notice_failures + 1
            if erasure.members_notice_first_attempt_at is None:
                fields["members_notice_first_attempt_at"] = now
        # The in-memory request is updated first: when the write below fails, this run still sees the
        # clock it started (the hold it computes), and the next run starts it again.
        for name, value in fields.items():
            setattr(erasure, name, value)
        try:
            self._erasure_repo.update_fields(erasure.key, _persistable(fields))
        except Exception as exc:  # noqa: BLE001 - the notice was sent; an unrecorded marker only means one more try
            logger.error(
                "personal_tenant_erasure_notice_unrecorded",
                subject=self.log_subject(erasure.user_key),
                error_type=type(exc).__name__,
            )

    def _member_notice_release_at(self, erasure: ErasureRequest) -> datetime | None:
        """The earliest moment the hard delete may run for the other members' sake (#1960); ``None``: not held.

        A request is held only when it is a scheduled self-service one — an
        administrator's immediate erasure tells the members it happens now and
        waits for nobody, and the cleanup of an unverified account is told and erased
        in one run (#1992). For a request that was told the wait counts from that notice
        (so a request told at request time, whose hard delete is months away, is
        not delayed at all, and one told by the beat — it predates #1960 or its
        first mail failed — is erased one wait later); with nobody to tell there is
        nothing to wait for. A request whose notice could not be delivered waits one
        interval from the first attempt and then goes ahead: the Art. 17 duty is not
        hostage to somebody else's mailbox. A request the notice pass has not reached
        (it was not selected, or the pass failed) starts that clock itself in
        :meth:`_member_notice_holds`, so the hold is bounded for every state.
        """
        if erasure.origin != "self_service" or erasure.immediate_erasure:
            return None
        wait = self._retention.erasure_member_notice_wait
        if erasure.members_notified_at is not None:
            if erasure.members_notified_count == 0:
                return None
            return erasure.members_notified_at + wait
        if erasure.members_notice_first_attempt_at is not None:
            return erasure.members_notice_first_attempt_at + wait
        return None

    def _member_notice_holds(self, erasure: ErasureRequest, now: datetime, *, notice_pass_ran: bool) -> bool:
        """True while the hard delete of *erasure* waits for the members to have had their notice (#1960).

        ``notice_pass_ran`` — the beat's notice pass listed the open requests this
        run. A request it did list has been told or tried by now; when the pass
        could not run (its query failed) a never-told request is **held** and its
        clock started here, so the hold is bounded by one wait and the operator
        hears of it, instead of the garden going without a word or being held
        for ever.
        """
        if self._tenant_service is None:
            # Nothing wired that could erase a personal tenant, so nobody to wait for (the configuration
            # check refuses the real erasure without it).
            return False
        never_told_or_tried = erasure.members_notified_at is None and erasure.members_notice_first_attempt_at is None
        if (
            never_told_or_tried
            and not notice_pass_ran
            and erasure.origin == "self_service"
            and not erasure.immediate_erasure
        ):
            logger.error("personal_tenant_erasure_notice_unattempted", erasure_key=erasure.key)
            self._record_member_notice(
                erasure, now=now, told=list(erasure.members_notified_pseudonyms), failures=1, sent=0
            )
        release_at = self._member_notice_release_at(erasure)
        if release_at is None:
            return False
        if release_at <= now:
            if erasure.members_notified_at is None:
                # The notice never got through for the whole wait; the duty goes ahead, loudly.
                logger.error(
                    "personal_tenant_erasure_notice_given_up",
                    erasure_key=erasure.key,
                    failures=erasure.members_notice_failures,
                )
            return False
        logger.info(
            "retention.erasure.held_for_member_notice",
            erasure_key=erasure.key,
            release_at=release_at.isoformat(),
        )
        return True

    def _send_pending_member_notices(self, now: datetime) -> bool:
        """The beat's first step: tell the members of every open request nobody told yet (#1960).

        Covers a request scheduled before #1824 (no marker at all) and one whose
        notice failed at request time; both are selected whether they are due or
        still in their grace, so the members get the longest possible time. The
        date they are given is the earliest the hard delete can then run. One
        request failing never stops the others. Returns whether the pass could list
        the open requests at all (``False``: its query failed).
        """
        if self._tenant_service is None:
            return True
        wait = self._retention.erasure_member_notice_wait
        try:
            pending = self._erasure_repo.list_open_without_member_notice()
        except Exception as exc:  # noqa: BLE001 - a failing notice query must not stop the erasures themselves
            logger.error("personal_tenant_erasure_notice_query_failed", error_type=type(exc).__name__)
            return False
        for erasure in pending:
            if erasure.key is None or self._erasure_engine.is_tombstone(erasure.user_key):
                continue
            due = erasure.hard_delete_scheduled_at
            earliest = max(due, now + wait) if due is not None else now + wait
            try:
                self._deliver_member_notice(erasure, now=now, delete_at=earliest)
            except Exception as exc:  # noqa: BLE001 - one request must not stop the beat
                logger.error(
                    "personal_tenant_erasure_notice_failed",
                    subject=self.log_subject(erasure.user_key),
                    stage="beat",
                    error_type=type(exc).__name__,
                )
                # Counted and stamped, so the request is held one wait and not erased unattempted.
                self._record_member_notice(
                    erasure, now=now, told=list(erasure.members_notified_pseudonyms), failures=1, sent=0
                )
        return True

    async def erase_account_now(
        self,
        user_key: UserKey,
        *,
        origin: ErasureOrigin,
        now: datetime | None = None,
        step_up: ErasureStepUp | None = None,
        requested_by_subject: str | None = None,
    ) -> ErasureRequest | None:
        """Erase an account at once, with the same record, gate and retry as Art. 17 (#1767).

        The entry of the platform-admin ``DELETE /admin/platform/users/{key}``
        and the unverified-account cleanup. Until #1767 both called
        :meth:`erase_account` and discarded its report: no ``unreached`` gate, no
        persisted proof, and a failure left nothing that would retry it
        (GDPR-004). They now run exactly the self-service finalisation:

        1. **Refuse before touching anything** when the deployment cannot
           erase (executor, tombstone salt, a derived index) — nothing is
           created, nothing is changed (#1666 / #1753).
        2. **Persist the request** — the user's open request is reused (its
           due date pulled to now), otherwise one is created with ``origin``.
        3. **Deactivate and revoke** (SEC-003): the account can no longer
           authenticate, so no session writes new data between the storage
           phases and the ArangoDB plan that the run would then miss.
        4. **Claim and finalise** through :meth:`_finalize_erasure`: ``completed``
           only when the report accounts for every declared step, otherwise
           ``partially_completed`` with a backoff that the daily beat retries.
           A request another run holds is refused (409), never run twice.

        ``unverified_cleanup`` leaves a request in its backoff window to the
        beat; ``platform_admin`` is an explicit operator act and retries at once.

        Returns:
            The request, ``completed`` — or, for a cleanup inside the backoff,
            the untouched open request; ``None`` when the cleanup finds the
            account verified (or gone) by now and leaves it alone.

        Raises:
            FeatureNotConfiguredError: the deployment cannot erase (HTTP 503).
            WriteConflictError: another run holds the request (HTTP 409).
            ErasureIncompleteError: the run left a declared step unreached; the
                request is recorded and retried (HTTP 500).
            ValueError: ``user_key`` is empty or blank.
            Exception: whatever the run raised, after the failed attempt was
                recorded on the request.
        """
        now = now or datetime.now(UTC)
        erasure, deferred = self._open_immediate_erasure(
            user_key,
            origin=origin,
            now=now,
            step_up=step_up,
            requested_by_subject=requested_by_subject,
            refuse_while_held=False,
        )
        if erasure is None or deferred:
            return erasure
        await self._finalize_erasure(erasure, now, raise_on_failure=True)
        return erasure

    def _open_immediate_erasure(
        self,
        user_key: UserKey,
        *,
        origin: ErasureOrigin,
        now: datetime,
        step_up: ErasureStepUp | None,
        requested_by_subject: str | None,
        refuse_while_held: bool,
    ) -> tuple[ErasureRequest | None, bool]:
        """Record, close and announce an immediate erasure — everything before the run (#1949).

        Steps 1-3 of :meth:`erase_account_now` plus the member notice: refuse a
        deployment that cannot erase, persist the request, close the account
        (deactivate, revoke sessions, revoke invitations), tell the other members
        and mark the request immediate. Bounded work (a handful of writes and the
        notice mails), so the admin route runs it in the request and hands the
        erasure itself to a worker (:meth:`run_account_erasure_task`), while
        :meth:`erase_account_now` follows it with the run in-process.

        ``refuse_while_held`` (the asynchronous admin entry) answers a request a live
        run holds with 409 *before* the account is touched — the claim that
        decided this at the end of the old synchronous run now lives in the worker.

        Returns ``(request, deferred)``: ``deferred`` is a cleanup request still in
        its backoff, left to the beat; ``(None, False)`` is a cleanup candidate that is
        verified, demoted or gone.
        """
        if not user_key or not user_key.strip():
            msg = "erase_account_now needs a user key; refusing to erase with an empty one"
            raise ValueError(msg)
        configuration_error = self._erasure_configuration_error() or self._derived_index_configuration_error()
        if configuration_error is not None:
            raise FeatureNotConfiguredError("account_erasure", configuration_error)

        erasure = self._erasure_repo.find_active_for_user(user_key)
        if refuse_while_held and erasure is not None and self._erasure_held_by_a_live_run(erasure, now):
            raise WriteConflictError("ErasureRequest", "an erasure of this account is already running")
        if erasure is not None and origin == "unverified_cleanup" and self._erasure_deferred(erasure, now):
            return erasure, True
        if origin == "unverified_cleanup" and erasure is None:
            # The cleanup's candidate list is a snapshot; somebody who confirmed
            # their address since is not an abandoned registration (#1767 review).
            user = self._user_repo.get_by_key(user_key)
            # A demoted account (an admin lowered ``email_verified``, #1992) is established, not abandoned.
            # An account that ever signed in is in use, whatever ``email_verified`` says (#2010):
            # the widened selector reads ``last_login_at`` at selection time; this is the same check
            # again at erasure time.
            if (
                user is None
                or user.email_verified
                or user.email_verified_lowered_at is not None
                or user.last_login_at is not None
            ):
                return None, False

        # The request first, so a failure after the account is closed still
        # leaves a duty the beat retries (#1767 review SEC-D).
        newly_requested = erasure is None
        if erasure is None:
            erasure = self._create_immediate_request(
                user_key, now=now, origin=origin, step_up=step_up, requested_by_subject=requested_by_subject
            )
        elif step_up is not None and erasure.key is not None and erasure.requested_by_subject is None:
            # An admin erasing an account whose own request is still open: the
            # record now also names the admin act that pulled it forward (#1814).
            # Written once: a repeated request (#1949) must not replace the proof of the admin
            # who asked first.
            self._erasure_repo.update_fields(
                erasure.key, {"step_up": step_up, "requested_by_subject": requested_by_subject}
            )
            erasure.step_up, erasure.requested_by_subject = step_up, requested_by_subject
        pulled_forward = erasure.hard_delete_scheduled_at is None or erasure.hard_delete_scheduled_at > now
        if erasure.key is not None and pulled_forward:
            # A self-service request still in its grace: the beat must be able
            # to retry it at once if this run fails.
            self._erasure_repo.update_fields(erasure.key, _persistable({"hard_delete_scheduled_at": now}))
            erasure.hard_delete_scheduled_at = now

        # SEC-003 — closed before anything is removed: no session can write new
        # data between the storage phases and the ArangoDB plan.
        self._user_repo.update_fields(user_key, {"is_active": False, "password_hash": None})
        self._refresh_token_repo.revoke_all_for_user(user_key)
        # REQ-025 AK-IE-06 — at request time, like the self-service entry.
        self._revoke_personal_tenant_invitations(user_key)
        if newly_requested or pulled_forward or erasure.members_notified_at is None:
            # #1824 — no grace here, so "before the deletion" is as early as the
            # request: right before the run below. A self-service request pulled
            # forward was told a later date at its own request time (#1961: that date
            # no longer holds, so they are told again, now); one never told at all
            # (#1960) is told now. The unverified cleanup is told too (#1992): an unverified account
            # rarely has a shared garden, but "rarely" is not "never" — with nobody else the notice
            # records count 0 and sends nothing.
            self._deliver_member_notice(
                erasure,
                now=now,
                delete_at=now,
                immediate=True,
                # Told a later date at request time: that date no longer holds, so tell them again. A
                # retry of an immediate run whose first notice only partly got through skips the members
                # already told (the dedupe of a request nobody finished telling).
                resend=pulled_forward and erasure.members_notified_at is not None,
            )
        if erasure.key is not None and not erasure.immediate_erasure:
            # #1961 — an administrator's erasure waits for nobody: neither this run nor a retry of it by
            # the beat is held for the notice wait of a self-service request (#1960). Written only now,
            # after the notice: a failure before it leaves a request the beat still tells and holds,
            # never one it erases without a word.
            self._erasure_repo.update_fields(erasure.key, {"immediate_erasure": True})
            erasure.immediate_erasure = True

        logger.info(
            "erasure.immediate_requested",
            erasure_key=erasure.key,
            origin=origin,
            subject=self.log_subject(user_key),
        )
        return erasure, False

    async def erase_account_by_admin(
        self,
        user_key: UserKey,
        *,
        requester: User,
        confirmation: StepUpConfirmation,
        authenticated_with_api_key: bool,
        client_ip: str | None,
        now: datetime | None = None,
    ) -> ErasureRequest | None:
        """A platform admin erases another account at once, in-process — with a step-up (#1814).

        The synchronous form of the admin erasure: the authorisation of
        :meth:`_authorize_admin_erasure`, then :meth:`erase_account_now`, whose
        record carries the step-up and the admin as a salted reference. The route
        ``DELETE /admin/platform/users/{key}`` no longer uses it (#1949 — it runs
        :meth:`request_account_erasure_by_admin`); it stays for callers that need
        the finished erasure (an operator script, the unit tier).
        """
        step_up, requested_by = self._authorize_admin_erasure(
            user_key,
            requester=requester,
            confirmation=confirmation,
            authenticated_with_api_key=authenticated_with_api_key,
            client_ip=client_ip,
        )
        return await self.erase_account_now(
            user_key,
            origin="platform_admin",
            now=now,
            step_up=step_up,
            requested_by_subject=requested_by,
        )

    def request_account_erasure_by_admin(
        self,
        user_key: UserKey,
        *,
        requester: User,
        confirmation: StepUpConfirmation,
        authenticated_with_api_key: bool,
        client_ip: str | None,
        now: datetime | None = None,
    ) -> ErasureRequest:
        """Accept an admin's erasure of another account: record, close, tell, dispatch (#1949).

        The entry of ``DELETE /admin/platform/users/{key}`` since #1949 (breaking:
        ``204`` -> ``202`` with a body). Everything that must be decided *before the
        account is closed* stays synchronous and keeps its answer — 403 (own account,
        no platform membership, an API key), 422 (echo), 401 (step-up), 429 (locked),
        404 (no such account), 503 (the deployment cannot erase — nothing changed),
        409 (a live run holds the request) — then :meth:`_open_immediate_erasure`
        persists the request, deactivates the account, revokes sessions and tells the
        other members; the erasure itself (object storage, the personal tenants in
        bounded batches with their heartbeat, the ArangoDB plan) runs in a Celery
        task (:meth:`run_account_erasure_task`). A failed run is recorded on the
        request (``partially_completed``, backoff) and retried by the daily beat —
        visible through ``GET /admin/platform/erasures/{key}`` — it is no longer an
        HTTP answer. "Immediate, no grace" is unchanged: the members are told now.

        Idempotent: a repeated request re-dispatches the open request, never creates a
        second one, and a request a live run holds is refused with 409.
        """
        now = now or datetime.now(UTC)
        step_up, requested_by = self._authorize_admin_erasure(
            user_key,
            requester=requester,
            confirmation=confirmation,
            authenticated_with_api_key=authenticated_with_api_key,
            client_ip=client_ip,
        )
        erasure, _ = self._open_immediate_erasure(
            user_key,
            origin="platform_admin",
            now=now,
            step_up=step_up,
            requested_by_subject=requested_by,
            refuse_while_held=True,
        )
        if erasure is None or erasure.key is None:  # pragma: no cover - only the cleanup origin returns None
            raise NotFoundError("ErasureRequest", user_key)
        self._dispatch_account_erasure(erasure.key)
        return erasure

    def _dispatch_account_erasure(self, erasure_key: str) -> None:
        """Enqueue the worker that runs the accepted erasure *erasure_key* (#1949).

        Lazy import — the task module imports the dependency wiring that imports this
        service. A broker outage must not undo the closed account or fail the request:
        the request stays open with ``hard_delete_scheduled_at`` already due, so the
        daily ``retention.execute_scheduled_erasures`` beat claims and runs it (the
        same recovery as a crashed worker, and as for the tenant erasure).
        """
        try:
            from app.tasks.retention_tasks import run_account_erasure

            # A short, bounded publish retry: an unreachable broker must not hold the request thread.
            run_account_erasure.apply_async(
                (erasure_key,), retry=True, retry_policy={"max_retries": 1, "interval_start": 0, "interval_max": 1}
            )
            logger.info("account_erasure.dispatched", erasure_key=erasure_key)
        except Exception as exc:  # noqa: BLE001 - a broker outage is survivable, the beat retries
            logger.error("account_erasure.dispatch_failed", erasure_key=erasure_key, error_type=type(exc).__name__)

    async def run_account_erasure_task(self, erasure_key: str, now: datetime | None = None) -> dict[str, str]:
        """Run the accepted account erasure *erasure_key* names, as the Celery worker (#1949).

        Claims the request atomically in :meth:`_finalize_erasure` — a second dispatch,
        the daily beat and a still-live run all find the claim held and do nothing —
        then runs the same erasure as every other path. Never raises for a failed run:
        the failure is recorded on the request (backoff) and the beat retries it, so
        the broker does not redeliver an erasure the request already retries.
        """
        now = now or datetime.now(UTC)
        erasure = self._erasure_repo.get_by_key(erasure_key)
        if erasure is None or erasure.status == "completed":
            return {"erasure_key": erasure_key, "outcome": "nothing_to_do"}
        if not erasure.immediate_erasure:
            # Fail closed (#1949 review SEC-001): only a request that was opened as an immediate erasure
            # is this task's to run. A self-service request in its grace period has its own due date,
            # notice wait and undo; a message naming its key must not erase the account early.
            logger.error("account_erasure.run_refused_not_immediate", erasure_key=erasure_key)
            return {"erasure_key": erasure_key, "outcome": "not_immediate"}
        configuration_error = self._erasure_configuration_error() or self._derived_index_configuration_error()
        if configuration_error is not None:
            logger.error("account_erasure.run_not_configured", erasure_key=erasure_key, reason=configuration_error)
            return {"erasure_key": erasure_key, "outcome": "held"}
        finished = await self._finalize_erasure(erasure, now, raise_on_failure=False)
        return {"erasure_key": erasure_key, "outcome": "completed" if finished else erasure.status}

    def get_erasure_for_admin(self, erasure_key: str) -> ErasureRequest:
        """Return one erasure request for the platform-admin status read (#1949).

        The route is guarded by ``require_platform_admin``; this is the read behind
        the 202 the admin deletion answers, so an administrator can see a run that
        ended ``partially_completed`` instead of a 500. Unknown keys read as not found.
        """
        return self._erasure_repo.get_or_raise(erasure_key)

    def _authorize_admin_erasure(
        self,
        user_key: UserKey,
        *,
        requester: User,
        confirmation: StepUpConfirmation,
        authenticated_with_api_key: bool,
        client_ip: str | None,
    ) -> tuple[ErasureStepUp, str]:
        """Refuse unless *requester* may erase *user_key* now; returns the step-up record and the admin reference.

        Checked here, not at the router, so the rule cannot drift from the route (the
        arguments are keyword-only without defaults for that reason):

        1. not the requester's own account (403) — that is the self-service path;
        2. the requester is a platform admin *by the stored membership* (an active
           ``lead`` membership in the ``platform`` tenant), not by the router's say (403);
        3. the shared :class:`StepUpVerifier`: a signed-in session of a person,
           never an API key (403); the **target's** e-mail typed back (422); the
           **admin's own** current password when the admin has one, the code
           mailed to the admin when not (401, #1815), throttled per admin and
           address (429, #1816).
        """
        self._refuse_in_light_mode()
        if requester.key == user_key:
            raise ForbiddenError("You cannot delete your own account from the admin panel.")
        self._require_platform_admin_membership(requester)
        target = self._user_repo.get_or_raise(user_key)
        step_up = self._step_up_verifier.verify(
            requester,
            action="admin_account_erasure",
            # #1884 — a factor obtained to erase this account confirms this one only.
            target=user_key,
            echo_ok=echo_matches(confirmation.echo, target.email, case_insensitive=True),
            password=confirmation.password,
            code=confirmation.code,
            reauth_token=confirmation.reauth_token,
            authenticated_with_api_key=authenticated_with_api_key,
            client_ip=client_ip,
        )
        requested_by_ref = self.log_subject(requester.key or "")
        logger.info(
            "erasure.admin_authorized",
            subject=self.log_subject(user_key),
            requested_by_subject=requested_by_ref,
            step_up=step_up,
        )
        return step_up, requested_by_ref

    def _refuse_in_light_mode(self) -> None:
        """No account erasure through a request in light mode (review SEC-003).

        A light-mode installation has one account, the system user every request
        resolves to without authentication (REQ-027), and its address is public in
        the seed. Before #1815 the echo alone confirmed an account without a
        password, so an erasure request here would have let anyone who reaches the
        instance schedule the erasure of the installation itself; the refusal
        stays, because the installation account is not a person's to erase.
        """
        if self._light_mode:
            raise ForbiddenError("The account of a light-mode installation cannot be erased.")

    def _require_platform_admin_membership(self, requester: User) -> None:
        """Refuse unless the stored membership proves a platform admin (fail closed without a repo)."""
        membership = (
            self._membership_repo.get_by_user_and_tenant(requester.key or "", _PLATFORM_TENANT_KEY)
            if self._membership_repo is not None
            else None
        )
        if not (membership and membership.is_active and membership.role == TenantRole.LEAD):
            raise ForbiddenError("Platform admin role required.")

    def _create_immediate_request(
        self,
        user_key: UserKey,
        *,
        now: datetime,
        origin: ErasureOrigin,
        step_up: ErasureStepUp | None = None,
        requested_by_subject: str | None = None,
    ) -> ErasureRequest:
        """Create the immediate request under a per-subject key, or refuse (#1767 SEC-003).

        Keyed by a salted, domain-separated hash of the subject
        (:meth:`ErasureEngine.compute_request_key`) — deterministic, so two
        callers that both found no open request cannot create two and run the
        erasure twice (the second insert fails on the key and is answered like
        a held claim), and deliberately **not** the audit tombstone, so the key
        cannot link the subject to its pseudonymised audit rows.
        """
        key = self._erasure_engine.compute_request_key(user_key, self._tombstone_salt)
        request = self._new_erasure_request(user_key, now=now, hard_delete_at=now, origin=origin)
        request.step_up = step_up
        request.requested_by_subject = requested_by_subject
        try:
            return self._erasure_repo.create_with_key(request, key)
        except (DuplicateError, WriteConflictError) as exc:
            raise WriteConflictError("ErasureRequest", "an erasure of this account is already running") from exc

    def get_erasure_status(self, user_key: UserKey, erasure_key: str) -> ErasureRequest:
        """Return an erasure request, enforcing ownership.

        #1662 SCR-010 — this took only the key, so any authenticated user could
        read another subject's Art. 17 record (status, timestamps,
        ``retained_reason``, the deleted-collection lists) by enumerating keys.
        Foreign ownership reads as *not found*, word for word like the export
        route, so the response is not an existence oracle either.
        """
        erasure = self._erasure_repo.get_or_raise(erasure_key)
        if erasure.user_key != user_key:
            raise NotFoundError("ErasureRequest", erasure_key)
        return erasure

    # ── Art. 18: processing restriction ────────────────────────────

    def restrict_processing(
        self,
        user_key: UserKey,
        scope: str,
        reason: RestrictionReason,
        notes: str | None = None,
    ) -> ProcessingRestriction:
        existing = self._restriction_repo.get_by_user_and_scope(user_key, scope)
        if existing is not None and existing.lifted_at is None:
            raise DuplicateError("ProcessingRestriction", "scope", scope)

        restriction = ProcessingRestriction(
            user_key=user_key,
            scope=scope,
            reason=reason,
            notes=notes,
        )
        created = self._restriction_repo.create(restriction)
        logger.info(
            "privacy_restriction_created",
            subject=self.log_subject(user_key),
            scope=scope,
            reason=reason,
        )
        return created

    def lift_restriction(
        self,
        user_key: UserKey,
        restriction_key: str,
    ) -> ProcessingRestriction:
        restriction = self._restriction_repo.get_by_key(restriction_key)
        if restriction is None or restriction.user_key != user_key:
            raise NotFoundError("ProcessingRestriction", restriction_key)
        if restriction.lifted_at is not None:
            return restriction

        restriction.lifted_at = datetime.now(UTC)
        if restriction.key:
            updated = self._restriction_repo.update(restriction.key, restriction)
            logger.info(
                "privacy_restriction_lifted",
                subject=self.log_subject(user_key),
                restriction_key=restriction.key,
            )
            return updated
        return restriction

    def list_restrictions(self, user_key: UserKey) -> list[ProcessingRestriction]:
        return self._restriction_repo.list_by_user(user_key)

    # ── Art. 21: objection ─────────────────────────────────────────

    def object_to_processing(
        self,
        user_key: UserKey,
        purpose: str,
        reason: str,
    ) -> ProcessingRestriction:
        """Create a restriction with reason='objection_pending' (Art. 21)."""
        restriction = ProcessingRestriction(
            user_key=user_key,
            scope=purpose,
            reason="objection_pending",
            notes=reason,
        )
        # Allow overlapping objections — but enforce the unique scope index by
        # bumping a numeric suffix if the scope already exists.
        existing = self._restriction_repo.get_by_user_and_scope(user_key, purpose)
        if existing is not None and existing.lifted_at is None:
            raise DuplicateError("ProcessingRestriction", "scope", purpose)
        created = self._restriction_repo.create(restriction)
        logger.info(
            "privacy_objection_filed",
            subject=self.log_subject(user_key),
            purpose=purpose,
        )
        return created

    # ── Consent management ─────────────────────────────────────────

    def list_consents(self, user_key: UserKey) -> list[ConsentWithPurpose]:
        """Return all known purposes annotated with the user's consent state."""
        records_by_purpose = {record.purpose: record for record in self._consent_repo.list_by_user(user_key)}
        results: list[ConsentWithPurpose] = []
        for purpose in self._consent_engine.get_all_purposes():
            record = records_by_purpose.get(purpose.key)
            granted = purpose.required or (record is not None and record.granted)
            results.append(
                ConsentWithPurpose(
                    purpose=purpose.key,
                    label=purpose.label_en,
                    description=purpose.description_en,
                    legal_basis=purpose.legal_basis,
                    required=purpose.required,
                    granted=granted,
                    granted_at=record.granted_at if record else None,
                    revoked_at=record.revoked_at if record else None,
                    consent_version=record.consent_version if record else None,
                    purpose_version=purpose.version,
                )
            )
        return results

    def grant_consent(
        self,
        user_key: UserKey,
        purpose: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
        *,
        shown_version: str | None = None,
    ) -> ConsentRecord:
        version = self._consent_engine.current_version(purpose)
        if version is None:
            raise ValidationError(f"Unknown processing purpose: '{purpose}'.")
        # REQ-025 v1.42: the grant refers to the text the page showed. Required where the
        # browser decides by the version (BROWSER_READ_PURPOSES), checked wherever it is sent.
        checked = self._consent_engine.requires_shown_version(purpose) or shown_version is not None
        if checked and shown_version != version:
            raise ConsentTextOutdatedError(purpose, shown=shown_version, current=version)

        now = datetime.now(UTC)
        existing = self._consent_repo.get_by_user_and_purpose(user_key, purpose)
        if existing is not None and existing.key:
            existing.granted = True
            existing.granted_at = now
            existing.revoked_at = None
            existing.ip_address = ip_address
            existing.user_agent = user_agent
            # NFR-011 R-04a (#1800): a re-grant writes a new IP (or clears it) on the
            # existing record. Without resetting the anonymisation stamp here, a
            # purpose granted, anonymised after 7 days, then revoked and granted
            # again would carry the *new* IP under an ``ip_anonymized_at`` from the
            # *previous* one — the new address would never be anonymised at all,
            # since ``anonymize_consent_ips`` only selects ``ip_anonymized_at == null``.
            existing.ip_anonymized_at = None
            # REQ-025 v1.41: the grant refers to the text shown now, never to the
            # one an earlier grant on this record was given to.
            existing.consent_version = version
            updated = self._consent_repo.update(existing.key, existing)
            logger.info("privacy_consent_granted", subject=self.log_subject(user_key), purpose=purpose)
            return updated

        record = ConsentRecord(
            user_key=user_key,
            purpose=purpose,
            granted=True,
            granted_at=now,
            ip_address=ip_address,
            user_agent=user_agent,
            consent_version=version,
        )
        created = self._consent_repo.create(record)
        logger.info("privacy_consent_granted", subject=self.log_subject(user_key), purpose=purpose)
        return created

    def revoke_consent(self, user_key: UserKey, purpose: str) -> ConsentRecord:
        errors = self._consent_engine.validate_consent_change(purpose, grant=False)
        if errors:
            raise ValidationError("; ".join(errors))

        # Known after the validation above; the revoke refers to the text shown now.
        version = self._consent_engine.current_version(purpose) or "1.0"
        existing = self._consent_repo.get_by_user_and_purpose(user_key, purpose)
        if existing is None or existing.key is None:
            # Idempotent: revoking an unknown record creates a revoked stub.
            record = ConsentRecord(
                user_key=user_key,
                purpose=purpose,
                granted=False,
                revoked_at=datetime.now(UTC),
                consent_version=version,
            )
            created = self._consent_repo.create(record)
            logger.info("privacy_consent_revoked", subject=self.log_subject(user_key), purpose=purpose)
            return created

        existing.granted = False
        existing.revoked_at = datetime.now(UTC)
        existing.consent_version = version
        updated = self._consent_repo.update(existing.key, existing)
        logger.info("privacy_consent_revoked", subject=self.log_subject(user_key), purpose=purpose)
        return updated

    # ── Privacy policy (public) ────────────────────────────────────

    def get_privacy_policy(self) -> PrivacyPolicyInfo:
        """Return the static privacy-policy snapshot (no auth required)."""
        purposes = self._consent_engine.get_all_purposes()

        retention = [
            RetentionCategoryInfo(
                category="account_data",
                description="Profile, email and authentication records",
                retention_period=(
                    "Until account deletion; deleted "
                    f"{self._retention.hard_delete_after_days} days after a self-service erasure request "
                    "(NFR-011 R-01)."
                ),
                rule_id="R-01",
                latest_deletion_point=(
                    f"At the daily 04:00 UTC run after the {self._retention.hard_delete_after_days}-day period "
                    f"has elapsed: at the latest {self._retention.hard_delete_after_days + 1} days after the "
                    "erasure request. The request itself takes effect immediately; the period only holds the "
                    "remaining record."
                ),
                enforcement_status="enforced",
            ),
            RetentionCategoryInfo(
                category="harvest_records",
                description="Harvest documentation (CanG)",
                retention_period="5 years (anonymised after deletion).",
                rule_id="R-16",
                latest_deletion_point=(
                    "Rows kept after a tenant deletion: removed by the daily 04:45 UTC run, at the latest "
                    f"{self._retention.legal_retention_years('R-16')} years and 1 day after the harvest date. "
                    "Records of an existing tenant are not "
                    "deleted automatically (statutory minimum only)."
                ),
                enforcement_status="partial",
            ),
            RetentionCategoryInfo(
                category="treatment_records",
                description="Plant-protection and treatment records (PflSchG)",
                retention_period="3 years (anonymised after deletion).",
                rule_id="R-17",
                latest_deletion_point=(
                    "Rows kept after a tenant deletion: removed by the daily 04:45 UTC run, at the latest "
                    f"{self._retention.legal_retention_years('R-17')} years and 1 day after the application date. "
                    "Records of an existing tenant are not "
                    "deleted automatically (statutory minimum only)."
                ),
                enforcement_status="partial",
            ),
            RetentionCategoryInfo(
                category="inspection_records",
                description="Inspection records (PflSchG)",
                retention_period="3 years (anonymised after deletion).",
                rule_id="R-18",
                latest_deletion_point=(
                    "Rows kept after a tenant deletion: removed by the daily 04:45 UTC run, at the latest "
                    f"{self._retention.legal_retention_years('R-18')} years and 1 day after the inspection date. "
                    "Records of an existing tenant are not "
                    "deleted automatically (statutory minimum only)."
                ),
                enforcement_status="partial",
            ),
            RetentionCategoryInfo(
                category="unverified_accounts",
                description="Accounts whose email address was never confirmed",
                retention_period=(
                    f"Deleted {self._retention.unverified_account_days} days after registration "
                    "if not confirmed (NFR-011 R-02)."
                ),
                rule_id="R-02",
                latest_deletion_point=(
                    f"At the daily 03:10 UTC cleanup run after the "
                    f"{self._retention.unverified_account_days}-day period has elapsed: at the latest "
                    f"{self._retention.unverified_account_days + 1} days after registration."
                ),
                # #2010: a locally registered account is only reached once the operator released the run.
                enforcement_status="enforced" if self._retention.unverified_local_reap_enabled else "partial",
                exception_note=(
                    "An account with a linked login provider (e.g. Google, GitHub, OIDC) is never removed by this "
                    "rule, whether or not its e-mail address was confirmed: its owner can still sign in. "
                    "An account whose registration time is missing or unreadable is likewise never removed by "
                    "this rule (it is counted and reported to the operator instead)."
                    + (
                        ""
                        if self._retention.unverified_local_reap_enabled
                        else " An account registered with a password and never confirmed is, for now, counted but "
                        "not yet removed: the operator has to release that step first."
                    )
                ),
            ),
            RetentionCategoryInfo(
                category="ip_addresses",
                # Sessions only: ``anonymize_old_ips`` walks ``refresh_tokens``.
                # The IP recorded with a consent grant has its own category below
                # (R-04a, #1800) and its own task (``anonymize_consent_ips``); this
                # text must not promise a period that entry does not cover
                # (#1773 review GDPR-005).
                description="IP addresses of login sessions",
                retention_period=f"Anonymised after {self._retention.ip_anonymisation_after_days} days (NFR-011 R-03).",
                rule_id="R-03",
                latest_deletion_point=(
                    f"At the daily 03:20 UTC anonymisation run after the "
                    f"{self._retention.ip_anonymisation_after_days}-day period has elapsed: at the latest "
                    f"{self._retention.ip_anonymisation_after_days + 1} days after the session was issued."
                ),
                enforcement_status="enforced",
            ),
            RetentionCategoryInfo(
                category="consent_records",
                description="Consent grant/revocation history, including the IP address recorded with a grant",
                retention_period=(
                    f"IP anonymised {self._retention.consent_ip_anonymization_days} days after being recorded "
                    f"(NFR-011 R-04a). The record is pseudonymised at account erasure and hard-deleted "
                    f"{self._retention.consent_retention_years} year(s) after revocation (NFR-011 R-04)."
                ),
                rule_id="R-04",
                latest_deletion_point=(
                    "IP: at the daily 04:40 UTC run, at the latest "
                    f"{self._retention.consent_ip_anonymization_days + 1} days after it was recorded. "
                    "Record: at the daily 04:35 UTC run, at the latest "
                    f"{self._retention.consent_retention_years} year(s) and 1 day after revocation."
                ),
                enforcement_status="enforced",
            ),
            RetentionCategoryInfo(
                category="export_files",
                description="Generated data-export files",
                retention_period=f"{self._retention.export_retention_hours} hours after completion (NFR-011 R-05).",
                rule_id="R-05",
                latest_deletion_point=(
                    f"The download stops working exactly {self._retention.export_retention_hours} hours after "
                    "completion; the file itself is deleted by the hourly run (minute 20), at the latest "
                    f"{self._retention.export_retention_hours} hours and 1 hour after completion."
                ),
                enforcement_status="enforced",
            ),
            RetentionCategoryInfo(
                category="erasure_records",
                description="Record of a completed account erasure (accountability proof, Art. 5(2))",
                retention_period=(
                    "Pseudonymised at erasure, deleted "
                    f"{self._retention.erasure_record_retention_years} year(s) after completion (NFR-011 R-06)."
                ),
                rule_id="R-06",
                latest_deletion_point=(
                    "At the daily 04:30 UTC run: at the latest "
                    f"{self._retention.erasure_record_retention_years} year(s) and 1 day after completion."
                ),
                enforcement_status="enforced",
            ),
            RetentionCategoryInfo(
                category="email_change_requests",
                description="E-mail change requests, including the previous address kept for the revert link",
                retention_period=(
                    f"Unconfirmed request deleted {self._retention.email_change_ttl_hours} hours after it was made "
                    f"(NFR-011 R-07); after a confirmed change the previous address is kept "
                    f"{self._retention.email_change_revert_days} days for the revert link, then the whole request "
                    "is deleted (R-07a, R-07b)."
                ),
                rule_id="R-07",
                latest_deletion_point=(
                    f"At the hourly run (minute 15): at the latest {self._retention.email_change_ttl_hours} hours "
                    "and 1 hour after the request; a confirmed request at the latest "
                    f"{self._retention.email_change_revert_days} days and 1 hour after confirmation."
                ),
                enforcement_status="enforced",
            ),
            RetentionCategoryInfo(
                category="refresh_tokens",
                description="Expired and revoked login sessions (refresh tokens)",
                retention_period="Deleted once expired or revoked (NFR-011 R-11).",
                rule_id="R-11",
                latest_deletion_point=(
                    "At the hourly cleanup run (minute 10): at the latest 1 hour after expiry or revocation."
                ),
                enforcement_status="enforced",
            ),
            RetentionCategoryInfo(
                category="notifications",
                description="Notifications in the notification centre, read or unread",
                retention_period=(
                    f"Deleted {self._retention.notification_read_days} days after being read, unread ones "
                    f"{self._retention.notification_unread_days} days after creation (NFR-011 R-48)."
                ),
                rule_id="R-48",
                latest_deletion_point=(
                    "At the daily 05:35 UTC run: normally at the latest "
                    f"{self._retention.notification_read_days + 1} days after it was read, or "
                    f"{self._retention.notification_unread_days + 1} days after creation. One run deletes at most "
                    f"{BATCH_SIZE * MAX_BATCHES:,} notifications, so a larger backlog, as after the first start, "
                    "takes several nights. The notification of a task that is still open stays until the task is "
                    "finished, and the one care notification a plant has per reminder type stays until the plant is "
                    "removed, even after its recipient has left the garden; then the next run deletes it once its "
                    "period is over."
                ),
                enforcement_status="enforced",
            ),
        ]

        rights = [
            RightInfo(
                article="Art. 15",
                title="Right of access",
                description="Request a machine-readable copy of all personal data.",
            ),
            RightInfo(
                article="Art. 16",
                title="Right to rectification",
                description="Update your email address with verification.",
            ),
            RightInfo(
                article="Art. 17",
                title="Right to erasure",
                description=("Delete your account. Retention-protected records are anonymised, not deleted."),
            ),
            RightInfo(
                article="Art. 18",
                title="Right to restriction",
                description="Restrict processing for a specific scope.",
            ),
            RightInfo(
                article="Art. 20",
                title="Right to data portability",
                description="Export your data in JSON format.",
            ),
            RightInfo(
                article="Art. 21",
                title="Right to object",
                description=("Object to processing based on legitimate interests (Art. 6(1)(f))."),
            ),
        ]

        return PrivacyPolicyInfo(
            version=self.PRIVACY_POLICY_VERSION,
            effective_date=self.PRIVACY_POLICY_EFFECTIVE_DATE,
            purposes=purposes,
            retention_summary=retention,
            data_controller=DataControllerInfo(
                name=self._data_controller_name,
                contact_email=self._data_controller_email,
            ),
            rights_summary=rights,
        )

    # ── NFR-011 retention pipeline (Celery-driven) ─────────────────
    # The five hooks below are called by ``app.tasks.retention_tasks``.
    # This comment used to say that all four merely "log the work that
    # *would* happen". That stopped being true for one of them and kept
    # being true for another — the ambiguity #1645 is about. Precisely:
    #
    # * ``process_data_export`` **runs**: it walks the declared Art. 15
    #   manifest, stores the bundle and serves it (#1645).
    # * ``execute_scheduled_erasures`` **runs**: each due request goes
    #   through :meth:`erase_account`, the entry the platform-admin delete
    #   shares, and is recorded ``completed`` only when every declared step
    #   was reached (#1645).
    # * ``expire_email_change_requests`` and ``expire_data_exports`` run.
    # * ``purge_expired_erasure_records`` **runs** (#1772): NFR-011 R-06.

    async def process_data_export(
        self,
        export_key: str,
        *,
        final_attempt: bool = True,
        is_retry: bool = False,
    ) -> DataExportRequest | None:
        """Build the export bundle and flip the request to a **terminal** state.

        Pipeline:
        1. Load the DataExportRequest and take the declared manifest into scope
        2. Flip ``pending`` → ``processing`` so the run is observable
        3. Build the bundle and record ``file_path`` / ``file_size_bytes``
        4. ``completed`` with ``expires_at = now + 72h`` (NFR-011 R-05)

        **#1645 — a run always ends somewhere.** The previous version stopped
        after step 2 and returned, so an Art. 15 request stayed ``processing``
        for ever: it neither delivered data nor reported a failure, and nothing
        on the record or in the API told the requester that the statutory right
        had not been served. Any failure of step 3/4 now ends the request as
        ``failed`` with an ``error_message`` the requester reads over
        ``GET /privacy/export/{key}``.

        **#1666 — which failures end it, and when.** A failure that another
        attempt would repeat identically — :class:`ExportBundleUnavailableError`
        or any domain error (:class:`KamerplanterError`) — ends the request as
        ``failed`` at once. Anything else is treated as infrastructure (object
        storage, database, network) and, unless this is the ``final_attempt``,
        is re-raised with the request left ``processing`` so the calling
        Celery task's declared retry policy applies. Only the final attempt
        writes ``failed``. A caller without a retry policy keeps the default
        ``final_attempt=True``: it must not leave a request open that nothing
        will pick up again.

        Args:
            final_attempt: No retry follows this call; any failure is terminal.
            is_retry: This call is a retry of an attempt that left the request
                ``processing``; that state is accepted instead of skipped.
        """
        export = self._export_repo.get_by_key(export_key)
        if export is None:
            logger.warning("retention.process_data_export.missing", export_key=export_key)
            return None
        resumable = ("pending", "processing") if is_retry else ("pending",)
        if export.status not in resumable:
            logger.info(
                "retention.process_data_export.skipped",
                export_key=export_key,
                status=export.status,
            )
            return export

        # The Art. 15 scope comes from the declared manifest, read here rather
        # than restated (#1622). Recording it on the request is what makes the
        # disclosure auditable: the record says which sources the run took into
        # scope, and the answer is the manifest itself, not a second list.
        manifest = self._data_export_engine.build_export_manifest(export.user_key)
        export.manifest_collections = [source.collection for source in manifest]

        # Narrow writes throughout this method (#1506 / #1525). A full-model
        # write-back is wrong here twice over: `ArangoDataExportRepository` is in
        # **merge** mode, so a field set to ``None`` never reaches the payload and
        # the stored value survives a clear that meant to happen; and the walk plus
        # the storage upload below sit between the read and the write, which is
        # exactly the window in which a full model goes stale.
        started = self._export_repo.start_processing(
            export_key,
            from_statuses=list(resumable),
            fields=_persistable(
                {
                    "processing_started_at": datetime.now(UTC),
                    "manifest_collections": export.manifest_collections,
                }
            ),
        )
        if started is None:
            # Conditional (#1767 review): an account erasure closed the request
            # between the read above and this write; an unconditional flip would
            # reopen it, and the build would then complete behind the erasure.
            logger.info("retention.process_data_export.closed_meanwhile", export_key=export_key)
            return self._export_repo.get_by_key(export_key)
        export = started

        object_key = self._data_export_engine.bundle_object_key(export.user_key, export_key)
        try:
            return await self._build_export_bundle(export, manifest, object_key)
        except (ExportBundleUnavailableError, KamerplanterError) as exc:
            # Deterministic: a retry would fail the same way.
            return await self._fail_export(export, exc, object_key=object_key)
        except Exception as exc:  # noqa: BLE001 — terminal only on the last attempt
            if final_attempt:
                return await self._fail_export(export, exc, object_key=object_key)
            logger.warning(
                "retention.process_data_export.retrying",
                export_key=export.key,
                error_type=type(exc).__name__,
                error=self._loggable_error(exc, export.user_key),
            )
            raise

    async def _build_export_bundle(
        self,
        export: DataExportRequest,
        manifest: list[DataSourceDefinition],
        object_key: str,
    ) -> DataExportRequest:
        """Produce the Art. 15 bundle and complete the request.

        Raises whatever goes wrong; :meth:`process_data_export` turns that into
        a recorded ``failed`` state. Returning normally is the *claim* that a
        downloadable bundle exists, so this method must not return without
        setting ``file_path`` and ``file_size_bytes``.
        """
        if export.key is None:  # pragma: no cover - persisted records always carry a key
            raise ExportBundleUnavailableError("The export request has no key; nothing can be stored against it.")
        if self._personal_data_repo is None or self._storage_adapter is None:
            raise ExportBundleUnavailableError(
                "This deployment cannot build Art. 15 export bundles: the personal-data "
                "reader or the object storage is not configured. No data has been "
                "delivered; please contact the operator."
            )

        # The subject's own tenants bound every tenant-scoped source (#1662
        # SCR-001): the user-reference fields on those documents are written by
        # whoever edits them, so without this a writer in any tenant could name
        # a foreign key and plant rows into that subject's disclosure.
        tenant_keys = self._user_tenant_keys(export.user_key)
        # #2135 (MT-039) — the personal garden is disclosed whole, bounded by the personal
        # tenants the subject OWNS: never an organisation (only its membership is the
        # subject's), never somebody else's personal garden the subject was invited into.
        personal_tenant_keys = (
            self._tenant_service.personal_tenant_keys_of(export.user_key) if self._tenant_service is not None else []
        )
        # REQ-025 §3.1.2 rule 6 (#1793): a tenant deletion rewrote the subject's
        # key on the rows it kept (R-16..R-18) to their tombstone hash. The
        # subject is still an account, so those rows are still theirs to see.
        tombstone = self._export_tombstone(export.user_key)
        pseudonymized = TenantErasureEngine.pseudonymized_account_fields()
        sections: list[tuple[DataSourceDefinition, list[dict[str, object]]]] = []
        #: #2165 — rows a bounded time-series section leaves out, by collection.
        omitted: dict[str, int] = {}
        for source in manifest:
            if source.disclosure_gap is not None:
                # Never queried: the bundle carries the reason instead of an
                # empty list that would read as "no data here".
                sections.append((source, []))
                continue
            if source.time_series is not None:
                records, left_out = self._collect_time_series(source, personal_tenant_keys, sections)
                sections.append((source, records))
                omitted[source.collection] = left_out
                continue
            by_tombstone = tombstone if (source.collection, source.filter_field) in pseudonymized else None
            bound = personal_tenant_keys if source.personal_tenant_scope is not None else tenant_keys
            rows = self._personal_data_repo.collect_for_user(source, export.user_key, bound, tombstone=by_tombstone)
            sections.append((source, rows))

        # Anti-vacuity, in production rather than only in a test: an export that
        # found *nothing at all* is what a broken walk looks like from the
        # outside, and it is indistinguishable from an empty account. The user
        # document is the one source that must always answer, so a bundle
        # without it is a failure, not a delivery.
        profile_rows = sum(len(rows) for source, rows in sections if source.filter_field == "_key")
        if profile_rows == 0:
            raise ExportBundleUnavailableError(
                f"The export walk found no profile record for user '{export.user_key}'; "
                "refusing to deliver a bundle that would read as an empty account."
            )

        now = datetime.now(UTC)
        bundle = self._data_export_engine.build_bundle(
            export.user_key,
            now,
            sections,
            controller_name=self._data_controller_name,
            controller_email=self._data_controller_email,
            omitted=omitted,
        )
        payload = json.dumps(bundle, ensure_ascii=False, indent=2, default=str).encode("utf-8")

        await self._storage_adapter.put_object(
            object_key,
            _single_chunk(payload),
            "application/json",
            metadata={"user_key": export.user_key, "export_key": export.key},
        )

        completion = {
            "file_path": object_key,
            "file_size_bytes": len(payload),
            "status": "completed",
            "completed_at": now,
            "expires_at": self._retention.export_expires_at(now),
            # A retry after a failed run must not complete while still carrying
            # the old reason. ``update_fields`` writes ``keep_none=True``, so
            # this clear actually lands; through ``update`` it would not.
            "error_message": None,
        }
        completed = self._export_repo.complete_if_processing(export.key, _persistable(completion))
        if completed is None:
            # An account erasure closed this request while the bundle was built
            # (#1767 review SEC-A). ``_fail_export`` removes the stored object —
            # otherwise it would outlive the erasure with no record pointing at it.
            raise ExportBundleUnavailableError("The export was closed before it completed; nothing was delivered.")
        logger.info(
            # Distinct from the task-level ``.completed`` in ``retention_tasks``:
            # this one is the claim that bytes exist, and it carries their size.
            "retention.process_data_export.delivered",
            export_key=export.key,
            subject=self.log_subject(export.user_key),
            sources=len(sections),
            records=sum(len(rows) for _source, rows in sections),
            file_size_bytes=completed.file_size_bytes,
        )
        return completed

    def _collect_time_series(
        self,
        source: DataSourceDefinition,
        personal_tenant_keys: list[str],
        collected: list[tuple[DataSourceDefinition, list[dict[str, object]]]],
    ) -> tuple[list[dict[str, object]], int]:
        """The personal garden's rows of one time-series source, and how many it leaves out (#2165).

        The garden's sensor keys come from the personal-tenant section the source names
        as its ``series_source`` — collected earlier in the same walk, so the readings
        of a pre-#2076 Home Assistant poll (empty tenant key) are matched to exactly the
        sensors this bundle lists. A source declared before its series source is a
        manifest defect and raises.
        """
        if not personal_tenant_keys:
            # No personal garden: nothing to read, whichever reader is wired.
            return [], 0
        if self._time_series_repo is None:
            raise ExportBundleUnavailableError(
                "This deployment cannot read the sensor readings of your personal garden: the "
                "time-series reader is not configured. No data has been delivered; please "
                "contact the operator."
            )
        assert source.time_series is not None  # the caller dispatched on it
        series_rows = next(
            (
                rows
                for collected_source, rows in collected
                if collected_source.collection == source.time_series.series_source
                and collected_source.personal_tenant_scope is not None
            ),
            None,
        )
        if series_rows is None:
            msg = (
                f"Manifest source '{source.collection}' reads the series of "
                f"'{source.time_series.series_source}', which the walk has not collected before it."
            )
            raise ValueError(msg)
        series_keys = [str(row["_key"]) for row in series_rows if row.get("_key")]
        found = self._time_series_repo.collect_personal_tenant_series(
            source,
            personal_tenant_keys,
            series_keys,
            max_rows=self._data_export_engine.TIME_SERIES_SECTION_MAX_ROWS,
        )
        return list(found.records), found.total - len(found.records)

    async def open_export_bundle(
        self, user_key: UserKey, export_key: str
    ) -> tuple[DataExportRequest, AsyncIterator[bytes]]:
        """Return the export record **and its bytes** for download (Art. 15).

        The endpoint used to answer with metadata only, so even a ``completed``
        export delivered no data (#1645). Ownership, status and expiry are
        enforced by :meth:`prepare_export_download`, which also counts the
        download; this adds the one thing that was missing — the content.
        """
        export = self.prepare_export_download(user_key, export_key)
        if self._storage_adapter is None or not export.file_path:  # pragma: no cover - guarded above
            raise ValidationError("Export file is not available.")
        stream = await self._storage_adapter.get_object(export.file_path)
        return export, stream

    async def _fail_export(
        self,
        export: DataExportRequest,
        exc: BaseException,
        *,
        object_key: str | None = None,
    ) -> DataExportRequest:
        """End an export run visibly: ``failed`` plus a reason on the record.

        ``completed_at`` is deliberately left unset — it is the timestamp of a
        delivered disclosure, and writing one here would reintroduce exactly the
        kind of false claim #1645 is about.

        **What the requester sees (#1662 SCR-008).** Only the text of an
        :class:`ExportBundleUnavailableError` is written to the record — that
        class exists to be read by the data subject. Anything else is an
        internal failure whose message may carry an AQL query, a path or a
        hostname; it goes to the log under a reference the requester is given,
        and nothing more.

        **What is left behind (#1662 SCR-006).** If the run failed after the
        bundle was stored — the completion write, say — a full copy of the
        account would otherwise sit orphaned in object storage with no record
        pointing at it. The object is removed best-effort.
        """
        if isinstance(exc, ExportBundleUnavailableError):
            reason = str(exc)
        else:
            reference = secrets.token_hex(6)
            reason = (
                f"The export failed for an internal reason (reference {reference}). "
                "No data has been delivered; please contact the operator with this reference."
            )
            logger.error(
                "retention.process_data_export.internal_error",
                export_key=export.key,
                subject=self.log_subject(export.user_key),
                reference=reference,
                # The exception text can name the storage key, which embeds the
                # account key (``privacy/exports/<user_key>/…``, #1773).
                error=self._loggable_error(exc, export.user_key),
                error_type=type(exc).__name__,
            )
        export.status = "failed"
        export.error_message = reason
        logger.error(
            "retention.process_data_export.failed",
            export_key=export.key,
            subject=self.log_subject(export.user_key),
            reason=self._loggable_error(reason, export.user_key),
        )
        if object_key and self._storage_adapter is not None:
            try:
                await self._storage_adapter.delete_object(object_key)
            except Exception as cleanup_exc:  # noqa: BLE001 — the failure is already being recorded
                logger.error(
                    "retention.process_data_export.orphan_cleanup_failed",
                    export_key=export.key,
                    object_key=loggable_storage_key(object_key),
                    error=self._loggable_error(cleanup_exc, export.user_key),
                    error_type=type(cleanup_exc).__name__,
                )
        if export.key is None:  # pragma: no cover - persisted records always carry a key
            return export
        return self._export_repo.update_fields(
            export.key,
            {"status": "failed", "error_message": reason},
        )

    async def execute_scheduled_erasures(self, now: datetime) -> int:
        """Hard-delete users whose NFR-011 R-01 soft-delete grace expired.

        Returns the number of erasures *finalised* in this run. Each candidate
        runs :meth:`erase_account`, which keeps the W-007 phase order:

          Phase 0    object-storage cleanup (hard-delete + anonymise/strip)
          Phase 0.5  reference-index cleanup (pgvector user_contributed)
          Phase 1-3  ArangoDB edges/documents/user (+ Phase 2.5 audit hash)

        **Security-critical ordering:** Phase 0 / 0.5 MUST run before any
        ArangoDB deletion — they rely on the ``attachments`` metadata
        (``created_by == user_key``) which Phase 1 would remove. If Phase 0 or
        0.5 fails, the erasure is marked ``partially_completed`` and the
        ArangoDB deletion is skipped so a later run can retry
        (AK-OS-04 / AK-OS-05). The same holds for a failed ArangoDB run: its
        transaction aborts and the request stays ``partially_completed``.

        **Retry lifecycle (#1666):** a failed attempt is counted on the request
        and defers the next one by 1, 2, 4, then 7 days (capped); a deferred
        request is still selected and skipped with an info line. A missing
        executor or tombstone salt is a configuration error, checked once per
        run: one error line, no request touched, no attempt spent.

        **Retry selection (SEC-001):** candidates include not only ``scheduled``
        requests but also ``partially_completed`` (transient failure) and
        **stale** ``in_progress`` requests (worker crashed mid-run). A fresh
        ``in_progress`` request — one updated within ``ERASURE_STALE_AFTER_HOURS``
        — is skipped so a run still executing is never processed twice.
        """
        # #1960 — the members of a personal tenant are told before it is erased: first the requests
        # nobody told yet (a record from before #1824, or a mail that failed), due or still in grace.
        notice_pass_ok = self._send_pending_member_notices(now)
        stale_before = now - timedelta(hours=self.ERASURE_STALE_AFTER_HOURS)
        candidates = self._erasure_repo.list_due_for_hard_delete(now.isoformat(), stale_before.isoformat())
        if not candidates:
            return 0

        configuration_error = self._erasure_configuration_error()
        if configuration_error is not None:
            return self._hold_erasures_for_configuration(candidates, now, configuration_error)

        # #1753 — a reference index this process cannot reach while contributions
        # exist (or no store wired at all) is a deployment fault too, but it only
        # blocks requests that still have Phase 0.5 ahead of them.
        reference_index_error = self._derived_index_configuration_error()

        finalised = 0
        deferred = 0
        held = 0
        started = time.monotonic()
        for erasure in candidates:
            # The clock of *this* candidate: a claim stamped with the run's start
            # would look stale to a concurrent run once the loop is older than
            # ERASURE_STALE_AFTER_HOURS (#1767 review SEC-B).
            claim_now = now + timedelta(seconds=time.monotonic() - started)
            if erasure.key is not None and self._erasure_engine.is_tombstone(erasure.user_key):
                # Committed already; closed at once, not after a backoff (#1767 review GDPR-002).
                finalised += int(self._record_committed_erasure(erasure, now))
                continue
            if self._erasure_deferred(erasure, now) or self._member_notice_holds(
                erasure, now, notice_pass_ran=notice_pass_ok
            ):
                deferred += 1
                continue
            if reference_index_error is not None and self._needs_reference_index(erasure):
                held += 1
                self._mark_erasure(
                    erasure,
                    status="partially_completed",
                    error_message=(
                        f"Erasure is not configured on this deployment: {reference_index_error} "
                        "It runs on the first daily run after the configuration is fixed."
                    ),
                )
                continue
            if await self._finalize_erasure(erasure, now, claim_now=claim_now):
                finalised += 1
        if held:
            logger.error(
                "retention.execute_scheduled_erasures.reference_index_not_configured",
                reason=reference_index_error,
                held=held,
            )
        logger.info(
            "retention.execute_scheduled_erasures.completed",
            candidates=len(candidates),
            finalised=finalised,
            deferred=deferred,
            # The gauge of open, failing Art. 17 duties (#1666): what an operator
            # watches instead of a nightly error line per request.
            open_failing=sum(1 for e in candidates if e.status != "completed" and e.attempt_count > 0),
        )
        return finalised

    def _erasure_configuration_error(self, *, process_bound: bool = True) -> str | None:
        """Why this deployment cannot erase anything, or ``None`` when it can.

        #1666 — a missing executor or tombstone salt is not a property of one
        request and not transient: every candidate fails identically until the
        operator changes the configuration. It is therefore checked once per
        run, before any request is touched, instead of surfacing as one error
        line and one spent retry per request.
        """
        if self._erasure_executor is None:
            return "No erasure executor is wired on this deployment."
        try:
            self._erasure_engine.compute_tombstone_hash("configuration-probe", self._tombstone_salt)
        except ValueError:
            return "Set ERASURE_TOMBSTONE_SALT to a secret of at least 32 characters."
        # #1812 review SEC-001: the record's ``requested_by_subject`` (and the
        # redacted error texts it keeps) are log pseudonyms. Without the log salt
        # they would be persisted as the constant ``anon_unavailable`` — a proof
        # that no longer says who asked for the erasure. Refused like the
        # tombstone salt, before anything changes (the start gate stands aside
        # under ALLOW_INSECURE_DEFAULTS=true, #3239).
        if log_subject("configuration-probe") == UNAVAILABLE_LOG_SUBJECT:
            return "Set LOG_PSEUDONYM_SALT to a secret of at least 32 characters."
        return self._personal_tenant_configuration_error(process_bound=process_bound)

    def _personal_tenant_configuration_error(self, *, process_bound: bool = True) -> str | None:
        """Why the personal-tenant phase cannot run on this deployment, or ``None`` (#1788).

        The account erasure erases the subject's personal tenant through
        :meth:`TenantService.delete_tenant`; a deployment that cannot erase a
        tenant is held like one without an executor — before anything changes,
        no attempt spent (#1666).
        """
        if self._tenant_service is None:
            return "No tenant service is wired, so the subject's personal tenant cannot be erased."
        if not process_bound:
            return self._tenant_service.tenant_erasure_wiring_error()
        return self._tenant_service.tenant_erasure_configuration_error()

    def _derived_index_configuration_error(self) -> str | None:
        """Why a derived-index delete cannot run in this process, or ``None`` when it can.

        Covers Phase 0.5 (reference index, #1753) and the contributed pest
        prototypes (#1759). SEC-002 — an unwired store is a fault, not a skip:
        the phase would log and the request would still be recorded
        ``completed``. GDPR-001/002 — a store reports a no-op binding while its
        marker says contributions are on record. Raises when a store cannot
        tell (marker unreadable).
        """
        if self._reference_index_store is None:
            return "No reference-index store is wired, so contributed recognition vectors cannot be erased."
        reference_error = self._reference_index_store.configuration_error()
        if reference_error is not None:
            return reference_error
        # #1759 — the pest-prototype index is the same kind of derived store,
        # checked at the same point, held the same way.
        if self._pest_image_repo is not None and self._pest_prototype_store is None:
            return "No pest-prototype store is wired, so contributed pest-recognition prototypes cannot be erased."
        if self._pest_prototype_store is not None:
            return self._pest_prototype_store.configuration_error()
        return None

    def _needs_reference_index(self, erasure: ErasureRequest) -> bool:
        """Whether this request still has Phase 0.5 ahead of it."""
        if erasure.key is None or erasure.pre_arango_completed_at is not None:
            return False
        return not self._erasure_engine.is_tombstone(erasure.user_key)

    def _hold_erasures_for_configuration(self, candidates: list[ErasureRequest], now: datetime, reason: str) -> int:
        """Keep every due request open, untouched, while the deployment cannot erase.

        One error line per run — loud, because a statutory duty is blocked and
        only the operator can unblock it, but one line and not one per request.
        No attempt is spent and no backoff is set: the requests carry no failure
        of their own, so the first run after the fix executes all of them.
        A request whose ArangoDB plan already committed needs neither executor
        nor salt and is still closed.
        """
        finalised = 0
        held = 0
        for erasure in candidates:
            if erasure.key is None:
                continue
            if self._erasure_engine.is_tombstone(erasure.user_key):
                finalised += int(self._record_committed_erasure(erasure, now))
                continue
            held += 1
            self._mark_erasure(
                erasure,
                status="partially_completed",
                error_message=(
                    f"Erasure is not configured on this deployment: {reason} "
                    "It runs on the first daily run after the configuration is fixed."
                ),
            )
        logger.error(
            "retention.execute_scheduled_erasures.not_configured",
            reason=reason,
            held=held,
            finalised=finalised,
        )
        return finalised

    def _erasure_held_by_a_live_run(self, erasure: ErasureRequest, now: datetime) -> bool:
        """Whether a run claimed *erasure* and its claim is still inside the stale window (#1949).

        The same window :meth:`IErasureRepository.claim_for_run` uses to take a claim
        over, so the admin route refuses exactly the request the worker's claim would.
        """
        if erasure.status != "in_progress" or erasure.updated_at is None:
            return False
        return erasure.updated_at > now - timedelta(hours=self.ERASURE_STALE_AFTER_HOURS)

    def _erasure_deferred(self, erasure: ErasureRequest, now: datetime) -> bool:
        """True while a failed request waits out its backoff (#1666).

        The request stays selected by ``list_due_for_hard_delete``; only this
        run leaves it alone, and says so below error level.
        """
        if erasure.next_attempt_at is None or erasure.next_attempt_at <= now + self.ERASURE_RETRY_SLACK:
            return False
        logger.info(
            "retention.erasure.deferred",
            erasure_key=erasure.key,
            attempt_count=erasure.attempt_count,
            next_attempt_at=erasure.next_attempt_at.isoformat(),
        )
        return True

    async def _finalize_erasure(
        self,
        erasure: ErasureRequest,
        now: datetime,
        *,
        raise_on_failure: bool = False,
        claim_now: datetime | None = None,
    ) -> bool:
        """Run the account erasure for one due request and record what it did.

        The ArangoDB work is :meth:`erase_account` — the same entry the
        platform-admin delete runs, so the self-service Art. 17 path executes
        no step of its own and skips none (#1645). Until #1645 this ran only
        the object-storage and reference-index phases and recorded the request
        ``partially_completed`` because nothing in ArangoDB had been touched.

        ``completed`` is written only when the returned report accounts for
        every step of the declared inventory. Any exception, or a report that
        leaves a declared step unaccounted for, records ``partially_completed``
        with the reason and a backoff (:meth:`_record_failed_attempt`);
        ``list_due_for_hard_delete`` keeps selecting that state.

        #1666 — a retry does not repeat the storage work that already finished:
        once export cleanup, Phase 0 and Phase 0.5 have run for this request,
        ``pre_arango_completed_at`` is recorded and the next attempt runs only
        the ArangoDB plan. Skipping them is safe because the subject is
        soft-deleted — nothing new is created under their key — and the ArangoDB
        plan that would remove the attachment index they rely on runs in one
        transaction, so a failed plan left it intact.

        #1767 SEC-003 — the run starts with an atomic claim
        (:meth:`IErasureRepository.claim_for_run`), not an unconditional
        ``in_progress`` write: of the daily beat and an immediate
        (:meth:`erase_account_now`) run meeting on one request, only one erases.

        ``claim_now`` stamps the claim when it differs from the run's ``now`` —
        the beat passes the clock of the candidate, so a claim taken late in a
        long run does not already look stale to a concurrent run.

        ``raise_on_failure`` (the immediate entry) re-raises after the attempt
        is recorded, raises :class:`ErasureIncompleteError` for an unreached
        step and :class:`WriteConflictError` when another run holds the claim.

        Returns ``True`` when the request reached ``completed``.
        """
        if erasure.key is None:
            return False
        if self._erasure_engine.is_tombstone(erasure.user_key):
            return self._record_committed_erasure(erasure, now)

        claim_at = claim_now or now
        stale_before = claim_at - timedelta(hours=self.ERASURE_STALE_AFTER_HOURS)
        claimed = self._erasure_repo.claim_for_run(
            erasure.key, now_iso=claim_at.isoformat(), stale_before_iso=stale_before.isoformat()
        )
        if claimed is None:
            logger.info("retention.erasure.claimed_elsewhere", erasure_key=erasure.key)
            if raise_on_failure:
                raise WriteConflictError("ErasureRequest", "an erasure of this account is already running")
            return False
        erasure.status = "in_progress"
        erasure.last_attempt_at = now

        def _checkpoint(pre_arango: AccountErasureReport) -> None:
            self._mark_erasure(
                erasure,
                status="in_progress",
                storage_cleanup_scopes=pre_arango.storage_cleanup_scopes,
                pre_arango_completed_at=now,
                reference_index_binding=pre_arango.reference_index_binding,
                reference_index_removed=pre_arango.reference_index_removed,
                storage_objects_removed=pre_arango.storage_objects_removed,
                storage_objects_retained_shared=pre_arango.storage_objects_retained_shared,
                # Only when the pest step ran: ``None`` fields are not written.
                pest_prototype_binding=pre_arango.pest_prototype_binding,
                pest_prototypes_removed=(
                    pre_arango.pest_prototypes_removed if pre_arango.pest_prototype_binding is not None else None
                ),
            )

        def _record_personal_tenants(keys: list[str]) -> None:
            self._mark_erasure(erasure, status="in_progress", personal_tenant_keys=keys)

        try:
            report = await self.erase_account(
                erasure.user_key,
                pre_arango_completed=erasure.pre_arango_completed_at is not None,
                recorded_storage_scopes=erasure.storage_cleanup_scopes,
                on_pre_arango_complete=_checkpoint,
                recorded_personal_tenant_keys=erasure.personal_tenant_keys,
                on_personal_tenants_resolved=_record_personal_tenants,
                erasure_requested_at=erasure.requested_at,
            )
        except Exception as exc:  # noqa: BLE001 — any failure leaves the duty open for a later run
            self._record_failed_attempt(
                erasure,
                now,
                event="retention.erasure.failed",
                reason=f"Erasure did not finish: {exc}",
                # The text can name the subject (``NotFoundError("User", <key>)``)
                # or an export bundle (``privacy/exports/<key>/…``) — GDPR-001.
                error=self._loggable_error(exc, erasure.user_key),
                error_type=type(exc).__name__,
            )
            if raise_on_failure:
                raise
            return False

        unreached = report.unreached(self._erasure_engine.delete_order())
        if report.personal_tenants is None:
            # #1788 — the personal-tenant phase is a declared step like the others.
            unreached.append("personal_tenants")
        if unreached:
            self._record_failed_attempt(
                erasure,
                now,
                event="retention.erasure.steps_unreached",
                reason=f"Erasure ran but did not account for the declared steps {', '.join(unreached)}.",
                storage_cleanup_scopes=report.storage_cleanup_scopes,
                unreached=unreached,
            )
            if raise_on_failure:
                raise ErasureIncompleteError(unreached)
            return False

        # The request is addressed by its document key only. Its ``user_key``
        # is the tombstone hash by now (``_pseudonymize_audit_collections``
        # rewrote it inside the run) and ``_mark_erasure`` never writes that
        # field, so the plaintext key does not return with the status.
        self._mark_erasure(
            erasure,
            status="completed",
            completed_at=now,
            storage_cleanup_scopes=report.storage_cleanup_scopes,
            storage_objects_released=report.storage_objects_released,
            personal_tenants=report.personal_tenants,
        )
        return True

    def _record_failed_attempt(
        self,
        erasure: ErasureRequest,
        now: datetime,
        *,
        event: str,
        reason: str,
        storage_cleanup_scopes: list[str] | None = None,
        **log_fields: object,
    ) -> None:
        """Count a failed attempt, set its backoff, and log at the right level (#1666).

        Error level is reserved for the two moments an operator must act on:
        the **first** failure of a request and the attempt that reaches
        :attr:`ERASURE_ESCALATE_AFTER_ATTEMPTS`. Every failure in between is the
        same news again and logs at info — the open duty stays visible through
        the record and the run's ``open_failing`` gauge, not through a nightly
        error line the operator learns to ignore (NFR-018 §1).
        """
        attempt = erasure.attempt_count + 1
        # An exception text can name the subject (``NotFoundError("User",
        # <key>)``) or an export bundle; the record outlives the erasure, the
        # key must not (#1767 review GDPR-002). A tombstone needs no redaction.
        plaintext_key = None if self._erasure_engine.is_tombstone(erasure.user_key or "") else erasure.user_key
        reason = self._loggable_error(reason, plaintext_key)
        delay_days = min(2 ** (attempt - 1), self.ERASURE_RETRY_MAX_DELAY_DAYS)
        # recurrence-owner-ok: a retry backoff after a failed erasure attempt, not
        # a cadence — it ends when the erasure succeeds, so there is no rule to advance.
        next_attempt_at = now + timedelta(days=delay_days)
        escalated = attempt == self.ERASURE_ESCALATE_AFTER_ATTEMPTS
        log = logger.error if attempt == 1 or escalated else logger.info
        log(
            event,
            erasure_key=erasure.key,
            subject=self.log_subject(erasure.user_key),
            attempt=attempt,
            escalated=escalated,
            next_attempt_at=next_attempt_at.isoformat(),
            **log_fields,
        )
        self._mark_erasure(
            erasure,
            status="partially_completed",
            error_message=f"{reason} Attempt {attempt}; the next one is due after {next_attempt_at.date()}.",
            storage_cleanup_scopes=storage_cleanup_scopes,
            attempt_count=attempt,
            next_attempt_at=next_attempt_at,
        )

    def _record_committed_erasure(self, erasure: ErasureRequest, now: datetime) -> bool:
        """Close a request whose ArangoDB plan already committed.

        The tombstone hash reaches ``erasure_requests.user_key`` only inside the
        erasure transaction, and that transaction also removes the user
        document; the object-storage phases run before it. A due request that
        carries the hash therefore belongs to a run whose final status write
        was lost (the worker died after the commit, or the write failed), and
        everything the plan declares has been done. Re-running
        :meth:`erase_account` with the hash as the user key would reach none of
        the subject's rows and rewrite the audit rows to a hash of the hash.
        """
        logger.info(
            "retention.erasure.already_committed",
            erasure_key=erasure.key,
            previous_status=erasure.status,
        )
        self._mark_erasure(erasure, status="completed", completed_at=now)
        return True

    async def erase_account(
        self,
        user_key: UserKey,
        *,
        pre_arango_completed: bool = False,
        recorded_storage_scopes: list[str] | None = None,
        on_pre_arango_complete: Callable[[AccountErasureReport], None] | None = None,
        recorded_personal_tenant_keys: list[str] | None = None,
        on_personal_tenants_resolved: Callable[[list[str]], None] | None = None,
        erasure_requested_at: datetime | None = None,
    ) -> AccountErasureReport:
        """Erase one account: every declared phase, then the ArangoDB plan (#1664).

        The single entry both account-deletion paths share: the platform-admin
        ``DELETE /admin/platform/users/{key}`` (#1664) and the scheduled
        self-service Art. 17 path, :meth:`_finalize_erasure` (#1645).

        Order, and why:

        1. **Refuse before touching anything** when the executor or the NFR-011
           §4 tombstone salt is missing — a half-run erasure is worse than none.
        2. **Export bundles** (object storage): the ``data_export_requests``
           documents are the only pointer to a stored Art. 15 bundle, and step 4
           removes them.
        3. **Phase 0 / 0.5 / pest images** (:meth:`_run_pre_arango_phases`):
           they resolve the user's tenants through the memberships step 5 removes.
        4. **The subject's personal tenants** (:meth:`_erase_personal_tenants`,
           #1788): each one goes through the tenant-erasure inventory
           (:meth:`TenantService.delete_tenant`, origin ``account_erasure``),
           also with other active members (#1824; only a member who joined
           after the erasure froze it keeps it, AK-IE-07). Runs on every attempt — each tenant is resumed
           from its own deletion record — and before step 5, which replaces the
           owner reference the tenants are found by.
        5. **The ArangoDB plan** via :class:`IErasureExecutor`, in one
           transaction: edges and documents removed, retained rows anonymised,
           audit rows pseudonymised, the user document last.

        Every phase is idempotent, so a crash anywhere is repaired by running
        this again; nothing a first run missed is skipped by the second.

        Args:
            pre_arango_completed: Steps 2 and 3 already finished for this
                subject on an earlier attempt of the same request (#1666); they
                are skipped and ``recorded_storage_scopes`` stands in for their
                result. Only the scheduled path sets this, from its own marker.
            recorded_storage_scopes: The scopes recorded when steps 2 and 3
                finished; reported unchanged when they are skipped.
            on_pre_arango_complete: Called with the report so far (scopes,
                reference-index binding and count) as soon as steps 2 and 3
                finished, before the ArangoDB plan — the scheduled path records
                its marker here, so a failing plan does not make the next
                attempt repeat the storage work.
            recorded_personal_tenant_keys: The personal tenants an earlier
                attempt of the same request resolved (#1788); step 4 handles
                them as well as every personal tenant the subject still owns.
            on_personal_tenants_resolved: Called with the tenant keys step 4
                will handle, before the first is erased, whenever they differ
                from ``recorded_personal_tenant_keys`` — the request records
                them there, so a retry still knows a tenant that is gone.

        Returns:
            Per-phase and per-step counts. Logged without the rows' content.

        Raises:
            FeatureNotConfiguredError: ``ERASURE_TOMBSTONE_SALT`` is missing or
                shorter than NFR-011 §4 requires, or the reference index cannot
                be reached for Phase 0.5 — no store wired, or the no-op binding
                while contributions are on record (#1753) (HTTP 503).
            ValueError: ``user_key`` is empty or blank (#1664) — raised before
                any phase runs.
        """
        if self._erasure_executor is None:  # pragma: no cover - guarded by wiring
            raise RuntimeError(
                "PrivacyService.erase_account requires an erasure_executor; "
                "construct the service with one (see app.common.dependencies)."
            )
        if not user_key or not user_key.strip():
            # #1664 — the plan's filters are ``doc[@field] == @user_key``; a blank
            # key matches every unattributed row and erases other users' data.
            msg = "erase_account needs a user key; refusing to erase with an empty one"
            raise ValueError(msg)
        try:
            tombstone = self._erasure_engine.compute_tombstone_hash(user_key, self._tombstone_salt)
        except ValueError as exc:
            raise FeatureNotConfiguredError(
                "account_erasure",
                "Set ERASURE_TOMBSTONE_SALT to a secret of at least 32 characters.",
            ) from exc
        personal_tenant_error = self._personal_tenant_configuration_error()
        if personal_tenant_error is not None:
            # #1788 — step 4 runs on every attempt, so this is checked on every one.
            raise FeatureNotConfiguredError("account_erasure", personal_tenant_error)
        if not pre_arango_completed:
            # #1753 — refuse before touching anything when Phase 0.5 cannot
            # reach the index; a retry past the checkpoint no longer needs it.
            reference_index_error = self._derived_index_configuration_error()
            if reference_index_error is not None:
                raise FeatureNotConfiguredError("account_erasure", reference_index_error)
        plan = self._erasure_engine.build_erasure_plan(user_key)

        report = AccountErasureReport()
        # #1770 — the objects of the subject's hard-deleted records, taken while the
        # records still exist (the plan removes them) and *before* the pre-ArangoDB
        # phases: the pest-image step deletes the contributions through which
        # ``_erasure_tenant_keys`` finds a tenant the subject has left. Phase 0 kept
        # an object another member's record held; if that record goes before the
        # plan, nothing holds the object once the plan has run, and this run
        # releases it.
        hard_deleted_objects = await self._hard_deleted_objects(user_key)
        if pre_arango_completed:
            logger.info("retention.erasure.pre_arango_phases_skipped", subject=self.log_subject(user_key))
            report.storage_cleanup_scopes = list(recorded_storage_scopes or [])
            pest_removed = 0
        else:
            report.export_files_removed = await self._run_export_file_cleanup(user_key)
            pest_removed = await self._run_pre_arango_phases(user_key, report)
            if on_pre_arango_complete is not None:
                on_pre_arango_complete(report)
        # The pest-image cleanup removes the rows of the step attributed to it;
        # the executor's own pass over that step is the safety net.
        for step in plan.steps:
            if step.executor == "pest_image_cleanup":
                report.delegated_removed[step.collection] = pest_removed
        report.personal_tenants = await asyncio.to_thread(
            self._erase_personal_tenants,
            user_key,
            list(recorded_personal_tenant_keys or []),
            on_personal_tenants_resolved,
            erasure_requested_at,
        )
        # #2134 (MT-038) — the plan below removes the subject's memberships without the INV-1 guard
        # (a person exercising Art. 17 cannot be told to hand over first). Before it runs, every
        # organisation they are the last management holder (or the last member) of is settled:
        # the longest-serving lead takes over, or the organisation is orphaned into the deletion
        # grace (#2123). Idempotent, so a retry repeats it harmlessly.
        report.organisations = await asyncio.to_thread(self._settle_organisations, user_key)
        # NFR-011 R-04 (#1800 security review): an unrevoked consent record
        # would otherwise be pseudonymised below with revoked_at still null,
        # and the R-04 purge (which excludes null on purpose, #1784) would
        # never reach it — unbounded retention past this very erasure. Must
        # run before the executor's pseudonymisation phase, on every attempt
        # (idempotent: a record already revoked is not matched again).
        await asyncio.to_thread(self._consent_repo.revoke_all_unrevoked, user_key, datetime.now(UTC).isoformat())
        # REQ-055 PS-SOC-072: the plan removes the name and the memberships. A text that names the subject stays off the
        # public profiles; the mark says nothing about whom. A failure is raised, so the erasure is tried again.
        if self._departing_names is not None:
            await asyncio.to_thread(self._departing_names.withhold_everywhere, user_key)
        # The plan deletes the rows; only what is read before can be withdrawn at the service. No failure of a service
        # comes up here, one of the database does and is tried again.
        if self._end_social_connections is not None:
            await asyncio.to_thread(self._end_social_connections, user_key)
        report.arango = await asyncio.to_thread(self._erasure_executor.run_erasure_plan, plan, tombstone=tombstone)
        report.storage_objects_released = await self._release_unheld_objects(user_key, hard_deleted_objects)

        logger.info(
            "erasure.account_erased",
            subject=self.log_subject(user_key),
            export_files_removed=report.export_files_removed,
            storage_cleanup_scopes=report.storage_cleanup_scopes,
            storage_objects_removed=report.storage_objects_removed,
            storage_objects_retained_shared=report.storage_objects_retained_shared,
            reference_index_removed=report.reference_index_removed,
            reference_index_binding=report.reference_index_binding,
            pest_prototypes_removed=report.pest_prototypes_removed,
            pest_prototype_binding=report.pest_prototype_binding,
            delegated_removed=report.delegated_removed,
            storage_objects_released=report.storage_objects_released,
            # Outcomes only — no tenant or record key beside the subject digest (#1788 review GDPR-05).
            personal_tenants=[item.outcome for item in report.personal_tenants],
            organisations=[item.outcome for item in report.organisations or []],
            arango_steps={step.collection: step.affected for step in report.arango.steps},
        )
        return report

    def _settle_organisations(self, user_key: str, *, now: datetime | None = None) -> list[OrganisationSettlement]:
        """The subject's organisations (#2134): at request time (#2166) and as step 4b of :meth:`erase_account`."""
        tenant_service = self._tenant_service
        if tenant_service is None:  # pragma: no cover - refused by the configuration check
            raise FeatureNotConfiguredError("account_erasure", "No tenant service is wired.")
        return tenant_service.settle_organisations_of_erased_account(user_key, now=now)

    def _erase_personal_tenants(
        self,
        user_key: str,
        recorded_keys: list[str],
        on_resolved: Callable[[list[str]], None] | None,
        requested_at: datetime | None = None,
    ) -> list[PersonalTenantErasure]:
        """Step 4 of :meth:`erase_account` — the subject's personal tenants (#1788).

        The personal tenant created at registration (REQ-024) holds the
        subject's own garden: sites with coordinates, plants, diary text, tasks.
        Before #1788 the account plan kept it with the owner reference replaced,
        and nothing ever deleted it. Each personal tenant is now handed to
        :meth:`TenantService.erase_personal_tenant_of`, which runs the declared
        tenant-erasure inventory — also when other accounts are members (#1824); only a member
        who joined after the erasure froze the tenant keeps it.

        The keys are recorded (``on_resolved``) before the first tenant is
        erased: the plan in step 5 replaces the owner reference they are found
        by, and a deleted tenant is not listed again, so the record is what a
        retry reads. Any failure propagates — the request stays open and is
        retried; the tenant's own deletion record is retried by its beat too.
        """
        tenant_service = self._tenant_service
        if tenant_service is None:  # pragma: no cover - refused by the configuration check
            raise FeatureNotConfiguredError("account_erasure", "No tenant service is wired.")
        keys = list(dict.fromkeys([*recorded_keys, *tenant_service.personal_tenant_keys_of(user_key)]))
        if on_resolved is not None and keys != recorded_keys:
            on_resolved(keys)
        return [
            tenant_service.erase_personal_tenant_of(user_key, tenant_key, requested_at=requested_at)
            for tenant_key in keys
        ]

    async def _run_export_file_cleanup(self, user_key: str) -> int:
        """Delete the stored Art. 15 bundles of *user_key* before their records go.

        ``data_export_requests.file_path`` is the only pointer to a bundle in
        object storage. The ArangoDB plan removes those documents, so a bundle
        not deleted here first would sit in storage for good — a complete
        disclosure of the erased user's data that nothing can find again
        (NFR-011 R-05 is precisely "delete the file"). A failed delete raises
        and stops the erasure before the pointer is lost; a re-run retries it.

        #1767 review SEC-A — in-flight exports are closed first, so a build that
        finishes after this point cannot complete (its conditional completion
        write finds the request ``failed`` and removes the bundle it stored).
        Without an object store no bundle can be deleted: a request that points
        at one stops the erasure instead of reporting it done.
        """
        closed = self._export_repo.fail_open_for_user(
            user_key, "The account is being erased; this export was not delivered."
        )
        if closed:
            logger.info(
                "retention.erasure.open_exports_closed",
                subject=self.log_subject(user_key),
                closed=closed,
            )
        stored = [export.file_path for export in self._export_repo.list_by_user(user_key) if export.file_path]
        if self._storage_adapter is None:
            if stored:
                # Per account, not instance-wide: an ``ErasureIncompleteError``,
                # so the unverified cleanup counts this one account ``failed``
                # instead of blocking every other candidate (#1767 review).
                raise ErasureIncompleteError(["data_export_requests (stored bundles; no object storage is wired)"])
            logger.info(
                "retention.erasure.export_file_cleanup_skipped",
                subject=self.log_subject(user_key),
                reason="storage adapter not wired",
            )
            return 0
        for file_path in stored:
            await self._storage_adapter.delete_object(file_path)
        return len(stored)

    async def _run_pre_arango_phases(self, user_key: str, report: AccountErasureReport) -> int:
        """Phase 0, Phase 0.5 and the pest images, recorded on *report*.

        Returns the number of pest-image contributions removed (the count of a
        declared step delegated to this phase).
        """
        report.storage_cleanup_scopes = await self._run_storage_cleanup(user_key, report)
        report.reference_index_removed = await self._run_reference_index_cleanup(user_key)
        report.reference_index_binding = self._reference_index_binding()
        return await self._run_pest_image_cleanup(user_key, report)

    async def _run_pest_image_cleanup(self, user_key: str, report: AccountErasureReport) -> int:
        """REQ-010 — the user's pest-image prototypes, then their link documents.

        The attachment *bytes* are hard-deleted by the
        ``user_pest_reference_images`` storage-cleanup rule; this removes the
        accompanying link documents (no legal retention basis — a *promoted*
        contribution is deleted too).

        #1759 — every contribution's recognition prototype is deleted first,
        whatever its status: a promoted one has an active row, a demoted one a
        deactivated row, and the contribution key that addresses both lives only
        in the link document. A failing delete raises, so the documents stay and
        a retry finds the keys again. Returns the number of documents removed.
        """
        if self._pest_image_repo is None:
            return 0
        contributions = self._pest_image_repo.list_for_user(user_key)
        keys = [c.key for c in contributions if c.key is not None]
        if self._pest_prototype_store is None:
            # Unreachable through ``erase_account``, which refuses this wiring
            # before any phase; kept loud for any other caller.
            raise FeatureNotConfiguredError("account_erasure", "No pest-prototype store is wired.")
        report.pest_prototypes_removed = await self._pest_prototype_store.delete_contributions(keys)
        report.pest_prototype_binding = self._pest_prototype_store.binding
        logger.info(
            "retention.erasure.pest_prototype_cleanup",
            subject=self.log_subject(user_key),
            binding=report.pest_prototype_binding,
            contributions=len(keys),
            removed=report.pest_prototypes_removed,
        )
        removed = 0
        for c in contributions:
            if c.key is not None and self._pest_image_repo.delete(c.key, c.tenant_key):
                removed += 1
        logger.info(
            "retention.erasure.pest_image_documents_cleanup",
            subject=self.log_subject(user_key),
            removed=removed,
        )
        return removed

    async def _run_storage_cleanup(self, user_key: str, report: AccountErasureReport | None = None) -> list[str]:
        """Phase 0 — walk the user's tenants and apply STORAGE_CLEANUP_RULES.

        A user can belong to several tenants (REQ-024 membership); the
        ``attachments`` lookup is tenant-scoped, so the cleanup runs per tenant.
        Returns the list of scopes that were applied (for the audit record).

        #1770 — a hard-deleted record's object is kept while another record still
        holds it (deduplicated bytes of another member). *report* receives both
        counts, so the erasure proves it reached the subject's records even where
        it kept the bytes.
        """
        if self._storage_adapter is None or self._membership_repo is None:
            logger.info(
                "retention.erasure.storage_cleanup_skipped",
                subject=self.log_subject(user_key),
                reason="storage adapter / membership repo not wired",
            )
            return []

        tenant_keys = self._erasure_tenant_keys(user_key)
        applied_scopes: list[str] = []
        for rule in self._erasure_engine.STORAGE_CLEANUP_RULES:
            for tenant_key in tenant_keys:
                if rule.action == "hard_delete":
                    result = await self._storage_adapter.delete_for_user(
                        tenant_key=tenant_key,
                        user_key=user_key,
                        scope=rule.scope,
                    )
                    if report is not None:
                        report.storage_objects_removed += result.removed
                        report.storage_objects_retained_shared += result.retained_shared
                    logger.info(
                        "retention.erasure.storage_hard_delete",
                        scope=rule.scope,
                        tenant=log_tenant(tenant_key),
                        subject=self.log_subject(user_key),
                        deleted=result.removed,
                        retained_shared=result.retained_shared,
                    )
                elif rule.action == "anonymize_metadata_and_strip_exif":
                    # Strip first: both halves select the photos by
                    # ``created_by == user_key``, and the anonymisation rewrites
                    # exactly that field. Run the other way round, the strip
                    # finds nothing and every photo keeps its GPS EXIF (#1645).
                    # A crash between the two leaves ``created_by`` intact, so
                    # a re-run repeats both.
                    stripped = await self._storage_adapter.strip_exif_for_user(
                        tenant_key=tenant_key,
                        user_key=user_key,
                        scope=rule.scope,
                    )
                    anonymised = await self._anonymize_attachment_metadata(
                        tenant_key=tenant_key,
                        user_key=user_key,
                        scope=rule.scope,
                    )
                    logger.info(
                        "retention.erasure.storage_anonymize",
                        scope=rule.scope,
                        tenant=log_tenant(tenant_key),
                        subject=self.log_subject(user_key),
                        metadata_anonymized=anonymised,
                        exif_stripped=stripped,
                    )
            applied_scopes.append(rule.scope)
        return applied_scopes

    async def _hard_deleted_objects(self, user_key: str) -> list[tuple[str, str, str]]:
        """``(tenant, storage key, mime type)`` of the subject's records in hard-delete scopes.

        Read before the ArangoDB plan removes those records (#1770), on a retry
        as on the first run: the plan runs in one transaction, so a failed one
        left them in place.
        """
        if self._storage_adapter is None or self._attachment_repo is None or self._membership_repo is None:
            return []
        from app.data_access.storage.local_fs_adapter import _scope_to_categories

        objects: set[tuple[str, str, str]] = set()
        tenant_keys = self._erasure_tenant_keys(user_key)
        for rule in self._erasure_engine.STORAGE_CLEANUP_RULES:
            if rule.action != "hard_delete":
                continue
            categories = _scope_to_categories(rule.scope)
            if categories is not None and not categories:
                continue
            for tenant_key in tenant_keys:
                for attachment in self._attachment_repo.find_by_user(tenant_key, user_key, categories):
                    objects.add((tenant_key, attachment.storage_key, attachment.mime_type))
        return sorted(objects)

    async def _release_unheld_objects(self, user_key: str, objects: list[tuple[str, str, str]]) -> int:
        """Delete the objects of *objects* no record holds any more, with their renditions (#1770).

        Phase 0 keeps an object another member's record still holds. That record
        can go between Phase 0 and the plan — its own delete then saw the
        subject's record, not yet removed, as the holder and kept the object too.
        Asked again after the plan, no one holds it and nothing else ever would
        delete it.

        Runs after the plan committed, so a failure cannot reopen the erasure (the
        next run finds the tombstone and closes it). It is logged at error level
        with a count and no key, and the objects stay for the operator.
        """
        if not objects or self._storage_adapter is None or self._attachment_repo is None:
            return 0
        from app.common.exceptions import NotFoundError
        from app.domain.engines.storage.thumbnail_generator import rendition_keys

        released = 0
        try:
            by_tenant: dict[str, list[tuple[str, str]]] = {}
            for tenant_key, storage_key, mime_type in objects:
                by_tenant.setdefault(tenant_key, []).append((storage_key, mime_type))
            for tenant_key, entries in by_tenant.items():
                held = self._attachment_repo.storage_keys_held_elsewhere(
                    tenant_key=tenant_key, storage_keys=[key for key, _ in entries], excluding=[]
                )
                for storage_key, mime_type in entries:
                    if storage_key in held:
                        continue
                    try:
                        await self._storage_adapter.head_object(storage_key)
                    except NotFoundError:
                        continue  # Phase 0 deleted it — the common case.
                    await self._storage_adapter.delete_object(storage_key)
                    for rendition in rendition_keys(storage_key, mime_type):
                        await self._storage_adapter.delete_object(rendition)
                    released += 1
        except Exception as exc:  # noqa: BLE001 — the plan committed; the error must not reopen it
            logger.error(
                "retention.erasure.shared_object_release_failed",
                subject=self.log_subject(user_key),
                objects=len(objects),
                released=released,
                error=self._loggable_error(exc, user_key),
                error_type=type(exc).__name__,
            )
            return released
        if released:
            logger.info(
                "retention.erasure.shared_objects_released",
                subject=self.log_subject(user_key),
                released=released,
            )
        return released

    async def _anonymize_attachment_metadata(self, tenant_key: str, user_key: str, scope: str) -> int:
        """Set ``created_by = '_anonymized'`` for the scope's categories."""
        if self._attachment_repo is None:
            return 0
        from app.data_access.storage.local_fs_adapter import _scope_to_categories

        categories = _scope_to_categories(scope)
        if categories is not None and not categories:
            return 0
        return self._attachment_repo.anonymize_user_metadata(
            tenant_key=tenant_key,
            user_key=user_key,
            categories=categories,
        )

    def _reference_index_binding(self) -> str | None:
        """The name of the wired reference-index store, ``None`` when unwired (#1753)."""
        if self._reference_index_store is None:
            return None
        return self._reference_index_store.binding

    async def _run_reference_index_cleanup(self, user_key: str) -> int:
        """Phase 0.5 — remove the user's contributed DINOv2 embeddings.

        Runs once per user across all their tenants (the store filters by
        ``contributed_by == user_key``). Which index that reaches is the DI
        binding (:func:`app.common.dependencies.get_reference_index_store`): the
        inference-service's pgvector ``species_embeddings`` wherever the
        inference-service is enabled, the no-op store where no index is
        deployed (#1753). The binding is logged, so a run that reached nothing
        says so. A failing delete raises: :meth:`_finalize_erasure` then
        records ``partially_completed`` and the ArangoDB plan does not run.
        """
        if self._reference_index_store is None:
            # Unreachable through ``erase_account``, which refuses an unwired
            # store before any phase (SEC-002); kept loud for any other caller.
            raise FeatureNotConfiguredError("account_erasure", "No reference-index store is wired.")
        removed = await self._reference_index_store.delete_user_contributions(
            tenant_key=None,
            user_key=user_key,
        )
        logger.info(
            "retention.erasure.reference_index_cleanup",
            subject=self.log_subject(user_key),
            binding=self._reference_index_store.binding,
            removed=removed,
        )
        return removed

    def log_subject(self, user_key: str) -> str:
        """The reference a log line carries instead of the plaintext account key (#1700, #1773).

        :meth:`ErasureEngine.log_subject` under ``LOG_PSEUDONYM_SALT`` (#1812):
        a salted, purpose-separated HMAC, so every line about one subject shares
        it and it names nobody. It is deliberately **not** the tombstone the
        pseudonymised ``erasure_requests`` and audit rows keep (#1773 review
        GDPR-003): a log line cannot be joined to those rows without the salt.
        Public because the services that front this one (``DataSubjectService``)
        log about the same subject and must not keep a second implementation.
        """
        return log_subject(user_key) or UNAVAILABLE_LOG_SUBJECT

    def _redact_subject(self, text: str, user_key: str) -> str:
        """*text* with *user_key* replaced by :meth:`log_subject` (see ``ErasureEngine.redact_subject``)."""
        return redact_subject(text, user_key)

    def _loggable_error(self, error: BaseException | str, user_key: str | None) -> str:
        """An exception text as it may reach a log line or a record outliving the account (#1773 review).

        The single sink every error text on this service passes through
        (GDPR-001/-002): *user_key* is replaced by :meth:`log_subject`, and the
        account segment of any embedded export-bundle key
        (``privacy/exports/<user_key>/…``) is masked — the latter also when the
        segment names an account other than *user_key*, or *user_key* is
        unknown (``None``). The text itself stays: an operator needs it.
        """
        text = error if isinstance(error, str) else str(error)
        if user_key:
            text = self._redact_subject(text, user_key)
        return mask_export_bundle_keys(text)

    def _erasure_tenant_keys(self, user_key: str) -> list[str]:
        """The tenants whose object storage may hold the user's files.

        The user's member tenants, plus every tenant holding one of their pest
        reference contributions (#1664). A contribution outlives its author's
        membership: a user who left a tenant still owns the pest images they
        uploaded there, and the ``user_pest_reference_images`` rule, walking
        member tenants only, never reached those bytes — while the pest-image
        cleanup removed the link documents that pointed at them.

        Deliberately **not** :meth:`_user_tenant_keys`: the Art. 15 export is
        restricted to member tenants (#1662 SCR-001), erasure must reach
        further.
        """
        keys = self._user_tenant_keys(user_key)
        if self._pest_image_repo is not None:
            for contribution in self._pest_image_repo.list_for_user(user_key):
                if contribution.tenant_key and contribution.tenant_key not in keys:
                    keys.append(contribution.tenant_key)
        return keys

    def _export_tombstone(self, user_key: str) -> str | None:
        """The subject's tombstone hash for the Art. 15 walk, or ``None`` without a usable salt.

        Without the salt no tenant deletion can have written a tombstone either
        (``TenantService`` refuses to erase without it), so there is nothing to match.
        """
        try:
            return self._erasure_engine.compute_tombstone_hash(user_key, self._tombstone_salt)
        except ValueError:
            return None

    def _user_tenant_keys(self, user_key: str) -> list[str]:
        """Return the distinct tenant keys the user is a member of."""
        if self._membership_repo is None:
            return []
        memberships = self._membership_repo.list_by_user(user_key)
        seen: dict[str, None] = {}
        for m in memberships:
            if m.tenant_key:
                seen[m.tenant_key] = None
        return list(seen)

    def _mark_erasure(
        self,
        erasure: ErasureRequest,
        *,
        status: str,
        completed_at: datetime | None = None,
        error_message: str | None = None,
        storage_cleanup_scopes: list[str] | None = None,
        attempt_count: int | None = None,
        last_attempt_at: datetime | None = None,
        next_attempt_at: datetime | None = None,
        pre_arango_completed_at: datetime | None = None,
        reference_index_binding: str | None = None,
        reference_index_removed: int | None = None,
        pest_prototype_binding: str | None = None,
        pest_prototypes_removed: int | None = None,
        storage_objects_removed: int | None = None,
        storage_objects_retained_shared: int | None = None,
        storage_objects_released: int | None = None,
        personal_tenant_keys: list[str] | None = None,
        personal_tenants: list[PersonalTenantErasure] | None = None,
    ) -> None:
        """Persist an erasure-status transition as a named-field write.

        #1662 SCR-003 — this was a full-model ``update``, and the repository
        merges: a field set to ``None`` never reached the payload. Combined with
        ``if error_message is not None`` the reason could never be cleared, so
        the first record to reach ``completed`` would have kept saying
        "ArangoDB erasure did not run" — the #1645 untruth with the sign
        flipped. The transition to ``completed`` now names ``error_message:
        None`` explicitly, and ``update_fields`` (``keep_none=True``) lands it.
        """
        if erasure.key is None:
            return
        fields: dict[str, object] = {"status": status}
        if completed_at is not None:
            fields["completed_at"] = completed_at
        if error_message is not None:
            fields["error_message"] = error_message
        if storage_cleanup_scopes is not None:
            fields["storage_cleanup_scopes"] = storage_cleanup_scopes
        retry_fields = {
            "attempt_count": attempt_count,
            "last_attempt_at": last_attempt_at,
            "next_attempt_at": next_attempt_at,
            "pre_arango_completed_at": pre_arango_completed_at,
            "reference_index_binding": reference_index_binding,
            "reference_index_removed": reference_index_removed,
            "pest_prototype_binding": pest_prototype_binding,
            "pest_prototypes_removed": pest_prototypes_removed,
            "storage_objects_removed": storage_objects_removed,
            "storage_objects_retained_shared": storage_objects_retained_shared,
            "storage_objects_released": storage_objects_released,
            "personal_tenant_keys": personal_tenant_keys,
            "personal_tenants": personal_tenants,
        }
        fields.update({name: value for name, value in retry_fields.items() if value is not None})
        if status == "completed":
            fields["error_message"] = None
            fields["next_attempt_at"] = None
            # #1960 — the references of the members told are a retry aid, not part of the proof: the
            # record outlives the erasure by years and must not keep a pseudonym of anybody else.
            fields["members_notified_pseudonyms"] = []
        for field, value in fields.items():
            setattr(erasure, field, value)
        self._erasure_repo.update_fields(erasure.key, _persistable(fields))

    async def purge_expired_erasure_records(self, now: datetime) -> ErasureRecordPurgeResult:
        """Hard-delete completed erasure records past the NFR-011 R-06 period.

        R-06 keeps an ``erasure_requests`` record — pseudonymised when the
        erasure ran — as the Art. 5(2) proof for one year after completion
        (``settings.retention_erasure_audit_retention_years``), then deletes it
        (AK-13). Until #1772 nothing deleted one and every record lived for
        good. Only ``completed`` records are selected: a ``scheduled``,
        ``in_progress`` or ``partially_completed`` request is still owed a run,
        however old, and deleting it would drop the Art. 17 duty itself. The
        cutoff counts calendar years (:meth:`RetentionService.erasure_record_purge_cutoff`).

        A ``completed`` record whose ``user_key`` is **not** a tombstone is held,
        not purged (#1773 review GDPR-006): the erasure rewrites the key inside
        its transaction, so such a record is no proof of an erasure and may be
        the only trace of one still owed. The run counts those and logs the
        count at error level — an operator has to look at them.

        The log lines carry counts only — no request or subject key.
        """
        cutoff = self._retention.erasure_record_purge_cutoff(now).isoformat()
        purged = self._erasure_repo.delete_completed_before(cutoff)
        # #1955: report-only count, run after the deletion — its failure must not
        # fail the task (a retry would repeat work that is already done).
        held = held_undated_count(
            lambda: self._erasure_repo.count_completed_without_tombstone_before(cutoff),
            task="purge_expired_erasure_records",
        )
        if held:
            logger.error("retention.erasure_records.completed_without_tombstone", held=held)
        logger.info(
            "retention.purge_expired_erasure_records.completed",
            purged=purged,
            held_without_tombstone=held,
            retention_years=self._retention.erasure_record_retention_years,
        )
        return ErasureRecordPurgeResult(purged=purged, held_without_tombstone=held)

    async def purge_expired_consent_records(self, now: datetime) -> int:
        """Hard-delete consent records past the NFR-011 R-04 period (#1800).

        R-04 keeps a consent record — pseudonymised at account erasure when the
        account is deleted before the period runs out (REQ-025 §3.1.3 rule 3,
        the ``PSEUDONYMIZE_AUDIT_COLLECTIONS`` entry) — for
        ``settings.retention_consent_retention_years`` after ``revoked_at``, then
        hard-deletes it. Until #1800 nothing did either half: the erasure deleted
        the record outright regardless of the period, and nothing purged one for
        an account that was never erased at all.

        A record with no ``revoked_at`` (never revoked — the ordinary state of an
        active, still-granted consent) is not selected: this is a destructive
        selector, so its age must be established (#1784), and an unrevoked
        consent is not the anomaly R-06's plaintext-key exception holds and
        counts — it is simply not due.
        """
        cutoff = self._retention.consent_record_purge_cutoff(now).isoformat()
        purged = self._consent_repo.delete_revoked_before(cutoff)
        # #1946: a revoked record without a readable ``revoked_at`` is never selected.
        held_undated = held_undated_count(
            self._consent_repo.count_undated_revoked, task="purge_expired_consent_records"
        )
        if held_undated:
            # A record held for ever is over-retention an operator has to look at (#1946).
            logger.warning("retention.held_undated", rule="R-04", held_undated=held_undated)
        logger.info(
            "retention.purge_expired_consent_records.completed",
            purged=purged,
            held_undated=held_undated,
            retention_years=self._retention.consent_retention_years,
        )
        return purged

    async def anonymize_consent_ips(self, now: datetime) -> int:
        """Anonymise the IP address of every consent record past NFR-011 R-04a (#1800).

        The R-03 analogue for ``consent_records`` instead of ``refresh_tokens``:
        the period is ``settings.retention_consent_ip_anonymization_days``
        (default 7), counted from ``granted_at`` — the instant
        :meth:`grant_consent` also stamps the IP at, both in the create and the
        re-grant branch. A re-grant resets ``ip_anonymized_at`` to ``None``
        (:meth:`grant_consent`), so the new address is picked up here again
        rather than staying "already anonymised" under the previous grant's stamp.

        The write is conditional on the row still holding the IP this method
        selected (#1800 security review, SEC-003): a concurrent re-grant
        between selection and write is not counted, and its own fresh address
        is anonymised on its own schedule instead.
        """
        cutoff = self._retention.consent_ip_anonymisation_cutoff(now).isoformat()
        anonymized_at = now.isoformat()
        count = 0
        for key, ip_address in self._consent_repo.list_unanonymized_ips_before(cutoff):
            if self._consent_repo.mark_ip_anonymized(key, ip_address, loggable_ip(ip_address), anonymized_at):
                count += 1
        logger.info("retention.anonymize_consent_ips.completed", anonymized=count)
        return count

    async def purge_expired_legal_retention_rows(self, now: datetime) -> dict[str, dict[str, int]]:
        """Hard-delete the R-16/R-17/R-18 rows a tenant deletion kept, once their period is over (#1789).

        NFR-011 §2.3 Q-R1/Q-R2: a tenant or account deletion keeps harvest
        documentation (R-16, CanG), treatment applications (R-17) and inspections
        (R-18) pseudonymised until their period — counted from ``harvest_date``,
        ``applied_at``, ``inspected_at`` — runs out, neither shortened nor
        restarted by the deletion. Until #1789 nothing removed them afterwards.
        Each rule reads its period from its own setting
        (:meth:`RetentionService.legal_retention_cutoff`) and goes with its
        children and every edge touching them (ADR-001: the inherited
        ``to_plant``/``to_run`` treatment edges included).

        Only rows whose tenant no longer exists are selected: the rows of a
        living tenant are that tenant's own records, which no retention *maximum*
        in NFR-011 bounds (the narrower reading of #1789). One rule failing does
        not stop the others; the run re-raises the first failure after trying
        all, so the task's retry sees it.

        Logs counts only — no tenant or row key.
        """
        repo = self._require_legal_retention_repo()
        counts: dict[str, dict[str, int]] = {}
        failure: Exception | None = None
        for rule in TenantErasureEngine.LEGAL_RETENTION_RULES:
            cutoff = self._retention.legal_retention_cutoff(rule.rule, now).isoformat()
            try:
                result = repo.delete_expired_rows_of_deleted_tenants(rule, cutoff_iso=cutoff)
            except Exception as exc:  # noqa: BLE001 — re-raised after the other rules ran
                logger.error("retention.legal_retention.rule_failed", rule=rule.rule, error_type=type(exc).__name__)
                failure = failure or exc
                continue
            counts[rule.rule] = result.model_dump()
        logger.info(
            "retention.purge_expired_legal_retention_rows.completed",
            purged=counts,
            retention_years={
                rule.rule: self._retention.legal_retention_years(rule.rule)
                for rule in TenantErasureEngine.LEGAL_RETENTION_RULES
            },
        )
        if failure is not None:
            raise failure
        return counts

    async def purge_expired_tenant_erasure_records(self, now: datetime) -> int:
        """Hard-delete completed tenant-erasure records past NFR-011 R-06a (#1793).

        R-06a (Q-R4) keeps the proof of a tenant deletion until the longest
        R-16..R-18 period of the rows it kept has run out, capped at
        ``TENANT_ERASURE_RECORD_CAP_YEARS`` (5, fixed — review SEC-002) after the
        deletion completed. The rows go through
        :meth:`purge_expired_legal_retention_rows`, so "none of the kept rows
        still carries the tenant's key" is the moment the longest period ended.

        A record that kept no such row has no R-16..R-18 period to follow; it
        stays until the cap rather than going the night after the deletion —
        the narrower of the two readings of R-06a.
        """
        repo = self._require_legal_retention_repo()
        cap_before = self._retention.tenant_erasure_record_purge_cutoff(now).isoformat()
        anchors = [rule.collection for rule in TenantErasureEngine.LEGAL_RETENTION_RULES]
        purged = repo.delete_expired_tenant_erasure_records(cap_before_iso=cap_before, retained_collections=anchors)
        logger.info(
            "retention.purge_expired_tenant_erasure_records.completed",
            purged=purged,
            cap_years=self._retention.tenant_erasure_record_retention_years,
        )
        return purged

    def _require_legal_retention_repo(self) -> ILegalRetentionRepository:
        if self._legal_retention_repo is None:
            msg = "NFR-011 R-06a / R-16..R-18 purge: no legal-retention repository is configured."
            raise RuntimeError(msg)
        return self._legal_retention_repo

    async def expire_email_change_requests(self, now: datetime) -> int:
        """Mark unconfirmed email-change requests past their ``expires_at`` as expired (NFR-011 R-07).

        ``expires_at`` was stamped at request time from
        ``RETENTION_EMAIL_CHANGE_RETENTION_HOURS`` (:meth:`request_email_change`).

        Also runs the two hard-deletes #1800 added to this same beat, so the
        table's own claim ("R-07, R-07a | retention.expire_email_change_requests")
        stays true of R-07's full text and of R-07b:

        * **R-07** — an unconfirmed request (``pending``, already-``expired``, or
          ``cancelled`` — #1841's withdrawal, which never confirms either) whose
          ``expires_at`` has passed is hard-deleted outright, not just flipped to
          ``expired``. Until #1800 the flip was the whole of it and ``new_email``
          outlived the account forever.
        * **R-07b** — a confirmed request (``confirmed`` / ``reverted`` /
          ``superseded``) is hard-deleted in full once its R-07a revert window
          has closed, read off the *stored* ``revert_token_hash`` /
          ``revert_expires_at`` R-07a itself maintains — never recomputed from
          ``confirmed_at`` and the current retention setting (#1800 security
          review, SEC-002): that would let lowering the setting later
          retroactively shrink a window already granted, deleting the
          hijack-recovery link before it stops working.
        """
        affected = self._email_change_repo.expire_old(now.isoformat())
        # The revert window of confirmed changes closes on the same beat (#1848):
        # the previous address and the token's hash are kept exactly that long.
        closed = self._email_change_repo.close_revert_windows(now.isoformat())
        deleted_unconfirmed = self._email_change_repo.delete_expired_unconfirmed(now.isoformat())
        deleted_confirmed = self._email_change_repo.delete_confirmed_past_revert_window(now.isoformat())
        # #1946: a confirmed change with no readable ``confirmed_at`` / ``revert_expires_at``
        # is never selected by R-07b. Counted on every run, reported whenever it is non-zero.
        held_undated = held_undated_count(
            self._email_change_repo.count_undated_confirmed, task="expire_email_change_requests"
        )
        if held_undated:
            logger.warning("retention.held_undated", rule="R-07b", held_undated=held_undated)
        if affected or closed or deleted_unconfirmed or deleted_confirmed or held_undated:
            logger.info(
                "retention.expire_email_change_requests.completed",
                expired=affected,
                revert_windows_closed=closed,
                deleted_unconfirmed=deleted_unconfirmed,
                deleted_confirmed=deleted_confirmed,
                held_undated=held_undated,
            )
        return affected

    async def expire_data_exports(self, now: datetime) -> int:
        """Delete the bundles of exports past their R-05 window, **then** expire them.

        The window is the ``expires_at`` stamped at completion from
        ``RETENTION_EXPORT_FILE_RETENTION_HOURS`` (:meth:`process_data_export`).

        NFR-011 R-05 is "delete the file, set the status to expired" — both
        halves, in that order (#1767 GDPR-005). Until #1767 the status was
        flipped first, in the query that found the records: a failed delete
        left an ``expired`` export whose bundle — a full Art. 15 disclosure —
        still existed, and no later run looked at it again.

        Now the status is the proof: ``expired`` (with ``file_path`` cleared)
        is written only after the object is gone. A failed delete leaves the
        record as it was and the next hourly run retries it; downloads are
        already refused past ``expires_at`` (:meth:`prepare_export_download`).
        With no storage adapter wired a bundle cannot be deleted at all: the
        records are held, not expired, and the run logs one error.

        Returns the number of exports expired in this run.
        """
        due = self._export_repo.list_expiry_due(now.isoformat())
        expired = 0
        failed = 0
        held = 0
        for export in due:
            if export.key is None:
                continue
            if export.file_path:
                if self._storage_adapter is None:
                    held += 1
                    continue
                try:
                    await self._storage_adapter.delete_object(export.file_path)
                except Exception as exc:  # noqa: BLE001 — one bad object must not stall the rest
                    failed += 1
                    logger.warning(
                        "retention.expire_data_exports.object_delete_failed",
                        export_key=export.key,
                        # The storage error names the bundle key, which embeds the account key.
                        error=self._loggable_error(exc, export.user_key),
                        error_type=type(exc).__name__,
                    )
                    continue
            # ``update_fields`` (``keep_none=True``), not ``update``: this
            # repository merges, so a ``None`` on a full model never reaches the
            # payload and the record would keep pointing at a deleted object.
            try:
                self._export_repo.update_fields(
                    export.key,
                    {"status": "expired", "file_path": None, "file_size_bytes": None},
                )
            except NotFoundError:
                # Removed meanwhile (an account erasure): nothing left to expire.
                continue
            export.status = "expired"
            export.file_path = None
            export.file_size_bytes = None
            expired += 1
        if failed or held:
            logger.error(
                "retention.expire_data_exports.bundles_not_deleted",
                failed=failed,
                held_no_storage=held,
                expired=expired,
            )
        if expired:
            logger.info(
                "retention.expire_data_exports.completed",
                expired=expired,
            )
        return expired
