"""The linked accounts of a garden (REQ-055 §12, §21; F-46).

Who may do what follows the role in the garden (§21), never an admin scope. What ends a connection destroys its
permission here first; only then, without a lock, the service is told, and whatever comes of that changes nothing here.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta

import structlog

from app.common.datetimes import now_utc
from app.common.enums import (
    SocialConnectionScope,
    SocialConnectionStatus,
    TenantRole,
)
from app.common.exceptions import (
    ConnectionMissingError,
    ForbiddenError,
    NotFoundError,
    StoredDocumentInvalidError,
    WriteConflictError,
)
from app.common.log_privacy import log_tenant
from app.common.social_instance import SocialInstanceRules
from app.common.types import PlantIdentityKey, PlantInstanceKey, SocialConnectionKey, TenantKey, UserKey
from app.common.url_safety import APPRISE_RESOLVER_WORKERS
from app.domain.engines.encryption_engine import SecretKeyMismatchError
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.engines.social_connection_engine import SocialConnectionEngine
from app.domain.engines.social_secret_engine import SocialSecretEngine
from app.domain.interfaces.membership_repository import IMembershipRepository
from app.domain.interfaces.social_connection_repository import ISocialConnectionRepository
from app.domain.interfaces.social_provider import SocialProvider
from app.domain.models.social_connection import (
    ENDED_CONNECTION_RETENTION_DAYS,
    SocialAccount,
    SocialConnection,
    SocialProviderApp,
)
from app.domain.models.user import User
from app.domain.services.step_up_service import StepUpVerifier

logger = structlog.get_logger(__name__)

#: How long somebody waits for the service when they disconnect.
REVOKE_SECONDS = 15.0
#: The same for everything an erasure ends, together.
REVOKE_MANY_SECONDS = 60.0
#: How many servers are asked at the same time. Only as many that hang could keep a further one from being asked.
#: Well below the look-ups ``url_safety`` allows at once: one more than those is refused, not queued, and its server
#: would never hear of it.
REVOKE_SERVERS_AT_ONCE = APPRISE_RESOLVER_WORKERS // 2


class SocialConnectionService:
    def __init__(
        self,
        repo: ISocialConnectionRepository,
        membership_repo: IMembershipRepository,
        step_up_verifier: StepUpVerifier,
        secrets: SocialSecretEngine,
        rules: SocialInstanceRules,
        providers: Mapping[str, SocialProvider],
        *,
        revoke_seconds: float = REVOKE_SECONDS,
        revoke_many_seconds: float = REVOKE_MANY_SECONDS,
    ) -> None:
        self._repo = repo
        self._memberships = membership_repo
        self._step_up_verifier = step_up_verifier
        self._secrets = secrets
        self._rules = rules
        self._providers = providers
        self._revoke_seconds = revoke_seconds
        self._revoke_many_seconds = revoke_many_seconds

    @property
    def providers(self) -> list[SocialProvider]:
        """Those an account can be linked at here; none while linked accounts are off."""
        return list(self._providers.values())

    # ── Reading ───────────────────────────────────────────────────────

    def list_window(self, *, tenant_key: TenantKey, offset: int, limit: int) -> list[SocialConnection]:
        return self._repo.list_window(tenant_key=tenant_key, offset=offset, limit=limit)

    def get(self, connection_key: SocialConnectionKey, *, tenant_key: TenantKey) -> SocialConnection:
        """One of another garden is missing like one that never was (PS-SEC-034)."""
        connection = self._repo.get(connection_key, tenant_key=tenant_key)
        if connection is None:
            raise ConnectionMissingError
        return connection

    def get_of_plant(
        self, connection_key: SocialConnectionKey, *, plant_key: PlantInstanceKey, tenant_key: TenantKey
    ) -> SocialConnection:
        """The same for one of another plant of the garden: for whoever reaches a connection through a plant."""
        connection = self._repo.get_of_plant(connection_key, plant_key=plant_key, tenant_key=tenant_key)
        if connection is None:
            raise ConnectionMissingError
        return connection

    # ── Linking ───────────────────────────────────────────────────────

    def authorize_link(
        self,
        scope: SocialConnectionScope,
        instance: str,
        *,
        tenant_key: TenantKey,
        actor: User,
        current_password: str | None,
        step_up_code: str | None,
        step_up_token: str | None,
        authenticated_with_api_key: bool,
        client_ip: str | None,
    ) -> str:
        """Before anybody is sent to the service: may ``actor`` link an account there? Returns the server's name.

        For the whole garden the step-up stands here and not in :meth:`link`: in between the person signs in at the
        service, and a step-up is good for one act only.
        """
        self._require_may_link(scope, tenant_key=tenant_key, actor=actor)
        if scope == SocialConnectionScope.TENANT:
            self._step_up_verifier.verify(
                actor,
                action="social_connection_create",
                target=tenant_key,
                echo_ok=True,
                password=current_password,
                code=step_up_code,
                reauth_token=step_up_token,
                authenticated_with_api_key=authenticated_with_api_key,
                client_ip=client_ip,
            )
        return self._rules.require_reachable(instance)

    def link(
        self,
        app: SocialProviderApp,
        account: SocialAccount,
        *,
        scope: SocialConnectionScope,
        identity_key: PlantIdentityKey | None,
        token: str,
        granted_scopes: Sequence[str],
        tenant_key: TenantKey,
        actor: User,
    ) -> SocialConnection:
        """Store what the service granted. It waits for the confirmation of the person who linked it (PS-SEC-016).

        Only after :meth:`authorize_link`. The role and the operator's list are checked again: both can have changed
        while the person was away.
        """
        self._require_may_link(scope, tenant_key=tenant_key, actor=actor)
        self._rules.domain(app.instance_domain)
        connection = self._repo.create(
            SocialConnection(
                tenant_key=tenant_key,
                scope=scope,
                identity_key=identity_key,
                provider_key=app.provider_key,
                provider_app_key=app.key,
                provider_app_version=app.app_version,
                instance_domain=app.instance_domain,
                access_token_encrypted=self._secrets.encrypt(token),
                granted_scopes=list(granted_scopes),
                account=account,
                status=SocialConnectionStatus.PENDING_CONFIRMATION,
                created_by=actor.key or "",
            )
        )
        logger.info("social_connection_created", tenant=log_tenant(tenant_key), scope=scope)
        return connection

    # ── Changing ──────────────────────────────────────────────────────

    def pause(self, connection_key: SocialConnectionKey, *, tenant_key: TenantKey, actor: User) -> SocialConnection:
        return self._set_paused(connection_key, True, tenant_key=tenant_key, actor=actor)

    def resume(self, connection_key: SocialConnectionKey, *, tenant_key: TenantKey, actor: User) -> SocialConnection:
        return self._set_paused(connection_key, False, tenant_key=tenant_key, actor=actor)

    def _set_paused(
        self, connection_key: SocialConnectionKey, paused: bool, *, tenant_key: TenantKey, actor: User
    ) -> SocialConnection:
        connection = self.get(connection_key, tenant_key=tenant_key)
        role = self._role(actor, tenant_key)
        if not self._may_manage(connection.scope, role):
            raise ForbiddenError("Pausing this account requires another role in the garden.")
        change = SocialConnectionEngine.paused if paused else SocialConnectionEngine.resumed
        _, changed = self._repo.change(
            connection_key,
            lambda stored: change(stored, now=now_utc()),
            tenant_key=tenant_key,
            actor_key=actor.key or "",
        )
        return changed

    def disconnect(
        self,
        provider_key: str,
        connection_key: SocialConnectionKey,
        *,
        tenant_key: TenantKey,
        actor: User,
        current_password: str | None,
        step_up_code: str | None,
        step_up_token: str | None,
        authenticated_with_api_key: bool,
        client_ip: str | None,
    ) -> SocialConnection | None:
        """Destroy the permission, then tell the service. Who disconnects again gets the same answer.

        ``None``: it has ended and cannot be shown, because its document cannot be read.
        """
        holder = self._repo.holder_of(connection_key, tenant_key=tenant_key)
        if holder is None or holder.provider_key not in (provider_key, None):
            raise ConnectionMissingError
        role = self._role(actor, tenant_key)
        is_lead = role is not None and MembershipEngine.can_delete_resource(role)
        is_own = (
            holder.is_of_plant
            and holder.created_by == actor.key
            and self._may_manage(SocialConnectionScope.IDENTITY, role)
        )
        if not (is_lead or is_own):
            raise ForbiddenError("Only the person who linked this account, or a lead, can disconnect it.")
        if not holder.is_of_plant:
            self._step_up_verifier.verify(
                actor,
                action="social_connection_disconnect",
                target=connection_key,
                echo_ok=True,
                password=current_password,
                code=step_up_code,
                reauth_token=step_up_token,
                authenticated_with_api_key=authenticated_with_api_key,
                client_ip=client_ip,
            )
        ended = self._repo.end_one(connection_key, tenant_key=tenant_key, actor_key=actor.key or "", now=now_utc())
        if ended is not None:
            logger.info("social_connection_revoked", tenant=log_tenant(tenant_key), cause="disconnect")
            self._tell_services([ended], seconds=self._revoke_seconds)
        try:
            return self._repo.get(connection_key, tenant_key=tenant_key)
        except StoredDocumentInvalidError:
            return None

    # ── Erasure ───────────────────────────────────────────────────────

    def end_all_of_user(self, user_key: UserKey) -> None:
        """Before the account is erased: also the accounts of whole gardens that this person linked (PS-PRI-052)."""
        self._end_all(self._repo.end_all_of_user(user_key, now=now_utc()), cause="account_erasure")

    def end_all_of_tenant(self, tenant_key: TenantKey) -> None:
        """Before the garden is erased."""
        self._end_all(self._repo.end_all_of_tenant(tenant_key=tenant_key, now=now_utc()), cause="tenant_erasure")

    def _end_all(self, ended: list[SocialConnection], *, cause: str) -> None:
        if ended:
            logger.info("social_connection_revoked", count=len(ended), cause=cause)
            self._tell_services(ended, seconds=self._revoke_many_seconds)

    # ── Nightly ───────────────────────────────────────────────────────

    def purge(self, *, now: datetime) -> dict[str, int]:
        """Without a call to any service (NFR-011 R-30): also while linked accounts are off.

        A step that fails does not keep the later ones from being done; the first error is raised after them.
        """
        before = now - timedelta(days=ENDED_CONNECTION_RETENTION_DAYS)
        steps: tuple[tuple[str, Callable[[], dict[str, int]]], ...] = (
            ("settle", lambda: {"settled": self._repo.settle_leftovers(now=now)}),
            ("remove", lambda: {"removed": self._repo.purge_ended(before=before)}),
            ("apps", lambda: {"apps": self._repo.drop_unused_apps(before=before)}),
            ("renew", self._renew_secrets),
        )
        done: dict[str, int] = {}
        failed: Exception | None = None
        for name, step in steps:
            try:
                done |= step()
            except Exception as exc:
                logger.error("social_connections_purge_step_failed", step=name, error_type=type(exc).__name__)
                failed = failed or exc
        if failed is not None:
            raise failed
        return done

    def _renew_secrets(self) -> dict[str, int]:
        """Everything under the newest key, so that an earlier one can be taken out of the configuration (PS-SEC-039).

        ``unreadable`` must be zero before that: what it counts needs a key that is no longer there.
        """
        renewed = unreadable = 0
        for secret in self._repo.secrets():
            try:
                ciphertext = self._secrets.renewed(secret.ciphertext)
            except SecretKeyMismatchError:
                unreadable += 1
                continue
            if ciphertext is not None:
                renewed += self._repo.replace_secret(secret, ciphertext)
        return {"renewed": renewed, "unreadable": unreadable}

    # ── Helpers ───────────────────────────────────────────────────────

    def _role(self, actor: User, tenant_key: TenantKey) -> TenantRole | None:
        membership = self._memberships.get_by_user_and_tenant(actor.key or "", tenant_key)
        return membership.role if membership is not None and membership.is_active else None

    @staticmethod
    def _may_manage(scope: SocialConnectionScope, role: TenantRole | None) -> bool:
        """§21 — a plant's account: growers and leads. The whole garden's: leads."""
        if role is None:
            return False
        if scope == SocialConnectionScope.TENANT:
            return MembershipEngine.can_delete_resource(role)
        return MembershipEngine.can_edit_resource(role)

    def _require_may_link(self, scope: SocialConnectionScope, *, tenant_key: TenantKey, actor: User) -> None:
        if not self._may_manage(scope, self._role(actor, tenant_key)):
            raise ForbiddenError("Linking this account requires another role in the garden.")

    def _tell_services(self, ended: Sequence[SocialConnection], *, seconds: float) -> None:
        """Ask each service to withdraw a permission that is already destroyed here, for ``seconds`` in all.

        In threads of their own: no provider can hold the caller longer, whatever it does. One thread asks one server
        at a time, so that a server that hangs takes no time from the others. What is not confirmed in time stays
        marked, and the person is told to withdraw it at the service.
        """
        servers: dict[str, list[SocialConnection]] = {}
        for connection in ended:
            servers.setdefault(connection.instance_domain, []).append(connection)
        waiting = iter(list(servers.values()))  # shared: the threads take turns with it
        confirmed: list[SocialConnection] = []
        is_over = threading.Event()

        def ask() -> None:
            for of_one_server in waiting:
                for connection in of_one_server:
                    if is_over.is_set():
                        return
                    if self._is_withdrawn(connection):
                        confirmed.append(connection)

        asking: list[threading.Thread] = [
            threading.Thread(target=ask, name="social-revoke", daemon=True)
            for _ in range(min(len(servers), REVOKE_SERVERS_AT_ONCE))
        ]
        until = time.monotonic() + seconds
        thread: threading.Thread
        for thread in asking:
            thread.start()
        for thread in asking:
            thread.join(max(0.0, until - time.monotonic()))
        is_over.set()
        for connection in list(confirmed):
            try:
                self._repo.note_remote_revoke(connection.key or "", tenant_key=connection.tenant_key)
            except WriteConflictError:  # a hint less; the permission is gone on both sides
                logger.warning("social_connection_note_failed")
        if len(confirmed) < len(ended):
            logger.warning("social_connection_remote_revoke_failed", count=len(ended) - len(confirmed))

    def _is_withdrawn(self, connection: SocialConnection) -> bool:
        """``Exception``: also what nobody foresaw in a provider must not keep the permission alive anywhere else."""
        try:
            provider = self._providers[connection.provider_key]
            app = self._repo.get_app(connection.provider_app_key)
            if app is None:
                raise NotFoundError("SocialProviderApp", connection.provider_app_key)
            self._rules.domain(app.instance_domain)
            secret = self._secrets.decrypt(app.client_secret_encrypted)
            token = self._secrets.decrypt(connection.access_token_encrypted or "")
            provider.revoke(app, client_secret=secret, token=token)
        except Exception as exc:
            # The type only: the text of a provider's error can carry what was sent.
            logger.warning("social_revoke_failed", error_type=type(exc).__name__)
            return False
        return True
