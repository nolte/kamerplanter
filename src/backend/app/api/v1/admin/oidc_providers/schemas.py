from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.v1.auth.schemas import CredentialStepUp
from app.common.enums import OidcProviderType
from app.common.url_safety import https_endpoint_problem
from app.domain.models.oidc_config import (
    ProviderIssuerCheck,
    ProviderJwksCheck,
    ProviderScopeCheck,
    ProviderTypeCheck,
)

#: The request fields that are URLs the server dials during a sign-in (#1987).
OIDC_URL_FIELDS = ("issuer_url", "authorization_url", "token_url", "userinfo_url", "jwks_url")


def _require_https(value: str | None) -> str | None:
    """The one rule for every endpoint of a configuration: ``https``.

    Loopback ``http`` only under the dev-only ``ALLOW_INSECURE_DEFAULTS`` (#3246).
    """
    if value is None:
        return None
    problem = https_endpoint_problem(value)
    if problem is not None:
        raise ValueError(f"the URL {problem}")
    return value


def _blank_is_none(value: str | None) -> str | None:
    """``default_tenant_key``: surrounding blanks dropped, an empty value means "no default tenant" (#2182)."""
    if value is None:
        return None
    return value.strip() or None


#: The field a PUT may set to ``null`` (or ``""``) to clear it (#2182 SEC-002). ``exclude_none``
#: keeps every other update partial, so this one is carried by ``model_fields_set`` instead.
CLEARABLE_FIELDS = ("default_tenant_key",)


class OidcProviderCreateRequest(CredentialStepUp):
    """Body of ``POST /admin/oidc-providers``.

    Carries the requesting admin's own step-up (#1883) — ``current_password``, or
    ``step_up_token`` / ``step_up_code`` obtained for the act ``oidc_provider_change``
    with the target ``new:<slug>``. Never written to the configuration.

    ``provider_type`` is a closed vocabulary here, not on the domain model
    (#1497): the engine dispatches on the exact spelling, so ``GitHub`` used to be
    stored happily and then served by the generic OIDC branch — no well-known
    endpoints, no GitHub address-list request, no complaint. The boundary is the
    place to refuse it, because the domain model is also what the repository
    constructs when READING, and an enum there would make a record stored before
    this gate unreadable rather than repairable.
    """

    slug: str = Field(min_length=1, max_length=50, pattern=r"^[a-z0-9-]+$")
    display_name: str = Field(min_length=1, max_length=200)
    provider_type: OidcProviderType = OidcProviderType.OIDC
    issuer_url: str
    client_id: str
    client_secret: str
    scopes: list[str] = Field(default_factory=lambda: ["openid", "email", "profile"])
    authorization_url: str | None = None
    token_url: str | None = None
    userinfo_url: str | None = None
    jwks_url: str | None = None
    auto_discover: bool = True
    enabled: bool = False
    icon_url: str | None = None
    #: REQ-024 AK-09 (#2182): the tenant new accounts of this provider join as ``viewer``. Generic
    #: ``oidc`` providers only, and an existing organisation (never personal, never ``platform``) - 422
    #: otherwise, before the step-up.
    default_tenant_key: str | None = Field(default=None, max_length=200)

    #: https only (#1987) — a plain-http issuer or endpoint makes the discovery document,
    #: the code exchange and the key set answerable by whoever is on the path.
    _urls_are_https = field_validator(*OIDC_URL_FIELDS)(_require_https)
    _default_tenant_blank_is_none = field_validator("default_tenant_key")(_blank_is_none)


class OidcProviderUpdateRequest(CredentialStepUp):
    """Body of ``PUT /admin/oidc-providers/{key}``.

    The step-up fields (#1883, target: the configuration's key) are needed unless the
    update changes only ``display_name`` or ``icon_url`` — switching the provider on or
    off needs it too (security review SEC-001).

    The vocabulary matters more here than on create: the router writes the body
    fields onto the loaded model with ``setattr``, and pydantic does not validate
    on assignment, so an unknown value would be persisted first and only then take
    effect — invisibly, on every later sign-in.
    """

    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    provider_type: OidcProviderType | None = None
    issuer_url: str | None = None
    client_id: str | None = None
    client_secret: str | None = None
    scopes: list[str] | None = None
    authorization_url: str | None = None
    token_url: str | None = None
    userinfo_url: str | None = None
    jwks_url: str | None = None
    auto_discover: bool | None = None
    enabled: bool | None = None
    icon_url: str | None = None
    #: Same rules as on create (#2182). Sent as ``null`` or ``""`` it is **cleared** (SEC-002) - the
    #: one field of this body where ``null`` means "remove" rather than "leave as it is".
    default_tenant_key: str | None = Field(default=None, max_length=200)

    #: Same rule as on create (#1987). Sending ``issuer_url`` also clears the explicit
    #: ``authorization_url`` / ``token_url`` / ``userinfo_url`` / ``jwks_url`` of the
    #: stored configuration that this body does not repeat (see the service).
    _urls_are_https = field_validator(*OIDC_URL_FIELDS)(_require_https)
    _default_tenant_blank_is_none = field_validator("default_tenant_key")(_blank_is_none)


class OidcProviderDeleteRequest(CredentialStepUp):
    """Body of ``DELETE /admin/oidc-providers/{key}``: the admin's step-up (#1883, target: the key)."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"current_password": "<your current password>"}, {"step_up_code": "04829175"}]}
    )


class OidcProviderResponse(BaseModel):
    """A configuration as it is stored.

    ``provider_type`` stays ``str`` on the way OUT (#1497): a record written
    before the write gate may carry any spelling, and it has to remain visible to
    be repairable. ``POST /{key}/test`` says whether it is one the sign-in flow
    dispatches on.
    """

    key: str
    slug: str
    display_name: str
    provider_type: str = OidcProviderType.OIDC.value
    issuer_url: str
    client_id: str
    scopes: list[str]
    enabled: bool
    icon_url: str | None
    auto_discover: bool = True
    #: The tenant new accounts of this provider join (REQ-024 AK-09, #2182 SEC-002); ``null`` when none.
    default_tenant_key: str | None = None
    discovery_refreshed_at: datetime | None
    created_at: datetime | None
    updated_at: datetime | None


class OidcProviderTestResponse(BaseModel):
    """Result of ``POST /admin/oidc-providers/{key}/test``.

    ``provider_type_check`` (#1497) is the sibling verdict: since #1497 the write
    routes refuse a provider type outside the vocabulary, so a record carrying one
    predates the gate and this endpoint is the only place it reports itself. There
    is no migration — the read-only measurement that would justify rewriting
    operator data found no stored provider at all.

    ``scope_check`` is a field of its own rather than a sentence inside
    ``message`` (#1477): the scope verdict is the part a client has to act on,
    and it is reported on every path — a GitHub provider publishes no OIDC
    discovery document at all, so the discovery step always fails for exactly
    the provider type the check is about.

    ``jwks_check`` and ``issuer_check`` (#1987) judge what the sign-in itself needs: that the
    signing keys can be fetched and used, and that the issuer the provider announces is the one
    an ID token's ``iss`` is checked against. They are reported on every path as well — before
    them an operator learnt of a failing check only from ``oauth_login_refused`` in the log.
    """

    message: str
    scope_check: ProviderScopeCheck
    provider_type_check: ProviderTypeCheck
    jwks_check: ProviderJwksCheck
    issuer_check: ProviderIssuerCheck
