from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Cookie, Depends, Header, Path, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.datastructures import Headers

from app.common.dependencies import get_auth_provider, get_tenant_service, get_token_engine
from app.common.enums import AdminScope, TenantRole
from app.common.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.common.request_context import bind_actor, bind_tenant
from app.common.request_ip import resolve_client_ip
from app.config.settings import settings
from app.core.permissions import Action, ResourceType
from app.domain.engines.full_auth_provider import is_api_key_authorization
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.interfaces.auth_provider import IAuthProvider
from app.domain.models.auth import api_key_scope_admits
from app.domain.models.membership import Membership
from app.domain.models.tenant import Tenant
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User, allows_interactive_auth
from app.domain.services.tenant_service import TenantService

# Declared as a FastAPI security scheme (not a raw Header parameter) so the
# generated OpenAPI document carries `components.securitySchemes` and a
# `security` requirement on every protected operation. `auto_error=False`
# keeps resolution manual: the auth provider decides how a missing or
# malformed header fails (light mode resolves to the anonymous system user).
bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    description="JWT access token or `kp_`-prefixed service-account API key.",
)


def bearer_token_claims_platform_admin(headers: Headers) -> bool:
    """Whether the request carries an access token this installation signed that claims platform admin.

    A PRE-FILTER only, for ``RequestBodyLimitMiddleware``, which decides the tenant import's body ceiling before
    FastAPI parses the body (SEC-001 of the #3140 review): only such a request gets the import's large ceiling,
    so an anonymous or ordinary caller cannot spool an archive-sized body. Expiry is not checked (a token at most
    as old as a refresh token): an admin whose token just expired gets the route's ``401`` and the client's
    refresh, not a misleading ``413``. The claim is informative (the token generation is not checked either);
    the route's ``require_platform_admin`` reading the memberships stays the gate. An API key never passes.
    """
    raw = headers.get("authorization") or ""
    scheme, _, token = raw.partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token or is_api_key_authorization(raw):
        return False
    return get_token_engine().signed_platform_admin_claim(
        token, max_age_seconds=settings.refresh_token_expire_days * 24 * 3600
    )


def _raw_authorization(credentials: HTTPAuthorizationCredentials | None) -> str | None:
    """Rebuild the raw Authorization header value the auth providers expect."""
    if credentials is None:
        return None
    return f"{credentials.scheme} {credentials.credentials}"


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    auth_provider: IAuthProvider = Depends(get_auth_provider),
) -> User:
    """Extract and validate user from Bearer token, API key, or system user.

    The client address is resolved here and handed to the provider (#1850): an
    API key's ``ip_allowlist`` is decided on it, through the same implementation
    the MCP authenticator uses.
    """
    return _resolve_principal(request, credentials, auth_provider, optional=False)  # type: ignore[return-value]


#: The refusal a tenant-scoped API key gets on an account-level route (#1851).
SCOPED_KEY_ON_ACCOUNT_ROUTE = "This API key is restricted to one tenant and cannot act on the account."


def require_account_principal(user: User = Depends(get_current_user)) -> User:
    """The caller, refused when it is a tenant-scoped API key (#1851, REQ-023).

    A key restricted to one tenant (``tenant_scope``) binds on every route that
    resolves a tenant (#1817). A route that resolves *no* tenant acts on the
    owner's whole account — its credentials, sessions, linked providers, other
    API keys, its GDPR rights over every tenant, the tenants it creates or joins.
    A scoped key acting there would be the whole account again, so such a route
    depends on this instead of on :func:`get_current_user`. Sessions and
    unscoped keys pass unchanged.

    Which routes take this and which admit a scoped key is decided per route
    class in REQ-023 and held by
    ``tests/unit/guards/test_scoped_keys_on_routes_without_a_tenant.py``.
    """
    if _key_scope(user):
        raise ForbiddenError(SCOPED_KEY_ON_ACCOUNT_ROUTE)
    return user


def get_authenticated_with_api_key(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> bool:
    """Whether this request authenticated with an API key rather than a session (#1791 review SEC-001).

    ``get_current_user`` resolves a ``kp_`` key to the account that owns it —
    a *human* account too, since every account may issue keys. An action that
    demands a step-up re-authentication must refuse such a request: the key is
    a long-lived credential stored in some integration, not a person present.
    """
    return is_api_key_authorization(_raw_authorization(credentials))


def refuse_api_key(via_api_key: bool = Depends(get_authenticated_with_api_key)) -> None:
    """403 for a request that carries an API key, tenant-scoped or not: the route is for a signed-in person."""
    if via_api_key:
        raise ForbiddenError("This route is for a signed-in session, not for an API key.")


def get_current_user_optional(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    auth_provider: IAuthProvider = Depends(get_auth_provider),
) -> User | None:
    """Extract user from Bearer token, or return None if no token."""
    return _resolve_principal(request, credentials, auth_provider, optional=True)


#: Where one request keeps the principal it resolved (#1850).
_PRINCIPAL_STATE = "kp_principal"


def _resolve_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
    auth_provider: IAuthProvider,
    *,
    optional: bool,
) -> User | None:
    """Resolve the request's principal once, whichever of the two dependencies asks first.

    FastAPI caches a dependency per request, but ``get_current_user`` and
    ``get_current_user_optional`` are two dependencies: a route whose tree holds
    both would authenticate twice, and an API key's ``rate_limit_per_minute``
    would count one request as two (#1850). The resolved principal is therefore
    kept on the request for the header it was resolved from. A required
    resolution after an optional one that found nobody still raises.
    """
    authorization = _raw_authorization(credentials)
    cached = getattr(request.state, _PRINCIPAL_STATE, None)
    if cached is not None and cached[0] == authorization and (optional or cached[1] is not None):
        return cached[1]
    client_ip = resolve_client_ip(request)
    if optional:
        user = auth_provider.resolve_user_optional(authorization, client_ip=client_ip)
    else:
        user = auth_provider.resolve_user(authorization, client_ip=client_ip)
    setattr(request.state, _PRINCIPAL_STATE, (authorization, user))
    # The request's log lines, the tasks it dispatches and its error events name
    # the principal by pseudonym from here on (#2130).
    if user is not None:
        is_signed_in = not is_api_key_authorization(authorization) and allows_interactive_auth(user)
        bind_actor(user.key, is_signed_in=is_signed_in)
    return user


def resolved_principal_key(request: Request) -> str | None:
    """The key of the principal this request already resolved, or ``None`` (#2109).

    Reads what :func:`_resolve_principal` stored — it never resolves anything
    itself — so a rate-limit key function that runs after the route's
    dependencies can bucket on the account without authenticating twice.
    """
    cached = getattr(request.state, _PRINCIPAL_STATE, None)
    user = cached[1] if isinstance(cached, tuple) and len(cached) == 2 else None
    return user.key if isinstance(user, User) and user.key else None


def get_refresh_token_from_cookie(
    kp_refresh: str | None = Cookie(default=None, description="HttpOnly refresh-token cookie set by the login flow."),
) -> str:
    """Extract refresh token from HttpOnly cookie."""
    if not kp_refresh:
        raise UnauthorizedError("Missing refresh token cookie.")
    return kp_refresh


#: The single refusal message for *every* case in which a caller-supplied tenant
#: slug is not honoured — unknown slug and no active membership, on both surfaces
#: that take a slug from the caller (the ``/t/{slug}/`` path parameter and the
#: :data:`ACTIVE_TENANT_HEADER`). Deliberately says nothing about whether the slug
#: exists: answering "unknown tenant" for one case and "not a member" for the
#: other would turn any authenticated request into a tenant-existence oracle
#: (R2 / REQ-025 minimisation). Kept as one constant so the raise sites cannot
#: drift into distinguishable answers.
_ACTIVE_TENANT_DENIED = "You do not have access to the requested tenant."


def _key_scope(user: User) -> str | None:
    """The tenant restriction of the API key *user* authenticated with, if any (#1817).

    Read with ``getattr`` rather than as an attribute because the resolvers are
    also driven with lightweight principal doubles across the test suite; a
    double without the field stands for a session caller, which is exactly what
    ``None`` means. A real :class:`User` always carries the field — the tests in
    ``tests/unit/common/test_api_key_tenant_scope.py`` build real ones, so a
    rename of the field turns them red instead of making this read inert.
    """
    return getattr(user, "api_key_tenant_scope", None)


def _membership_for_slug(
    tenant_service: TenantService,
    user_key: str,
    slug: str,
    *,
    key_scope: str | None,
) -> tuple[Tenant, Membership]:
    """Resolve a caller-supplied tenant *slug* and prove their active membership in it.

    The **one** place where an untrusted slug becomes a tenant (#1091, ADR-009).
    Both surfaces that accept a slug from the caller go through here:

    * :func:`get_current_tenant` — the ``/t/{slug}/`` **path** parameter, on the
      ~54 tenant-scoped routers;
    * :func:`_resolve_active_tenant` — the :data:`ACTIVE_TENANT_HEADER` on the
      global-but-tenant-aware catalogues.

    One helper rather than two, and one message constant rather than two literals,
    because the property that matters is a *comparison between* the surfaces: as
    long as they refuse identically, a caller learns nothing from probing either.
    Two copies of "raise 403 here" pass their own tests individually and drift the
    first time one of them is edited (A-11 exists because exactly that drift was
    already shipped: the path surface answered 404, the header surface 403).

    ``key_scope`` is the ``tenant_scope`` of the API key the request
    authenticated with (``User.api_key_tenant_scope``; ``None`` for a session).
    Keyword-only and without a default on purpose (#1817): every caller must
    state the scope it holds, so a new call site cannot silently resolve a
    tenant on the key owner's memberships alone — the defect this closes, where
    a key scoped to tenant A acted in any tenant B its owner was a member of.

    A **deactivated** tenant (``is_active == false``, set by a platform admin
    through ``PATCH /admin/platform/tenants/{key}``, REQ-024 AK-56) resolves for
    nobody (#2105). Its memberships stay stored and active — reactivating the
    tenant restores every member's access unchanged — but while it is
    deactivated it answers exactly like a slug that names no tenant. Until #2105
    only ``GET /tenants`` hid it; every member who knew the slug kept reading and
    writing through the path and the header. Platform administration is not
    affected: it addresses tenants by key on ``/admin/platform/...`` behind
    :func:`require_platform_admin`, which never passes through here.

    Raises:
        ForbiddenError: The slug names a tenant that does not exist, a
            deactivated one, one the caller holds no *active* membership in, or
            one the API key's scope does not admit — refused with the same
            :data:`_ACTIVE_TENANT_DENIED` message, so the cases are one answer.
            Notably **not** the 404 ``get_tenant_by_slug`` raises: that body
            named the entity type *and* echoed the probed slug, so it answered
            "does this tenant exist?" for any authenticated caller.
    """
    try:
        tenant = tenant_service.get_tenant_by_slug(slug)
    except NotFoundError as exc:
        raise ForbiddenError(_ACTIVE_TENANT_DENIED) from exc

    if not tenant.is_active:
        raise ForbiddenError(_ACTIVE_TENANT_DENIED)

    if not api_key_scope_admits(key_scope, tenant_key=tenant.key or ""):
        raise ForbiddenError(_ACTIVE_TENANT_DENIED)

    membership = tenant_service.get_membership(user_key, tenant.key or "") if user_key else None
    if not membership or not membership.is_active:
        raise ForbiddenError(_ACTIVE_TENANT_DENIED)
    return tenant, membership


def get_current_tenant(
    tenant_slug: str = Path(description="URL slug of the tenant the request is scoped to (REQ-024)."),
    user: User = Depends(get_current_user),
    tenant_service: TenantService = Depends(get_tenant_service),
) -> TenantContext:
    """Resolve the tenant from the ``/t/{slug}/`` path segment and verify membership.

    The path-bound counterpart of :func:`get_active_tenant_context`: same
    question ("which tenant is this request acting in, and with what standing?"),
    different carrier for the slug. Both delegate the slug→tenant→membership step
    to :func:`_membership_for_slug`, which is what keeps their refusals identical.

    Refusal is a 403 for **both** invalid cases — an unknown slug and a tenant the
    caller is not an active member of (#1091 A-11, ADR-009). Before that alignment
    this dependency forwarded the 404 from
    :meth:`TenantService.get_tenant_by_slug` for the first case, which made every
    ``/t/{slug}/`` route a tenant-existence oracle: a caller could distinguish "no
    such tenant" from "it exists, you are just not in it" by the status code
    alone, and the 404 body spelled out the probed slug in both its ``message``
    and its ``details``.
    """
    tenant, membership = _membership_for_slug(tenant_service, user.key or "", tenant_slug, key_scope=_key_scope(user))
    # Recorded on the request's telemetry holder, not with ``bind_contextvars``:
    # this dependency runs in a worker thread on a copy of the request context,
    # and a contextvar set there is lost when it returns (#2130).
    bind_tenant(tenant.key)

    return TenantContext(
        tenant_key=tenant.key or "",
        tenant_slug=tenant.slug,
        user_key=user.key or "",
        role=membership.role,
        admin_scopes=membership.admin_scopes,
    )


#: Where one request keeps the tenant :func:`get_budgeted_tenant` admitted it to, for the per-tenant rate limit.
_TENANT_BUDGET_STATE = "kp_tenant_budget"


def get_budgeted_tenant(request: Request, ctx: TenantContext = Depends(get_current_tenant)) -> TenantContext:
    """:func:`get_current_tenant`, plus a record of the verified tenant for a per-tenant rate limit.

    The record is the tenant the caller is an **active member** of, not the slug in the path: a key function
    reading the path would let a caller spend another tenant's budget by naming its slug (GP-NFR-056).
    """
    setattr(request.state, _TENANT_BUDGET_STATE, ctx.tenant_key)
    return ctx


def resolved_tenant_budget_key(request: Request) -> str | None:
    """The tenant :func:`get_budgeted_tenant` admitted this request to, or ``None``.

    Reads what the dependency stored and resolves nothing itself (as :func:`resolved_principal_key` does), so a
    rate-limit key function that runs after the route's dependencies can bucket on the verified tenant.
    """
    value = getattr(request.state, _TENANT_BUDGET_STATE, None)
    return value if isinstance(value, str) and value else None


#: Name of the request header that carries the tenant a caller is acting in on a
#: global (path-less tenant-aware) route — the mechanism ADR-009 records. The
#: value is a tenant **slug**, not a key: it is human-readable, it is what the
#: ``/api/v1/t/{slug}/`` routes already bind, and it is what the frontend keeps in
#: ``kp_active_tenant_slug``. Exported so routers, tests and the frontend contract
#: can name it once.
ACTIVE_TENANT_HEADER = "X-Active-Tenant"

#: The header parameter both resolvers declare. Written in the ``Annotated`` form
#: (``Annotated[str | None, Header(...)] = None``) rather than as a
#: ``Header(default=None, ...)`` *default value*: FastAPI reads both, but only
#: this one leaves the Python default a real ``None``, so the resolvers stay
#: callable as plain functions — which is how every unit test and the two
#: pre-#1091 test modules invoke them. With the default-value form those calls
#: receive the ``Header`` marker object itself and fail on it.
ActiveTenantHeader = Annotated[
    str | None,
    Header(
        alias=ACTIVE_TENANT_HEADER,
        description=(
            "Slug of the tenant the caller is acting in, for global (path-less) tenant-aware routes "
            "such as the species and botanical-family catalogues (ADR-009, REQ-049 §2.11). "
            "Omit it to act in your personal tenant. A slug you hold no active membership in is refused with 403."
        ),
    ),
]


@dataclass(frozen=True)
class _ActiveTenant:
    """The tenant one request is acting in, as resolved from header or personal fallback.

    ``membership`` is a *callable* rather than a value on purpose: the read path
    (:func:`get_active_tenant_key`) needs only the key and must not pay for a
    membership lookup it never reads, while the context path needs the role. On
    the header path the membership has already been fetched and validated, so the
    callable just hands it back — the lookup happens at most once either way.
    """

    key: str
    tenant: Tenant | None
    membership: Callable[[], Membership | None]

    @property
    def slug(self) -> str:
        return self.tenant.slug if self.tenant else ""


def _resolve_active_tenant(
    user: User,
    tenant_service: TenantService,
    active_tenant_slug: str | None,
) -> _ActiveTenant:
    """Resolve *which tenant* this request acts in — the one shared resolution (ADR-009).

    Both public resolvers below delegate here, so the read scope
    (:func:`get_active_tenant_key`), the write stamping
    (:data:`get_creating_tenant_key`) and the role decision
    (:func:`get_active_tenant_context`) can never end up on different notions of
    "the caller's tenant". A second, copy-pasted resolution is the drift this
    function exists to make impossible.

    Two input classes:

    * **No header** (absent, empty or whitespace-only — see
      :func:`get_active_tenant_key` for why blank counts as absent): the caller's
      personal tenant, ``""`` when they have none or it is deactivated (#2105).
      Otherwise unvalidated, exactly as before
      #1091 — a user's own personal tenant needs no membership proof, and the
      fallback must stay fail-open-to-*narrow* (global-only), never an error.
      A **service account** has no personal fallback at all and resolves to ``""``
      (#1122); see the inline note below for why that is pinned rather than left
      to the shape of the data.
    * **A slug**: resolved and then *validated*. The caller must hold an active
      membership in it; otherwise the request is refused.

    Raises:
        ForbiddenError: The header names a tenant that does not exist, or one the
            caller holds no active membership in. Both raise the same message —
            see :func:`_membership_for_slug` and :data:`_ACTIVE_TENANT_DENIED`.
            Never a silent fallback to the personal tenant or to global scope:
            acting in the wrong tenant is the confusion this mechanism removes, so
            an unhonourable header fails the request instead of quietly changing
            its meaning.
    """
    user_key = user.key or ""
    slug = (active_tenant_slug or "").strip()

    if not slug:
        # A **service account** (REQ-023 M2M: Home Assistant, Grafana, CI/CD) has
        # no personal-tenant fallback (#1122). It participates in this mechanism
        # exactly like an interactive caller in every other respect — through a
        # real membership, named by a real header — but "which tenant did this
        # machine mean?" has no implicit answer, so the answer is none: global
        # scope, the same fail-safe an anonymous caller gets.
        #
        # This is a *rule*, not an observation. Nothing creates a personal tenant
        # for a service account today, so the lookup below would return ``None``
        # and the effect would be identical — by accident of the data. The day an
        # admin, a migration or a fixture gives one to a service account, every
        # header-less M2M call would silently start acting inside a tenant. That
        # is a widening with no code change to announce it, which §2.11 forbids;
        # deciding it here turns the accident into a guarantee.
        if user.account_type == "service":
            return _ActiveTenant(key="", tenant=None, membership=lambda: None)
        personal = tenant_service.get_personal_tenant(user_key)
        # A deactivated personal tenant (#2105) is no fallback: the request
        # narrows to global scope — the same fail-open-to-narrow answer a user
        # without a personal tenant gets — rather than reading and writing a
        # tenant a platform admin switched off.
        if personal is not None and not personal.is_active:
            personal = None
        # An API key restricted to one tenant (#1817) keeps the personal fallback
        # only when that *is* its tenant. The fallback names a tenant without a
        # slug, so it never passes :func:`_membership_for_slug`; without this a
        # key scoped to an organisation would read and write its owner's personal
        # tenant on every header-less call. Narrowed to global scope instead —
        # the same fail-safe a service account gets above.
        scope = _key_scope(user)
        if scope and personal is not None and not api_key_scope_admits(scope, tenant_key=personal.key or ""):
            return _ActiveTenant(key="", tenant=None, membership=lambda: None)
        key = personal.key if personal and personal.key else ""
        return _ActiveTenant(
            key=key,
            tenant=personal,
            membership=(lambda: tenant_service.get_membership(user_key, key)) if (user_key and key) else (lambda: None),
        )

    # The slug came from an untrusted header, so it takes the same validated route
    # a ``/t/{slug}/`` path segment takes — including the 404→403 conversion that
    # keeps both surfaces free of a tenant-existence oracle.
    tenant, membership = _membership_for_slug(tenant_service, user_key, slug, key_scope=_key_scope(user))
    return _ActiveTenant(key=tenant.key or "", tenant=tenant, membership=lambda: membership)


def get_active_tenant_key(
    user: User = Depends(get_current_user),
    tenant_service: TenantService = Depends(get_tenant_service),
    active_tenant_slug: ActiveTenantHeader = None,
) -> str:
    """Resolve the caller's active tenant on a *global-but-tenant-aware* route (F-5, #808).

    Design note — tenant resolution for global routes (#808 A1, resolved by ADR-009)
    -------------------------------------------------------------------------------
    Most tenant-scoped surfaces live under ``/api/v1/t/{slug}/`` and resolve
    their tenant with :func:`get_current_tenant`, which reads the ``tenant_slug``
    *path parameter* and verifies membership. A handful of catalogues, however,
    are mounted **globally** — ``/api/v1/species`` and ``/api/v1/botanical-
    families`` are the first — because their rows are a *hybrid catalogue*: global
    seed data (``tenant_key == ""``) shared by everyone, plus a tenant's own
    additions. Those routes carry no ``{slug}`` segment, so ``get_current_tenant``
    structurally cannot bind there. Before this resolver they therefore had **no**
    tenant context at all, and the reads returned every tenant's rows to every
    caller — the leak F-5 closes.

    This dependency is that missing mechanism. It answers a single question —
    *"which tenant is this caller acting in, on a route that names none?"* — and
    is deliberately the **one** resolver shared by both the read path (species /
    botanical-family listing) and the write path (species create, via the
    :data:`get_creating_tenant_key` alias below), so read scope and write stamping
    can never drift onto different notions of "the caller's tenant".

    The signal (#1091, ADR-009, REQ-049 §2.11):
        The :data:`ACTIVE_TENANT_HEADER` (``X-Active-Tenant``) request header
        carries the **slug** of the tenant the caller is acting in. It is declared
        here as a FastAPI ``Header`` parameter, so every operation that depends on
        this resolver advertises it in the generated OpenAPI document rather than
        it being an undocumented side channel. A slug the caller holds no *active*
        membership in — and an unknown slug, indistinguishably — is refused with
        403; see :func:`_resolve_active_tenant`.

    Without the header:
        The caller's auto-created **personal** tenant — the single ``PERSONAL``
        tenant every user owns since registration (REQ-024), resolved by
        :meth:`TenantService.get_personal_tenant`. This is the pre-#1091
        behaviour, kept byte-for-byte: a single-tenant caller (the common case)
        and every existing client are unaffected by the new mechanism.

    An empty or whitespace-only header value counts as *absent*, deliberately:
        A client that clears its active tenant may send the header empty rather
        than dropping it from the request, and "" is not the name of a tenant.
        Treating it as a lookup would refuse exactly those callers with a 403 for
        having no org context — a fail-*closed* answer to the one input that
        unambiguously means "no org context".

    Behaviour when there is no resolvable tenant (anonymous / light-mode /
    a user without a personal tenant, and no header):
        Returns ``""``. Because the read predicate is the three-arm hybrid union
        (:func:`~app.data_access.arango.tenant_scope.tenant_union_predicate`), an
        empty key collapses the union to *global-only* (``tenant_key == "" OR
        null``). So a caller with no tenant sees exactly the shared seed catalogue
        and nothing tenant-owned — never an error, never a foreign tenant's rows.
        This is the fail-safe direction: absence of context narrows visibility, it
        never widens it. Note the asymmetry that makes the whole design safe:
        *absence* of context narrows, a *rejected* context fails the request; only
        a validated header widens anything.

    Scope (R6): the header binds exactly the surfaces that depend on this
    resolver — the species, cultivar, botanical-family and companion-planting
    catalogues. ``/api/v1/t/{slug}/`` routes keep binding their tenant from the
    path (:func:`get_current_tenant`), and favourites stay personal across
    tenants; a future consumer opts in by depending on this function.
    """
    key = _resolve_active_tenant(user, tenant_service, active_tenant_slug).key
    bind_tenant(key)
    return key


def get_active_tenant_context(
    user: User = Depends(get_current_user),
    tenant_service: TenantService = Depends(get_tenant_service),
    active_tenant_slug: ActiveTenantHeader = None,
) -> TenantContext:
    """Resolve the caller's active tenant into a role-bearing context (SEC-002, #808; #1091).

    The *write* sibling of :func:`get_active_tenant_key`. A global-but-tenant-aware
    *read* only needs the tenant *key* to scope the hybrid-catalogue union; a
    *mutation* additionally needs the caller's domain *role* — a viewer must not
    write (REQ-049 §2.3) — and their admin scopes. This mirrors
    :func:`get_current_tenant`, but binds the tenant from the
    :data:`ACTIVE_TENANT_HEADER` (falling back to the personal tenant) because the
    global route (``/api/v1/species``) carries no ``/t/{slug}/`` segment to bind
    to. Crucially it does not re-derive that tenant: it calls the very same
    :func:`_resolve_active_tenant` the read path calls, so a mutation's ownership
    stamp can never drift from the read scope, and an invalid header fails here
    exactly as it fails there.

    The role comes from the membership **in the resolved tenant** (#1091 R3): an
    organisation viewer acting in their club is a ``viewer`` here, never the
    ``lead`` of their own personal tenant. Reading the role from the wrong tenant
    would hand every user lead rights everywhere — the defect this binding exists
    to prevent.

    A caller with no resolvable personal tenant / no active membership (and no
    header) resolves to an empty tenant at the lowest role
    (:attr:`TenantRole.VIEWER`) — fail-safe: absence of context yields the least
    privilege, never more. The light-mode operator (REQ-027) is admitted via the
    separate platform-admin bypass (:func:`get_is_platform_admin`), not by
    widening the role here.
    """
    resolved = _resolve_active_tenant(user, tenant_service, active_tenant_slug)
    bind_tenant(resolved.key)
    membership = resolved.membership()
    active = membership if (membership and membership.is_active) else None
    return TenantContext(
        tenant_key=resolved.key,
        tenant_slug=resolved.slug,
        user_key=user.key or "",
        role=active.role if active else TenantRole.VIEWER,
        admin_scopes=active.admin_scopes if active else [],
    )


def get_is_platform_admin(
    user: User = Depends(get_current_user),
    tenant_service: TenantService = Depends(get_tenant_service),
) -> bool:
    """Whether the caller is a platform admin, as a resolvable dependency (SEC-002, #808).

    Dependency wrapper over :func:`is_platform_admin` so a global-catalogue
    mutation route can thread the boolean into :class:`SpeciesService`, which
    decides conditionally: only a platform admin may mutate a *global* seed row
    (``tenant_key == ""``). In light mode (REQ-027) the sole anonymous operator is
    treated as platform admin, so light-mode curation of the shared catalogue
    keeps working.

    An API key restricted to one tenant (#1817) is never a platform admin, even
    when its owner is: the platform role is a membership in the technical
    ``platform`` tenant, which is not the tenant the key was restricted to, and
    the admin surface it unlocks spans every tenant. Deciding it here also
    covers :func:`require_platform_admin`, which resolves through this function.
    """
    if _key_scope(user):
        return False
    return is_platform_admin(tenant_service, user.key or "")


#: F-3 back-compat alias. The write-stamping dependency the species create route
#: depends on (``Depends(get_creating_tenant_key)``) is the *same* "caller's
#: active tenant on a global route" resolver the F-5 read path uses. Keeping it as
#: an alias (identical function object) means a test overriding
#: ``get_creating_tenant_key`` still reaches the resolver, and read scope can
#: never diverge from write stamping. The name is retained because F-3 and its
#: tests reference it and it reads well at the create call site. Since #1091 the
#: alias therefore also carries the :data:`ACTIVE_TENANT_HEADER`: a create on a
#: global route is stamped with the tenant the caller is *acting in*, and a header
#: the caller may not use fails the create rather than stamping the personal one.
get_creating_tenant_key = get_active_tenant_key


def is_platform_admin(tenant_service: TenantService, user_key: str) -> bool:
    """True when ``user_key`` is a platform admin (a ``lead`` membership in ``platform``).

    Mirrors :func:`require_platform_admin` but returns a boolean instead of
    raising, so a tenant-scoped endpoint can *conditionally* unlock admin-only
    behaviour (e.g. the "show deselected images" curation view) without changing
    its access for normal members. In light mode (REQ-027) the sole anonymous
    system user is the operator and is treated as platform admin.

    The platform role is carried by the top domain role in the technical
    ``platform`` tenant (REQ-049 §2.5). That used to be ``admin``; migration
    ``v0032`` renamed every such membership to ``lead`` along with all the
    others, so this check moved with it rather than the platform tenant keeping
    a retired value of its own.
    """
    if settings.kamerplanter_mode == "light":
        return True
    membership = tenant_service.get_membership(user_key, "platform")
    return bool(membership and membership.is_active and membership.role == TenantRole.LEAD)


def refuse_in_light_mode() -> None:
    """Refuse a request that would set a credential or issue an access token in light mode (#1844).

    A light-mode installation (REQ-027) has one account — the seeded system user
    every request resolves to *without authentication* — and it has no password.
    A credential set on it, or an invitation token issued in its name, proves
    nothing about who asked for it: the caller was never authenticated. It is
    inert while the instance stays in light mode and becomes a working way in —
    a sign-in of the operator account, or a membership in its tenant — once the
    instance runs in ``full``, for whoever asked first. The same reasoning
    already refuses account and tenant erasure in light mode.

    Read at request time rather than wired into a service, so no construction
    site can forget the mode.
    """
    if settings.kamerplanter_mode == "light":
        raise ForbiddenError(
            "The account of a light-mode installation cannot be given sign-in credentials or invitations."
        )


def require_platform_admin(
    user: User = Depends(get_current_user),
    platform_admin: bool = Depends(get_is_platform_admin),
) -> User:
    """Require the user to be a platform admin (admin membership in platform tenant).

    In light mode (REQ-027) there is no platform tenant and only the single
    anonymous system user exists — that user is the sole operator and therefore
    treated as platform admin.

    Resolved **through** :func:`get_is_platform_admin` rather than by calling
    :func:`is_platform_admin` itself (#1501 review SCR-006). Both spellings give
    the same answer — the boolean one is a thin wrapper over the same function —
    but they are two different dependency objects, so a route carrying the gate
    *and* threading the flag into its service (which is every write #1501 gates)
    made FastAPI resolve two independent sub-graphs and hit the tenant store
    twice per request. Sharing the sub-dependency lets the per-request dependency
    cache answer the second one, and it also removes the possibility of the gate
    and the flag disagreeing — they are now literally the same value.
    """
    if not platform_admin:
        raise ForbiddenError("Platform admin role required.")
    return user


#: The domain-role ranking, shared by every rank gate.
#:
#: Module level rather than a local in each factory: two copies of an ordering are
#: two things that can drift, and the thing they would drift about is who may write.
#: An unknown role maps to 0 — the least privilege — so a role added to the enum and
#: forgotten here is refused rather than admitted.
_ROLE_ORDER: dict[TenantRole, int] = {
    TenantRole.VIEWER: 0,
    TenantRole.GROWER: 1,
    TenantRole.LEAD: 2,
}


def meets_tenant_role(role: TenantRole, min_role: TenantRole) -> bool:
    """Whether ``role`` ranks at or above ``min_role`` — the rank rule, as a function.

    Extracted so a route that has to *report* the rank decision (rather than
    enforce it) can read the same predicate the gate decides on. ``GET /ai/tips``
    tells its caller whether they may regenerate (#1461); a hand-written copy of
    "grower or lead" in the router or in the client would be a second ordering
    to drift, and what it would drift about is who may write.

    Fails closed on an unknown role for the same reason :data:`_ROLE_ORDER` maps
    it to 0.
    """
    return _ROLE_ORDER.get(role, 0) >= _ROLE_ORDER[min_role]


def require_tenant_role(min_role: TenantRole) -> Callable:
    """Dependency factory for axis 1: a minimum domain role (REQ-049 §2.3).

    This is the *domain* branch of the authorisation rule. Administrative
    actions — member management, integrations, sensor configuration — belong to
    axis 2 and use :func:`require_admin_scope` instead. The two branches are
    disjoint on purpose: an action reachable through both is exactly the
    conflation REQ-049 was written to end.

    Resolves through :func:`get_current_tenant`, so it only works where the tenant
    comes from a ``/t/{slug}/`` path segment. For a **global** route that resolves
    its tenant from the ``X-Active-Tenant`` header, use
    :func:`require_active_tenant_role` — same ranking, different resolver.
    """

    def _check(ctx: TenantContext = Depends(get_current_tenant)) -> TenantContext:
        if not meets_tenant_role(ctx.role, min_role):
            raise ForbiddenError(f"Requires at least {min_role.value} role.")
        return ctx

    return _check


def require_active_tenant_role(min_role: TenantRole) -> Callable:
    """The same rank gate, for a global route whose tenant comes from the header.

    ``/api/v1/plant-instances/{key}/phases/...`` and
    ``/api/v1/care-reminders/plants/{key}/...``
    carry no ``{slug}`` segment, so :func:`require_tenant_role` has no tenant to rank
    against — its :func:`get_current_tenant` binds on a path parameter that is not
    there. Those routers were therefore gated on :func:`require_owned_plant` alone,
    which closes the *ownership* axis and leaves *rank* open: any member of the owning
    tenant, **a viewer included**, could drive all seven write routes — among them a
    phase transition accepting ``force: bool`` (which bypasses the transition rules)
    and an irreversible ``DELETE`` on recorded history (#1422).

    Rooted in :func:`get_active_tenant_context`, which resolves the acting tenant
    through ``_resolve_active_tenant`` — the same function behind
    :func:`get_active_tenant_key`, and therefore behind ``require_owned_plant``. The
    two cannot disagree about *which* tenant is being ranked, which was the first
    thing #1422 asked for: a rank check reading one tenant while the ownership check
    reads another would be worse than no rank check, because it would look right.

    Fails closed the same way its root does: a caller with no resolvable active
    membership arrives as :attr:`TenantRole.VIEWER` and is refused for anything above
    it.
    """

    def _check(ctx: TenantContext = Depends(get_active_tenant_context)) -> TenantContext:
        if not meets_tenant_role(ctx.role, min_role):
            raise ForbiddenError(f"Requires at least {min_role.value} role.")
        return ctx

    return _check


def require_permission(resource: ResourceType | str, action: Action) -> Callable:
    """Dependency factory: gate a tenant-scoped write on the caller's domain role.

    This is the REQ-024 §1a.6 / REQ-049 §2.3 permission gate finally wired onto
    the routers. It composes on top of :func:`get_current_tenant`, which has
    already established that the caller *is* an active member of the path tenant
    (a non-member is refused there with 403 before this dependency runs), and
    resolved their domain role into :class:`TenantContext`. The gate therefore
    never does its own database lookup — it decides purely on ``ctx.role`` — and
    it fails closed: a role that maps to no rule is refused.

    The authority is the pure :class:`MembershipEngine` predicate matching the
    action, so the router surface and the engine can never drift on the
    grower/lead delete boundary:

    * ``CREATE`` / ``UPDATE`` → :meth:`MembershipEngine.can_edit_resource`
      (lead or grower may write).
    * ``DELETE`` → :meth:`MembershipEngine.can_delete_resource`
      (lead only — the irreversibility boundary of REQ-049 §2.3).
    * ``READ`` → :meth:`MembershipEngine.can_view_resource` (every member),
      so reads stay open; a GET only needs this gate when a specific read is
      privileged.

    ``resource`` does not change the decision today — the engine's predicates are
    role-driven, not yet per-resource-type — but it is required and recorded so
    that the call sites document *what* they guard and a future per-resource
    matrix can tighten individual entries without touching every router. It is
    the axis-1 (domain) counterpart to :func:`require_tenant_role`; use
    :func:`require_admin_scope` for the disjoint axis-2 administrative actions
    (member management, integrations), which must not be gated here.

    Refusal is a 403 ``FORBIDDEN`` (via :class:`ForbiddenError`), never a 404:
    the caller is a legitimate member of this tenant, merely under-privileged, so
    the honest signal is "forbidden". A 404 is reserved for a *foreign* tenant's
    resources (ownership hiding) and would be the wrong signal here.
    """

    def _check(ctx: TenantContext = Depends(get_current_tenant)) -> TenantContext:
        if not role_permits(ctx.role, action):
            raise ForbiddenError(f"Your role '{ctx.role.value}' may not '{action.value}' a {resource} in this tenant.")
        return ctx

    return _check


def role_permits(role: TenantRole, action: Action) -> bool:
    """The one decision behind every tenant-scoped CRUD gate (MT-045.6, #2144).

    :func:`require_permission` and the attachment guard
    (``app.api.v1.attachments.permissions``) both decide here, on the pure
    :class:`MembershipEngine` predicates — ``CREATE``/``UPDATE`` →
    ``can_edit_resource``, ``DELETE`` → ``can_delete_resource`` (lead only),
    ``READ`` → ``can_view_resource``. Any other verb (``INVITE`` belongs on axis
    2) fails closed.
    """
    if action in (Action.CREATE, Action.UPDATE):
        return MembershipEngine.can_edit_resource(role)
    if action == Action.DELETE:
        return MembershipEngine.can_delete_resource(role)
    if action == Action.READ:
        return MembershipEngine.can_view_resource(role)
    return False


def require_admin_scope(scope: AdminScope) -> Callable:
    """Dependency factory for axis 2: an administrative scope (REQ-049 §2.4).

    Independent of the domain rank — a viewer holding ``MANAGEMENT`` passes, a
    lead without it does not. That independence is the point: authority over
    people and access to technology come apart in practice, and merging them
    would force every club to open its member list to whoever maintains the
    sensors.
    """

    def _check(ctx: TenantContext = Depends(get_current_tenant)) -> TenantContext:
        if scope not in ctx.admin_scopes:
            raise ForbiddenError(f"Requires the {scope.value} administrative scope.")
        return ctx

    return _check
