import os
import re
from collections.abc import Mapping
from typing import Annotated, Literal
from urllib.parse import urlsplit

from limits import parse_many
from pydantic import AliasChoices, BaseModel, Field, SecretStr, ValidationError, ValidationInfo, field_validator
from pydantic_settings import BaseSettings

# What ``/api/health`` reports when no build stamped a revision into the image
# (#1210). A fixed literal, not a formatted fallback: a consumer compares against
# it to decide "this instance cannot identify itself", which a value that varied
# with the environment would make impossible.
#
# It says "willing to disclose, but nothing was baked in". It does NOT say
# "configured not to disclose" — that state is the **absence** of the
# ``build_revision`` key from the payload (see ``health_expose_build_revision``).
# Collapsing the two would make the drift-detection job unable to tell a
# deliberately silent instance from a broken build.
UNKNOWN_BUILD_REVISION = "unknown"

# The only shape ``/api/health`` will report as a build identity (#1210, SEC-002).
# Lower-case hex, 7 (git's shortest unambiguous abbreviation) to 40 characters.
#
# **Not an injection defence** — there is no injection path: the value reaches the
# client through ``JSONResponse`` with no string interpolation anywhere, and its
# only supplier is ``github.sha``. The reason is downstream integrity: the payload
# is read by operator tooling and by a CI drift job, and a misconfigured
# arbitrary-length or markup-bearing value would propagate uncontrolled into
# dashboards and scripts. The check restores what the field claims to be — a SHA,
# or an honest admission of not knowing, and nothing in between.
_BUILD_REVISION_SHAPE = re.compile(r"^[0-9a-f]{7,40}$")

#: The ``limits`` storage schemes the IP rate limiter can count in (#2045),
#: measured against the installed ``limits`` 5.8 rather than its registry:
#: ``valkey://``, ``valkeys://`` and ``valkey+unix://`` are registered there but
#: need the ``valkey`` client package, which the backend does not ship, and fail
#: at import; ``async+…`` storages would hand the synchronous slowapi limiter
#: coroutines instead of counts; sentinel and cluster storages take options the
#: limiter's bounded-timeout configuration does not cover (cluster also connects
#: while it is built).
RATE_LIMIT_STORAGE_SCHEMES: tuple[str, ...] = ("redis", "rediss", "redis+unix", "memory")


def rate_limit_storage_scheme_is_usable(uri: str) -> bool:
    """Return whether ``uri`` names one of :data:`RATE_LIMIT_STORAGE_SCHEMES` as ``<scheme>://``."""
    scheme, separator, _ = uri.partition("://")
    return bool(separator) and scheme in RATE_LIMIT_STORAGE_SCHEMES


def storage_url_authority_is_well_formed(uri: str) -> bool:
    """Return whether ``uri``'s authority parses as ``[user[:password]@]host[:port]`` (#2045, R2-01).

    An unencoded ``/``, ``#`` or ``?`` in a password ends the authority early:
    ``redis://:pw/x@host:6379`` parses as host ``''`` and port ``'pw'``, and
    redis-py's ``ValueError`` then quotes that "port" — the password — at
    import, before any log redaction runs. Such a value is refused when the
    settings load instead. An ``@`` left in path, query or fragment is the same
    early end with a numeric "port".
    """
    try:
        parts = urlsplit(uri)
        _ = parts.port
        _ = parts.hostname
    except ValueError:
        return False
    return "@" not in parts.path + parts.query + parts.fragment


def _malformed_url_message(variable: str) -> str:
    return (
        f"{variable} does not parse as scheme://[user[:password]@]host[:port][/db] (value withheld); "
        "percent-encode '/', '#', '?' and '@' inside the password"
    )


class GBIFSettings(BaseModel):
    base_url: str = "https://api.gbif.org/v1"
    rate_limit_per_minute: int = 60
    http_timeout: int = 30
    incremental_exact_threshold: int = 97
    incremental_fuzzy_threshold: int = 95
    full_exact_threshold: int = 80
    full_fuzzy_threshold: int = 90
    vernacular_languages: list[str] = ["deu", "eng"]
    backbone_dataset_key: str = "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"
    plantae_taxon_key: int = 6
    max_description_length: int = 2000
    max_habitat_length: int = 500


#: NFR-011 §4 / AK-14 (#1806 GDPR-004, #1946) — the ceiling of every configurable
#: retention period (the seven of Q-R9 plus R-04, R-04a and R-12), equal to the
#: NFR's own default for it. An operator may shorten a period (more data
#: minimisation, Art. 5(1)(c)) but never lengthen it past the
#: value the NFR fixes; a larger value stops ``Settings`` from loading, so API and
#: worker (both import it) refuse to start. ``RetentionService`` re-checks the same
#: table for a caller that builds it with explicit values.
#: NFR-011 §4 (SR-005, operator decision): the floor of ``RETENTION_CARE_EVENT_RETENTION_YEARS`` — not a statutory
#: period but the crop-rotation look-back of REQ-053 GP-FR-103 (Art. 17 para. 3); floor and ceiling are both five.
CARE_EVENT_MIN_RETENTION_YEARS = 5

#: NFR-011 R-48 (#3426) — the floor of both notification periods. A notification is also what keeps a warning from
#: going out twice (the frost early-warning asks who has a row for the night), so a period must outlast every
#: forecast horizon; 30 days does, with a margin over the 16 days a weather provider forecasts at most.
NOTIFICATION_MIN_RETENTION_DAYS = 30

RETENTION_CEILINGS: dict[str, int] = {
    "retention_soft_delete_retention_days": 90,  # R-01
    "retention_unverified_account_days": 7,  # R-02
    "retention_ip_anonymization_days": 7,  # R-03
    "retention_export_file_retention_hours": 72,  # R-05
    "retention_erasure_audit_retention_years": 3,  # R-06 (Q-R12)
    "retention_email_change_retention_hours": 24,  # R-07
    "retention_email_change_revert_days": 7,  # R-07a
    # #1946 — operator decision (default taken by the orchestrating session): the three periods
    # that were enforced from #1912 on without a bound get the NFR's own period as their ceiling.
    "retention_consent_retention_years": 3,  # R-04
    "retention_consent_ip_anonymization_days": 7,  # R-04a
    "retention_invitation_retention_days": 30,  # R-12
    # #1960 — the wait between telling the other members of a personal tenant and erasing it, for a
    # request that was not told at request time. It lengthens how long personal data of an erasure
    # request stays, so it has a ceiling like the periods above: a week, the NFR's own default.
    "retention_erasure_member_notice_days": 7,  # R-01a
    # #2123 (MT-027) — the cancellable grace between a tenant deletion being accepted and the
    # erasure running. Operator decision 2026-10-04: as long as an account's (R-01), never longer.
    "retention_tenant_erasure_grace_days": 90,  # R-01b
    # REQ-053 GP-NFR-055 — the care log is kept for the crop-rotation look-back (5 years from
    # ``performed_at``) and the plan change log for one year; the NFR's own periods are the ceilings.
    "retention_care_event_retention_years": 5,  # R-25
    "retention_garden_plan_audit_retention_days": 365,  # R-26
    # #3426 — operator decision 2026-12-30: read notifications 90 days, unread ones 180 days.
    "retention_notification_read_days": 90,  # R-48
    "retention_notification_unread_days": 180,  # R-48
    # REQ-055 PS-UX-016 (F-45) — the number of looks at a plant profile on each single day.
    "retention_profile_view_days": 30,  # R-66
}


class Settings(BaseSettings):
    app_name: str = "Kamerplanter API"
    app_version: str = "1.0.0"

    # Build identity of the running image (#1210) — deliberately a SECOND field,
    # never a repurposing of ``app_version``. ``app_version`` is the API contract
    # version: it feeds OpenAPI ``info.version`` (and with it the published
    # openapi.json release asset and the API docs), the mDNS advertisement and the
    # Sentry release. Overloading it with a build identifier would silently
    # rewrite all four.
    #
    # Carries the full 40-character git SHA the image was built from, baked in by
    # ``src/backend/Dockerfile`` (``ARG``/``ENV BUILD_REVISION``) from
    # ``.github/workflows/docker-publish.yml``
    # (``build-args: BUILD_REVISION=${{ github.sha }}``) — the same value
    # docker/metadata-action writes to the image's
    # ``org.opencontainers.image.revision`` annotation, so the two compare without
    # truncation. Full, not short, for exactly that reason.
    #
    # Empty on a local checkout, on the ``dev`` image target and on any image
    # built without the build-arg; :meth:`resolve_build_revision` turns that into
    # the honest ``"unknown"`` rather than a guess.
    build_revision: str = ""

    #: Whether ``GET /api/health`` discloses ``build_revision`` at all (#1210).
    #:
    #: **Off by default, and the default is the security decision.** The SHA
    #: itself is public — the repository is. What is not public is the mapping
    #: *this host → that commit*, and that mapping is the entire attacker-relevant
    #: content of the field on an unauthenticated endpoint. From an exact commit
    #: follows the exact hash-pinned dependency set (``requirements.txt`` is in the
    #: public tree) and the exact patch distance: ``git log <revision>..develop``
    #: enumerates the security fixes this instance has **not** received. This
    #: repository also publishes its own open findings
    #: (``spec/analysis/code-security-review.md``, the advisory scan lanes in
    #: ``CLAUDE.md``), so the reader does not even have to guess which of them
    #: still apply here. An operator who wants the diagnostic turns it on for their
    #: own instance and accepts that trade knowingly; nobody inherits it silently.
    #:
    #: **Off means the key is absent, not ``"unknown"``.** Three states must stay
    #: distinguishable for the drift-detection consumer: key absent = configured
    #: not to disclose (nothing is wrong); ``"unknown"`` = willing, but no build
    #: stamped a revision in; a SHA = the real answer. Reporting "unknown" for a
    #: deliberately silent instance would make a healthy deployment indistinguishable
    #: from a broken build pipeline.
    health_expose_build_revision: bool = False

    #: Verbose logging, nothing else (#3246): it relaxes no security property. It
    #: also silences the start-up warning about a per-process rate-limit storage.
    #: The default-secret start gates (#3239), the console mail adapter's links and
    #: codes in the log and ``http`` to a loopback OIDC endpoint (#3246) all hang
    #: on :attr:`allow_insecure_defaults` alone;
    #: ``tests/unit/guards/test_debug_changes_logging_only.py`` pins every read.
    debug: bool = False

    #: **Dev and CI only** (#3239). Lets the API and the Celery worker start on
    #: default or missing secrets — the placeholder ``JWT_SECRET_KEY``, the default
    #: database passwords, a missing ``FERNET_KEY`` or salt — which otherwise stop
    #: the start with ``SystemExit`` (``app.main.enforce_default_secret_gate``,
    #: the ``celeryd_init`` receivers in ``app.tasks``). Each start that uses it
    #: logs ``insecure_defaults_allowed`` naming the defaulted secrets, never a
    #: value. Separate from ``debug`` on purpose: a production instance switched to
    #: ``DEBUG=true`` for diagnosis must not start on the publicly known JWT secret,
    #: with which anyone can forge a token for any account. Never set it in
    #: production; the production Helm values do not.
    #:
    #: Since #3246 it is also the only switch for two local-development
    #: conveniences that ``debug`` used to give: the console mail adapter writes
    #: verification / reset / e-mail-change / invitation links and step-up codes
    #: to the log (whoever reads the log takes over the account), and an OIDC
    #: endpoint may be ``http`` to ``localhost`` / ``127.0.0.1`` / ``::1``. It
    #: opens no private address to a provider-named endpoint.
    allow_insecure_defaults: bool = False

    arangodb_host: str = "localhost"
    arangodb_port: int = 8529
    arangodb_database: str = "kamerplanter"
    arangodb_username: str = "root"
    arangodb_password: str = "rootpassword"
    #: #2127 (MT-031) — how the backend speaks to ArangoDB. ``http`` is what every
    #: client hard-coded until #2127 and stays the default, so a deployment that
    #: sets nothing connects exactly as before. ``https`` is for a database that
    #: terminates TLS itself — an external or managed instance; the Helm chart sets
    #: it from ``database.arangodb.external.scheme``. The certificate is verified
    #: against the system trust store (``REQUESTS_CA_BUNDLE`` names a private CA).
    #: Anything else refuses to load: a typo must not fall back to plain text.
    arangodb_scheme: Literal["http", "https"] = "http"

    @field_validator("arangodb_host")
    @classmethod
    def _arangodb_host_is_a_bare_host(cls, value: str) -> str:
        """Refuse a URL in ``ARANGODB_HOST`` (#2127).

        The connection URL is ``{ARANGODB_SCHEME}://{ARANGODB_HOST}:{ARANGODB_PORT}``.
        A host written as ``https://db.example`` would yield
        ``http://https://db.example:8529`` — a connection that fails far from its
        cause, and with ``http`` the TLS the operator asked for silently gone.
        """
        if "/" in value or "@" in value:
            msg = "ARANGODB_HOST must be a bare host name or address; set the scheme in ARANGODB_SCHEME"
            raise ValueError(msg)
        return value

    @property
    def arangodb_url(self) -> str:
        """The ArangoDB endpoint every client connects to (#2127)."""
        return f"{self.arangodb_scheme}://{self.arangodb_host}:{self.arangodb_port}"

    redis_url: str = "redis://localhost:6379/0"

    @field_validator("redis_url")
    @classmethod
    def _redis_url_is_well_formed(cls, value: str) -> str:
        """Refuse a ``REDIS_URL`` whose authority does not parse, without echoing it (#2045, R2-01).

        An empty ``RATE_LIMIT_STORAGE_URL`` hands this value to the IP rate
        limiter, which is built while the auth router is imported.
        """
        if not storage_url_authority_is_well_formed(value):
            raise ValueError(_malformed_url_message("REDIS_URL"))
        return value

    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]

    @field_validator("cors_origins")
    @classmethod
    def _cors_origins_forbid_wildcard(cls, value: list[str]) -> list[str]:
        """Refuse ``"*"`` in ``CORS_ORIGINS``: this API always answers with credentials (SEC-002).

        ``main.py`` registers ``CORSMiddleware`` with ``allow_credentials=True``. When the
        origin list contains ``"*"``, Starlette stops sending a literal ``*`` and instead
        reflects the request's own ``Origin`` back while still setting
        ``Access-Control-Allow-Credentials: true`` — so any website could read a signed-in
        user's cross-origin responses, carried by the HttpOnly refresh cookie. ``"*"`` is
        never compatible with credentials, so it is refused at load: the operator must list
        explicit origins (per-subdomain matching belongs in an ``allow_origin_regex``, not here).
        """
        if "*" in value:
            msg = "CORS_ORIGINS must list explicit origins; '*' is refused because the API sends credentials"
            raise ValueError(msg)
        return value

    # REQ-027 Light-Modus
    kamerplanter_mode: Literal["light", "full"] = "full"

    # REQ-032 Print: base URL for QR codes on plant labels
    app_base_url: str = "http://localhost:5173"

    perenual_api_key: str = ""
    trefle_api_key: str = ""
    enrichment_http_timeout: int = 30
    #: Kill-switch for the scheduled enrichment sync (REQ-011 §1.3, #3472): off means no
    #: scheduled run contacts GBIF, Perenual or any other enrichment source. A sync a
    #: platform admin starts by hand still runs.
    enrichment_scheduled_sync_enabled: bool = True

    gbif: GBIFSettings = GBIFSettings()

    # REQ-029 / REQ-029-A Phase 1 — Plant identification (all optional).
    #
    # SEC-001: every identification setting below is defined EXACTLY ONCE here.
    # Python keeps the *last* class-body assignment for a duplicated field, so a
    # second definition would silently shadow these documented defaults and make
    # the effective config non-auditable. ``test_settings_identification_defaults``
    # pins the documented effective values so a re-introduced duplicate fails CI.
    #
    # Pl@ntNet is the Phase-1 primary adapter (free tier, <=500/day).
    plantnet_api_key: str = ""  # Pl@ntNet free API key; empty = adapter disabled
    plantnet_enabled: bool = True  # disable the Pl@ntNet adapter entirely
    plantnet_base_url: str = "https://my-api.plantnet.org/v2"
    # Plant.id remains an operator opt-in (no default, never auto-primary).
    plant_id_api_key: str = ""  # Plant.id (Kindwise) — opt-in only
    plant_id_base_url: str = "https://plant.id/api/v3"
    # Self-hosted DINOv2 inference-service (REQ-029-A Phase 2 priority-1 adapter).
    # Disabled by default until the service is deployed (WS-6); while disabled the
    # local adapter is unavailable and the registry falls back to Pl@ntNet.
    inference_service_enabled: bool = False
    inference_service_url: str = "http://kamerplanter-recognition:8000"
    # Config-driven adapter priority (REQ-029-A §0.1.1 point 1) — never hard-coded.
    # Phase-1 primary adapter is Pl@ntNet (REQ-029-A §0.1.1: DINOv2/local_embedding
    # is Phase 2). Phase 2 switches this to "local_embedding" without touching
    # engine/service/API.
    #: A ``Literal`` since #1887: an unknown key (a typo) is refused when the
    #: settings load instead of silently resolving another provider — possibly one
    #: that sends images to a third party the operator did not choose. A guard test
    #: pins the values to the keys ``IdentificationAdapterRegistry`` holds.
    identification_primary_adapter: Literal["plantnet", "local_embedding"] = "plantnet"
    # HTTP timeout (seconds) for the external identification call, env-configurable
    # via ``IDENTIFICATION_HTTP_TIMEOUT``. The Pl@ntNet ``/identify`` request
    # (multipart image upload + server-side ML inference) regularly exceeds the
    # previous 30s default under load, surfacing as a ReadTimeout in the UI.
    identification_http_timeout: int = 60
    identification_confidence_auto_accept: float = 0.85
    identification_confidence_min_show: float = 0.10
    identification_max_image_size_mb: int = 5
    # Longest edge (px) the user image is downscaled to before it is uploaded to
    # the identification adapter, env-configurable via
    # ``IDENTIFICATION_MAX_IMAGE_DIMENSION``. Smaller = faster upload and less
    # third-party bandwidth; Pl@ntNet works well from ~1024px. See
    # ``image_preprocessor.strip_exif_and_normalize``.
    identification_max_image_dimension: int = 1024
    # Per-user daily rate limit (REQ-029 §7). SEC-003: a sensible per-user floor so
    # a single account cannot consume the whole shared adapter free-tier quota.
    # ``0`` falls back to the adapter's own free-tier default.
    identification_rate_limit_per_user_day: int = 50
    # REQ-034 §4a.3 — operator opt-in for the *external* recognition path
    # (Pl@ntNet) in Light mode. In Light mode (REQ-027) there is no consent
    # subsystem, so sending a gallery photo to a third party requires a deliberate
    # operator decision. Off by default → in Light mode only the self-hosted
    # ``local_embedding`` path is usable (and only once Phase 2 is enabled).
    identification_external_in_light_mode: bool = False
    # REQ-029-A §4 reference-image acquisition (DINOv2 index population).
    reference_image_max_candidates: int = 40  # n_max queried per species
    reference_image_min_usable: int = 5  # below this a species is "not recognizable"
    reference_image_min_dimension: int = 224  # px on the shorter edge (model input)
    reference_image_max_aspect_ratio: float = 3.0  # reject extreme crops/banners
    reference_image_use_wikimedia: bool = True  # query Wikimedia Commons as a 2nd source
    wikimedia_commons_api_url: str = "https://commons.wikimedia.org/w/api.php"

    # REQ-044 Bildbasierte Schädlingserkennung (alle optional, Default-Privacy §8).
    # Das Feature ist standardmäßig AUS; der Self-Hosted-Symptom-Adapter ist der
    # Default-Adapter, der Cloud-Adapter ist opt-in und einwilligungspflichtig.
    pest_detection_enabled: bool = False  # master switch (Default-Privacy)
    # Self-hosted symptom adapter (Modus 2, Phase-1-Default). Nutzt den
    # REQ-029-A-Inferenz-Service; die trainierten Few-Shot-Prototypen sind extern
    # blockiert (WP-3) → bis dahin nur aktiv, wenn der Service erreichbar ist.
    pest_detection_symptom_enabled: bool = True
    # Self-hosted detector (Modus 1, Phase 2 — D-FINE/RF-DETR ONNX, WP-1/2/3).
    pest_detection_detector_enabled: bool = False
    # Demo adapter (no external service, no real model). Lets operators preview
    # the full pest-detection UI flow while the trained backend is externally
    # blocked (WP-1/2/3). Returns clearly-labelled placeholder findings. Off by
    # default; never use in production for real decisions.
    pest_detection_demo_enabled: bool = False
    # Cloud adapter (Kindwise plant.health, opt-in, WP-7). Default aus, bis die
    # Vertrags-/DSGVO-Fragen (WP-7 Show-Stopper) geklärt sind.
    pest_detection_cloud_enabled: bool = False
    pest_detection_cloud_api_key: str = ""
    pest_detection_cloud_base_url: str = "https://plant.id/api/v3"
    # Config-driven primary adapter (analog identification) — nie hart kodiert.
    #: A ``Literal`` since #1887 (see ``identification_primary_adapter``); a guard
    #: test pins the values to the keys ``PestDetectionAdapterRegistry`` holds.
    pest_detection_primary_adapter: Literal[
        "local_pest_symptom", "local_pest_detector", "kindwise_pest", "demo_pest"
    ] = "local_pest_symptom"
    pest_detection_max_image_size_mb: int = 8  # §6 multipart upload limit
    # EXIF-Strip behält für das Tiling mehr Auflösung als der ID-Pfad (1024).
    pest_detection_max_image_dimension: int = 2048
    pest_detection_tile_size: int = 512  # §4.3 / WP-3.3 SAHI slice
    pest_detection_tile_overlap: float = 0.2  # §4.3 / WP-3.3 SAHI overlap
    # WP-3 cold-start dataset acquisition (frozen-DINOv2 few-shot prototypes).
    # Pull CC0/CC-BY images per class from GBIF (public occurrence search, no
    # credentials) and index ~30/class. Insects are tighter-cropped than plants.
    pest_reference_max_candidates: int = 150  # candidates queried per class (NC-heavy classes need headroom)
    pest_reference_min_usable: int = 30  # target accepted prototypes per class
    pest_reference_min_dimension: int = 256  # px on the shorter edge
    pest_reference_max_aspect_ratio: float = 2.5
    # Accept CC-BY-NC images in addition to CC0/CC-BY. Reversible by design.
    #
    # ONLY permissible while the application is operated NON-COMMERCIALLY: CC-BY-NC
    # is redistributable-with-attribution for non-commercial use, which is the
    # current operating assumption. Upon any COMMERCIALISATION this MUST be set to
    # False — CC-BY-NC is then no longer redistributable and would taint the
    # embedding index. Copyleft (-SA) / no-derivatives (-ND) variants stay
    # rejected regardless of this flag. See
    # spec/analysis/pest-image-sources-analysis.md §4.3.
    pest_reference_allow_noncommercial: bool = True
    # Active acquisition sources and their priority order (first = highest).
    # Configurable so a single source can be enabled/disabled or reordered
    # without code changes; the orchestrator iterates them in this order.
    pest_reference_sources: list[str] = ["gbif", "inaturalist", "idigbio"]
    # iNaturalist direct API (per-photo license + lifeStage annotation filter).
    inaturalist_base_url: str = "https://api.inaturalist.org/v1"
    inaturalist_http_timeout: int = 30
    inaturalist_per_page: int = 100  # iNat hard cap is 200; stay polite
    # iDigBio media search (specimen-biased; live-pest yield is thin, §4.1).
    idigbio_base_url: str = "https://search.idigbio.org/v2"
    idigbio_http_timeout: int = 30

    # REQ-038 CV disease diagnosis (ONNX PlantDoc classifier + PlantCV phenotype).
    # Opt-in (default-privacy): while disabled the self-hosted adapter reports
    # itself unconfigured and the diagnosis flow degrades gracefully. Reuses the
    # shared ``inference_service_url`` + ``internal_service_token``.
    cv_diagnosis_enabled: bool = False
    # Softmax-probability gates (REQ-038 §4). ``show`` is the drop floor; classes
    # at/above ``highlight`` are emphasised. Neither implies auto-accept — a CV
    # diagnosis is always a hypothesis. Backend-side enforcement complements the
    # inference-service floor so the operator can tighten it without a redeploy.
    cv_classifier_confidence_show: float = 0.10
    cv_classifier_confidence_highlight: float = 0.75
    # PlantCV phenotype panel (measurement only). Requested per call; effective
    # only when the inference-service has PlantCV installed.
    cv_phenotype_enabled: bool = True
    cv_diagnosis_max_image_size_mb: int = 5  # §4.4 multipart upload limit

    # REQ-023 Auth
    jwt_secret_key: str = "change-me-in-production-use-openssl-rand-hex-32"

    @field_validator("jwt_secret_key")
    @classmethod
    def _blank_jwt_secret_is_the_placeholder(cls, value: str) -> str:
        """Load a blank ``JWT_SECRET_KEY`` as the placeholder the start gates refuse (#3239).

        A compose file passes ``${JWT_SECRET_KEY:-}``; with nothing in ``.env`` that
        is an empty string, which no gate compared against — the API would have
        signed tokens with an empty HMAC key. Unset and blank now mean the same.
        """
        return value if value.strip() else "change-me-in-production-use-openssl-rand-hex-32"

    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30
    session_token_expire_hours: int = 24
    fernet_key: str = ""  # For encrypting OIDC provider secrets
    frontend_url: str = "http://localhost:5173"
    hibp_enabled: bool = False
    #: Default ``True`` since the operator decision #1948 (REQ-023 v1.28): with it
    #: off, registration stamps ``email_verified`` without a confirmation, and every
    #: gate trusting that flag (REQ-030 §3.4 mail recipient, OAuth auto-link)
    #: admits an address the registrant need not own. An installation without
    #: outbound mail sets ``REQUIRE_EMAIL_VERIFICATION=false`` explicitly.
    require_email_verification: bool = True
    cookie_secure: bool = True  # Set False for HTTP-only E2E environments

    #: REQ-023 §3.2d (#2132) — who may create an account (``POST /auth/register`` and the first OIDC
    #: sign-in). ``open`` (default, unchanged behaviour), ``invite_only`` (a pending e-mail invitation
    #: for the address is required), ``closed`` (nobody, not even with an invitation). Existing
    #: accounts sign in in every mode. A ``Literal``: a typo refuses startup instead of opening up.
    registration_mode: Literal["open", "invite_only", "closed"] = "open"
    #: Optional comma-separated e-mail domain allowlist for registration (``club.example,garden.example``;
    #: exact, case-insensitive, no subdomains). Empty = any domain. An e-mail invitation for the
    #: address is the exception; the first OIDC sign-in counts only a provider-verified address.
    registration_allowed_domains: str = ""

    #: REQ-024 AK-64 (#2133) — the platform ceiling of every tenant's member limit. A tenant's
    #: effective limit is ``min(tenant.max_members, this)``; ``max_members`` is set to at most this
    #: value, and an organisation founded without one takes it. A tenant stored above a lowered
    #: ceiling keeps its members; only the next join is refused.
    tenant_max_members_ceiling: int = Field(default=50, ge=1)

    #: #2137 (MT-041, REQ-023 §5b AK-30) — how many active service accounts one tenant may hold.
    #: A service account also takes a seat of the tenant's member limit (it is a member). Lowering the
    #: value removes nobody; only the next creation is refused (422 ``SERVICE_ACCOUNT_LIMIT_REACHED``).
    tenant_max_service_accounts: int = Field(default=20, ge=1)

    #: REQ-055 PS-SOC-020 (F-39) — how many plant profiles one tenant may hold, deleted ones not counted. Lowering
    #: the value deletes nothing; only the next profile is refused (422 ``PLANT_IDENTITY_LIMIT_REACHED``). Deleted
    #: profiles may hold as many addresses (422 ``PLANT_IDENTITY_ADDRESS_LIMIT_REACHED``).
    social_max_identities_per_tenant: int = Field(default=50, ge=1)
    #: REQ-055 PS-NFR-010, PS-SEC-033 — whether a profile may be shown outside its garden at all. ``None`` (default):
    #: the deployment mode decides (:meth:`public_profiles_enabled`). Turned off and on again, no profile comes back by
    #: itself: each garden chooses the level anew (``PublicProfileSwitch``).
    social_public_profiles_enabled: bool | None = None
    #: REQ-055 PS-NFR-010 (F-46) — accounts at other services that are linked to a plant or a garden. Needs a key
    #: (``SOCIAL_FERNET_KEY`` or ``FERNET_KEY``): without one the backend and the worker refuse to start, whatever
    #: ``ALLOW_INSECURE_DEFAULTS`` says (PS-NFR-011).
    social_enabled: bool = False
    #: Which services are offered, comma-separated. One this version does not know is not offered.
    social_providers: str = "mastodon"
    #: REQ-055 PS-SEC-039 — a key of its own for the secrets of linked accounts. Empty: one derived from
    #: ``FERNET_KEY``. Several, comma-separated, during a change of key: the first encrypts, all of them open.
    social_fernet_key: str = ""
    #: REQ-055 PS-MAS-010 — servers of other services, by name, comma-separated; each name stands for its subdomains
    #: too. Only these may be linked (empty: all), and never those of the second list.
    social_instance_allowlist: str = ""
    social_instance_denylist: str = ""
    #: Whether such a server may have an address of a private network.
    social_allow_private_instances: bool = False
    #: REQ-055 PS-SEC-010 — reads of public pages and their data together: for each sender (an IPv6 network of 64 bits
    #: is one sender), and for the whole installation.
    social_public_rate_limit: str = "60/minute"
    social_public_rate_limit_global: str = "1200/minute"
    #: The same for their pictures, apart: one list of 50 events can name 250 of them.
    social_public_media_rate_limit: str = "600/minute"
    social_public_media_rate_limit_global: str = "6000/minute"
    #: REQ-055 PS-UX-011 — whether a public page says "made with Kamerplanter" at its end.
    social_public_footer: bool = False
    #: REQ-055 PS-SOC-064 — where reports about public profiles go. Empty: the pages carry no report link.
    operator_contact_email: str = ""
    #: REQ-055 PS-SEC-037 — reports by one sender, about one address, and in the whole installation.
    rate_limit_profile_report: str = "5/day"
    rate_limit_profile_report_slug: str = "20/day"
    rate_limit_profile_report_global: str = "200/day"
    #: REQ-055 PS-PRI-040 — lifts the block on profiles of cannabis plants. The operator checks the law first.
    social_allow_regulated_species: bool = False
    #: REQ-055 PS-SOC-070 — a UTF-8 text file with one term per line ("#" starts a comment). A profile text that holds
    #: one of them is kept only after a confirmation. Empty = no list. Read once: an unreadable file refuses the
    #: start of the API, a changed one needs a restart.
    social_blocklist_file: str = ""

    #: REQ-056 §6.2 (#2142) — how many organisations one account may own (``owner_user_key``), counted in
    #: every state but ``deleted``. ``0`` = no account founds an organisation through ``POST /tenants``;
    #: organisations are then created by the platform operator only. Refused with
    #: ``422 ORGANIZATION_LIMIT_REACHED``. An account limit, not a plan dimension (REQ-056 E-04).
    tenant_max_organizations_per_user: int = Field(default=10, ge=0)

    #: #2162 review W-1 — how many e-mail invitations one account may issue in 24 hours, across all its
    #: tenants. Every e-mail invitation mails an address the inviter names and does not have to own, and
    #: any account holds ``management`` in the tenants it founds (``POST /tenants``): without a ceiling the
    #: invitation route is an open mail relay. Counted from the stored invitations, so it holds across
    #: replicas and restarts; the next one is refused with ``429 RATE_LIMIT_EXCEEDED`` before anything is
    #: stored or mailed. The per-minute burst is ``rate_limit_invitation_email``.
    tenant_invitation_emails_per_day: int = Field(default=50, ge=1)

    #: REQ-056 §8.2 / §13.6 (#2138) — tenant exports one tenant may request in 24 hours, every state
    #: counted (a failed one too). The next request answers ``429 RATE_LIMIT_EXCEEDED``. An export moves
    #: the data of every member; the limit bounds what a hijacked management session can pull.
    tenant_exports_per_day: int = Field(default=3, ge=1)

    #: REQ-056 §8.4 (#2138) — the largest tenant archive a platform admin may upload for an import, in MB
    #: (compressed upload). Above it ``413``. The unpacked size is bounded independently of this — 1 GiB, of which
    #: at most 128 MiB documents, plus a compression-ratio and row bound (``tenant_export_engine``, SEC-R2-01).
    #: This is the import route's own body ceiling in ``RequestBodyLimitMiddleware`` (+ 1 MiB of multipart
    #: framing; every other route keeps ``storage_max_file_size_mb`` + 1 MiB), bounded by the spool budget
    #: ``upload_spool_budget_mb``: the upload is spooled to ``/tmp`` before the route runs (#2138).
    tenant_import_max_upload_mb: int = Field(default=512, ge=1)

    #: REQ-056 §8.3 (#2138) — the installation secret tenant archives are signed with (HMAC-SHA256 over
    #: the manifest, through a fixed derivation label). Empty: the key is derived from ``jwt_secret_key``
    #: as before, so rotating the JWT secret makes older archives import as unverified. Set it (at least
    #: 32 characters, e.g. ``openssl rand -hex 32``) to keep archive signatures apart from token
    #: signatures; changing it makes older archives import as unverified, nothing worse.
    tenant_export_signing_secret: str = ""

    @field_validator("tenant_export_signing_secret")
    @classmethod
    def _signing_secret_is_long_enough(cls, value: str) -> str:
        """An empty secret falls back; a set one must be long enough to be one (the value is never echoed)."""
        if value and len(value) < 32:
            msg = "TENANT_EXPORT_SIGNING_SECRET must be empty or at least 32 characters long"
            raise ValueError(msg)
        return value

    #: E2E only (#1155) — email of a second, platform-admin account to seed.
    #:
    #: The full-mode E2E suite needs an account that may mutate the global
    #: catalogues, because #1120 made those platform-admin-only. It cannot be the
    #: demo user: half the suite exists to assert what an *ordinary member* is
    #: refused, and promoting the one account both roles run through would make
    #: those assertions vacuous — including #1120's own.
    #:
    #: Seeding an administrator from an environment variable is a dangerous shape
    #: on its own, so it is not gated on this alone. See
    #: ``seed_e2e_platform_admin`` for the second condition and why it was chosen.
    e2e_platform_admin_email: str | None = None

    #: Password for :attr:`e2e_platform_admin_email`. Both must be set; the seed
    #: refuses a half-configured pair rather than inventing the missing half.
    e2e_platform_admin_password: str | None = None

    #: REQ-023 / #1118 — lifetime of a QR device-pairing code, in seconds.
    #:
    #: The bounds are the guard, not the default. A pairing code is a bearer
    #: credential displayed on a screen: whoever reads it first gets a session.
    #: Below 60 s a user who has to unlock their phone and open the app cannot
    #: finish in time and re-requests codes until one lands, which turns the
    #: feature into a code generator. Above 120 s the code outlives the moment
    #: the user was looking at the screen — a QR left on an unattended monitor,
    #: in a screen share or in a shoulder-surfer's camera roll stays redeemable.
    #:
    #: Enforced by the settings model rather than by a comment or a service-side
    #: clamp: an out-of-range ``DEVICE_PAIRING_TTL_SECONDS`` refuses startup,
    #: where an operator sees it, instead of being silently reinterpreted.
    device_pairing_ttl_seconds: int = Field(default=90, ge=60, le=120)

    # REQ-016 InvenTree integration (optional). Disabled by default — a missing
    # or switched-off configuration must never crash the app (graceful
    # degradation). ``inventree_allow_private_endpoint`` opts a LAN / in-cluster
    # InvenTree instance out of the SSRF private-address block (analogous to
    # ``HA_ALLOW_PRIVATE_ENDPOINT``).
    inventree_enabled: bool = False
    inventree_allow_private_endpoint: bool = False

    # Email
    #: ``console`` (development: logs, delivers nothing), ``smtp`` or ``resend``.
    #: A ``Literal`` since #1821: an unknown value (a typo, a retired adapter) is
    #: refused when the settings load instead of silently falling back to the
    #: console adapter, which delivers no verification or reset mail at all.
    email_adapter: Literal["console", "smtp", "resend"] = "console"
    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@kamerplanter.example"
    smtp_use_tls: bool = True
    #: Resend HTTP API (#1821) — used when ``email_adapter`` is ``resend``, which
    #: refuses to load without the key. A secret: provide it through the Secret /
    #: ``.env``, never a values file.
    resend_api_key: SecretStr = Field(default=SecretStr(""), validate_default=True)
    #: Sender address; its domain must be verified in the Resend account.
    resend_from_email: str = "noreply@kamerplanter.example"

    @field_validator("resend_api_key")
    @classmethod
    def _resend_needs_its_api_key(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        """``EMAIL_ADAPTER=resend`` without ``RESEND_API_KEY`` is refused at load (#1821).

        A *field* validator, deliberately not a model validator: pydantic renders
        a model validator's failure with ``input_value=`` set to the whole input —
        every setting read from the environment, secrets included. This one
        fails only for an empty key, so its ``input_value`` is ``''``.
        """
        if info.data.get("email_adapter") == "resend" and not value.get_secret_value():
            msg = "EMAIL_ADAPTER=resend requires RESEND_API_KEY"
            raise ValueError(msg)
        return value

    # Home Assistant (optional — for sensor live-query)
    ha_url: str = ""  # e.g. "http://homeassistant.local:8123"
    ha_access_token: str = ""  # Long-Lived Access Token
    ha_timeout: int = 10  # HTTP timeout in seconds
    # SSRF opt-in (SEC-B3): the HA base_url is tenant/admin-configurable and is
    # dialed server-side with the bearer token attached. By default only public
    # addresses are allowed; the cloud-metadata / link-local range
    # (169.254.0.0/16) is ALWAYS blocked regardless of this flag. Home Assistant
    # commonly runs in the LAN over http (homeassistant.local, 192.168.x.x), so
    # operators who run it on an RFC1918/loopback address must opt in explicitly.
    ha_allow_private_endpoint: bool = False

    #: Whether a user's Apprise host target (``gotify``/``matrix``/``ntfy`` server)
    #: may sit in private address space: RFC1918, unique-local ``fc00::/7`` and
    #: shared ``100.64.0.0/10`` (#1996, REQ-030 §3.6). Unset (``None``) means the
    #: deployment mode decides — see :meth:`apprise_private_targets_allowed`: off
    #: in ``full`` (a private address there is the cluster: API server, ArangoDB,
    #: Valkey on pod IPs), on in ``light`` (one user, a LAN Gotify/ntfy is the
    #: documented use). ``APPRISE_ALLOW_PRIVATE_TARGETS=true|false`` overrides the
    #: mode in either direction. Unlike ``HA_ALLOW_PRIVATE_ENDPOINT`` (a plain
    #: ``False`` default in every mode, an admin-typed URL) these targets are typed
    #: by any user; no validator ties it to other settings, and ``DEBUG`` does not
    #: loosen it. Loopback, link-local, reserved and metadata addresses stay
    #: refused regardless.
    apprise_allow_private_targets: bool | None = None

    @field_validator("social_public_profiles_enabled", mode="before")
    @classmethod
    def _an_empty_switch_is_not_set(cls, value: object) -> object:
        """Compose hands on a variable nobody set as an empty text: the deployment mode decides then."""
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator(
        "social_public_rate_limit",
        "social_public_rate_limit_global",
        "social_public_media_rate_limit",
        "social_public_media_rate_limit_global",
        "rate_limit_profile_report",
        "rate_limit_profile_report_slug",
        "rate_limit_profile_report_global",
        "rate_limit_identity_slug_taken",
        "rate_limit_display_name_changes",
    )
    @classmethod
    def _a_limit_counted_by_hand_can_be_counted(cls, value: str) -> str:
        """Refuse at load what ``limits`` cannot parse: no route decorator reads these limits at the start.

        Without this every request would fail. A second limit after ``;`` would be dropped in silence.
        """
        parsed = parse_many(value)
        if len(parsed) != 1 or parsed[0].amount < 1:
            msg = 'must be one limit of at least 1, like "60/minute"'
            raise ValueError(msg)
        return value

    @field_validator("operator_contact_email")
    @classmethod
    def _operator_contact_email_is_one_address(cls, value: str) -> str:
        address = value.strip()
        if address and not re.fullmatch(r"[^@\s<>,;]+@[^@\s<>,;]+", address):
            raise ValueError("OPERATOR_CONTACT_EMAIL must be one mail address, without a name")
        return address

    def profile_reports_enabled(self) -> bool:
        """Whether a report about a public profile reaches anybody: an address is set, and mail leaves the house.

        The console adapter delivers nothing; only a development setup may pretend it does.
        """
        delivers = self.email_adapter != "console" or self.allow_insecure_defaults
        return bool(self.operator_contact_email) and delivers

    def public_profiles_enabled(self) -> bool:
        """The effective switch of the public plant profiles: the explicit setting, else on in ``full`` mode only."""
        if self.social_public_profiles_enabled is not None:
            return self.social_public_profiles_enabled
        return self.kamerplanter_mode != "light"

    def apprise_private_targets_allowed(self) -> bool:
        """The effective Apprise private-target switch: the explicit setting, else ``light`` mode."""
        if self.apprise_allow_private_targets is not None:
            return self.apprise_allow_private_targets
        return self.kamerplanter_mode == "light"

    # Reactive frost-warning threshold (°C) for the HA
    # ``binary_sensor.kp_{location}_frost_warning`` entity. A warning fires when
    # a location's latest ambient temperature is at/below this value. The small
    # positive margin over 0 °C accounts for ground frost occurring while
    # screen-height air temperature still reads a few degrees higher.
    frost_warning_threshold_celsius: float = 3.0

    # Proactive (forecast-based) frost early-warning (Issue #392, REQ-005 /
    # REQ-039). Evaluated over the persisted daily ``weather_forecasts`` records
    # (REQ-046) instead of the current air temperature, so a grower is warned
    # *before* a frost night. Deliberately kept SEPARATE from the reactive
    # ``frost_warning_threshold_celsius`` (3.0 °C): the forecast threshold is set
    # a touch more conservative (closer to 0 °C) because a multi-day-ahead daily
    # minimum carries more forecast uncertainty than a just-measured reading, so
    # only a clearer frost signal should raise the proactive warning.
    frost_forecast_threshold_celsius: float = 2.0
    # Horizon as the *number of calendar days scanned starting today* (inclusive).
    # Default 2 = today + the next day (≈ the 24–48 h window of Issue #392); 1 =
    # only today; 0 scans no day.
    frost_forecast_horizon_days: int = 2

    # REQ-046 Weather data sources (public services + Home Assistant)
    weather_enabled: bool = False
    weather_default_public_source: str = "open-meteo"
    open_meteo_base_url: str = "https://api.open-meteo.com/v1/forecast"
    dwd_base_url: str = "https://api.brightsky.dev"
    openweathermap_base_url: str = "https://api.openweathermap.org/data/2.5"
    open_meteo_enabled: bool = True
    dwd_enabled: bool = True
    openweathermap_enabled: bool = True
    weather_fetch_timeout_s: int = 20
    # REQ-046 §3.6a (#2934) — hours between two successful weather fetches. An hourly
    # beat asks whether one is due; the platform admin's DB value overrides this one.
    # 6 is the minimum (provider quota) and the default; 168 (one week) the maximum.
    weather_fetch_interval_hours: int = Field(default=6, ge=6, le=168)
    weather_max_rps_per_provider: float = 1.0

    # REQ-041 NASA POWER — global, keyless reanalysis source for daily values and
    # long-term climate normals (power.larc.nasa.gov). CC-BY-4.0 / US-public-domain
    # (attribution requested; see ``weather_attributions.py`` + NOTICE.md).
    nasa_power_base_url: str = "https://power.larc.nasa.gov/api/temporal"
    #: NASA POWER daily values lag real time (quality control); skip the most
    #: recent ``latency`` days and fetch a ``days_back`` look-back window ending
    #: there. Both are configurable so a slow-to-publish region can widen them.
    nasa_power_data_latency_days: int = 7
    nasa_power_daily_days_back: int = 14
    #: Climate normals are near-static, so a fetched record is re-pulled only after
    #: this TTL — keeps the monthly beat idempotent and NASA POWER un-hammered.
    nasa_power_climate_ttl_days: int = 180
    #: Kill-switch for the monthly ``fetch_climate_normals`` beat (independent of
    #: the daily-forecast ``weather_enabled`` switch; both must be on to run).
    nasa_power_climate_enabled: bool = True

    # REQ-039 — quarterly beat that re-derives ``Site.hardiness_zone`` from the
    # climate normals for non-manually-set sites. Kill-switch; consumes the
    # REQ-041 climate normals, so it is only useful when those are being fetched.
    hardiness_zone_refresh_enabled: bool = True

    # REQ-037 Evapotranspiration / irrigation demand — the daily
    # ``compute_irrigation_demand`` beat materialises FAO-56 ET₀ → net irrigation
    # demand for outdoor/greenhouse sites. Gated additionally by ``weather_enabled``
    # (no forecasts → nothing to compute).
    irrigation_demand_enabled: bool = True
    #: ``IRRIGATION_DEMAND_HORIZON_DAYS`` (REQ-037 v1.6 §3.3, §5; F-29): how many following days the soil-water
    #: balance computes ahead, each as its own look-ahead record. Only locations with a store get them. 3 is the
    #: existing configuration, not an agronomic value (review 3002 §7 Nr. 14); bounded by what a daily forecast
    #: reaches (0 switches the look-ahead off).
    irrigation_demand_horizon_days: int = Field(default=3, ge=0, le=14)
    #: Assumed effective root-zone depth (mm of soil) when converting a substrate's
    #: water-holding-capacity percentage into a millimetre cap on the net demand.
    irrigation_root_zone_depth_mm: float = 300.0

    # REQ-047 Season & overwintering automation — transition thresholds (°C) and
    # the hysteresis window; SEASON_STATE_EVAL_ENABLED is the Celery kill-switch.
    season_pre_winter_temp_c: float = 5.0
    season_frost_temp_c: float = 2.0
    season_spring_temp_c: float = 10.0
    season_signal_threshold_days: int = 3
    season_state_eval_enabled: bool = True
    #: Look-ahead window (days) for the live frost forecast — the single source of
    #: truth shared by the signal resolver and the state engine (no copy-paste).
    season_live_forecast_window_days: int = 7

    # REQ-018 environment-control loop (opt-in kill-switch). When off, the
    # evaluate_control_rules / sync_actuator_states / expire_manual_overrides
    # beats are not scheduled — actuators are still fully manageable via the API.
    actuator_control_loop_enabled: bool = False

    # TimescaleDB (optional — for sensor time-series)
    timescaledb_enabled: bool = False
    timescaledb_host: str = "localhost"
    timescaledb_port: int = 5432
    timescaledb_database: str = "kamerplanter_sensors"
    timescaledb_username: str = "postgres"
    timescaledb_password: str = "changeme"
    timescaledb_pool_min_size: int = 2
    timescaledb_pool_max_size: int = 10

    # Knowledge Service (optional — standalone RAG microservice)
    knowledge_service_enabled: bool = False
    knowledge_service_url: str = "http://knowledge-service:8000"

    # REQ-031 KI-Assistent — three-stage feature toggle (§1.3).
    # Stage 1 (Operator): when false the whole KI API answers HTTP 404, as if
    # the endpoints did not exist. Stages 2 (tenant setting) and 3 (user consent)
    # are evaluated per request in the service layer.
    ai_features_enabled: bool = False
    # Async KnowledgeServiceAdapter timeout + circuit-breaker tuning (§4.1).
    ai_knowledge_service_timeout_s: float = 60.0
    ai_circuit_breaker_threshold: int = 3
    ai_circuit_breaker_window_s: float = 60.0
    ai_circuit_breaker_cooldown_s: float = 60.0
    # Light-mode public /ai/ask rate limit (per client IP).
    ai_public_rate_limit_per_min: int = 10
    # REQ-031 §3 (#2110, MT-013) — daily budgets of LLM calls, counted in Valkey
    # per UTC day, on top of the per-minute ``rate_limit_inference`` every
    # generating KI route carries. ``0`` switches one budget off.
    #: Calls one account may start in one tenant per day (tips, daily tip,
    #: "why?", chat message, glossary generation, KI diagnosis together).
    ai_budget_user_calls_per_day: int = Field(default=50, ge=0)
    #: Calls all members of one tenant may start together per day. Sized for a
    #: community garden of about ten active growers.
    ai_budget_tenant_calls_per_day: int = Field(default=500, ge=0)
    #: LLM tokens (prompt + completion, as the knowledge service reports them)
    #: one tenant may spend per day. A RAG answer costs roughly 2 000-5 000
    #: tokens, so the default sits above the call budget and binds only when
    #: answers grow unusually long.
    ai_budget_tenant_tokens_per_day: int = Field(default=2_000_000, ge=0)

    # REQ-033 MCP server (Model Context Protocol). Opt-in aggregation layer over
    # the existing services, served in-process by the backend and gated by
    # service-account API keys (§4.3). When false, the MCP endpoints answer
    # HTTP 404 as if they did not exist (mirrors the AI operator flag).
    mcp_server_enabled: bool = False
    #: Idempotency-record TTL for MCP write tools (§2.6, AC-22).
    mcp_idempotency_ttl_hours: int = 24
    #: mcp_audit_log retention window (NFR-011, AC-S4).
    mcp_audit_retention_days: int = 90
    #: Ceiling on the **Base-64** image payload of a single ``get_diary_entry_photos``
    #: call (REQ-050 §4.4, REQ-033 §4.3b). Measured on the encoded wire size,
    #: because that is what a model's context actually pays for. Exceeding it is
    #: answered with ``payload.too_large``; the call is **never** silently
    #: truncated (AK-08) — an agent that believes it saw every photo while two
    #: were missing draws wrong conclusions and never finds out.
    #:
    #: ``ge=1`` is load-bearing (SEC-008). The reader used to clamp the value at
    #: zero and the guard returned early on a non-positive ceiling, so
    #: ``MCP_MAX_IMAGE_PAYLOAD_MB=0`` — and every negative value — meant
    #: **unlimited**: the exact opposite of what an operator setting it to zero
    #: intends, and the amplifier for any unbounded-assembly bug. There is no
    #: sensible "off" for this ceiling, so the value is refused at startup
    #: instead of being reinterpreted.
    mcp_max_image_payload_mb: int = Field(default=4, ge=1)

    # ── REQ-013 §2.3a — diary environment snapshot ───────────────────────────
    #: Kill-switch. Off means every new entry is stored with
    #: ``environment_status: not_attempted`` — honest, and distinguishable from
    #: "we looked and found nothing".
    diary_environment_capture_enabled: bool = True
    #: A reading older than this is **not** captured. An entry that claims
    #: "22 °C" from a sensor that last spoke yesterday is worse evidence than an
    #: entry with no climate at all, so the bound errs towards dropping.
    #:
    #: 60 minutes: indoor climate sensors report every few minutes, and even a
    #: battery-powered Zigbee/BLE hygrometer with a heartbeat sends within the
    #: hour, so a healthy sensor is always well inside the window. An hour is
    #: also the coarsest resolution at which "the conditions when the grower
    #: looked" is still the same weather situation — beyond it the value
    #: describes a different afternoon.
    #:
    #: Global rather than per-tenant on purpose: the bound follows from sensor
    #: reporting cadence, which is a property of hardware, not of a garden.
    diary_environment_max_age_minutes: int = Field(default=60, ge=1)
    #: Hard wall-clock ceiling for the whole capture. Creating a diary entry is
    #: an interactive POST and the write itself costs milliseconds; a sensor read
    #: that hangs must not hold it. Every outbound call inside the capture is
    #: given at most the time left of this budget, so the create can never wait
    #: longer than this on the environment.
    #:
    #: 3 s: still inside "the save felt immediate", and generous enough for a LAN
    #: Home Assistant to answer several entities. Overrunning it is not an error
    #: state of the entry — it is recorded as ``environment_status: unavailable``
    #: with whatever arrived in time.
    diary_environment_capture_timeout_seconds: float = Field(default=3.0, gt=0)

    # Shared secret for the cluster-internal M2M services (knowledge-service,
    # inference-service). Sent as ``Authorization: Bearer <token>`` on every
    # call. Must match the token those services expect (same key in
    # ``kamerplanter-secrets``). Required in production once either service is
    # enabled — the startup gate refuses to boot without it (AP-4, INF-S1/S2).
    internal_service_token: str = ""

    # Prometheus metrics (#2129, NFR-007). A listener of its own, never a route of
    # the API app: the public ingress reaches the API on port 8000 and must not
    # reach the metrics. ``0`` (the default) starts no listener at all; the chart
    # sets the port when ``monitoring.enabled`` is on and admits only the
    # configured Prometheus to it (helm/kamerplanter/values.yaml, ``monitoring``).
    metrics_port: int = Field(default=0, ge=0, le=65535)
    metrics_bind_address: str = "0.0.0.0"  # noqa: S104 — the pod's own interface; the NetworkPolicy gates it

    # #2154 — the Celery worker's readiness file. Empty (the default, and every
    # compose/dev setup) changes nothing. Set — the Helm chart does — the worker
    # proves its ArangoDB login before it consumes a message and refuses to start
    # when it cannot (a rollout then keeps the old worker), writes this file once
    # it consumes and removes it on shutdown; the chart's startup and readiness
    # probes test for it.
    worker_ready_file: str = ""

    # mDNS / Zeroconf Discovery
    mdns_enabled: bool = False  # Enable only for local/on-premise deployments (opt-in)
    #: Port the announced address answers on (#3400): the published image listens on 8000. Where a proxy on the same
    #: machine serves ``/api`` over http, its port (the bundled nginx: 8080) is the one to announce, so no other
    #: device needs 8000 (#3425); a proxy on another machine belongs in ``APP_BASE_URL``, announced as a URL.
    mdns_port: Annotated[int, Field(ge=1, le=65535)] = 8000
    # Empty: generated once and kept in the database. Alphanumeric + inner hyphens (a DNS label), max 64 chars
    instance_id: Annotated[str, Field(max_length=64, pattern=r"^([a-zA-Z0-9]([a-zA-Z0-9\-]*[a-zA-Z0-9])?)?$")] = ""

    # Rate limiting
    #: Where the IP rate limits (the shared slowapi ``limiter``) keep their
    #: counters (#2045). A ``limits`` storage URI whose scheme is one of
    #: :data:`RATE_LIMIT_STORAGE_SCHEMES` — ``redis://…``, ``rediss://…``,
    #: ``redis+unix://…`` or ``memory://``; anything else refuses to load.
    #:
    #: **Empty means "use ``redis_url``", and that default is the fix.** slowapi
    #: falls back to ``memory://`` when given no storage, so every replica and
    #: every worker process counted on its own and ``N`` processes multiplied each
    #: documented limit by ``N``. Requiring an explicit value instead would let a
    #: forgotten one reproduce exactly that, silently; deriving it from the Valkey
    #: the backend already needs makes the shared count the state nobody has to
    #: remember.
    #:
    #: Set it to point the counters at a different Valkey database, or to
    #: ``memory://`` where one process *is* the deployment (the unit-test suite,
    #: a single-process dev server). If the configured storage is unreachable the
    #: limiter counts per process until it is back — the pre-#2045 bound, never
    #: open, and no 500 for a storage error (``app/common/rate_limit.py``).
    rate_limit_storage_url: str = ""

    @field_validator("rate_limit_storage_url")
    @classmethod
    def _rate_limit_storage_url_has_a_usable_scheme(cls, value: str) -> str:
        """Refuse a storage URI the limiter cannot count in, without echoing it (#2045).

        Unchecked, an unknown scheme fails inside ``limits`` while the auth
        router is imported — before the redacting log setup — with a message
        that is the whole URI, Valkey password included. The message here names
        the allowed schemes only: not even the configured scheme, because a
        value without ``://`` (``user:password@host``) parses its secret as one.
        """
        if value and not rate_limit_storage_scheme_is_usable(value):
            allowed = ", ".join(f"{scheme}://" for scheme in RATE_LIMIT_STORAGE_SCHEMES)
            msg = f"unsupported rate-limit storage scheme (value withheld); allowed: {allowed}, or empty for REDIS_URL"
            raise ValueError(msg)
        if value and not storage_url_authority_is_well_formed(value):
            raise ValueError(_malformed_url_message("RATE_LIMIT_STORAGE_URL"))
        return value

    rate_limit_auth: str = "20/minute"
    #: Per-account budgets of the expensive authenticated routes (#2109), each
    #: route counted on its own. Keyed on the authenticated principal
    #: (``user_rate_limit_key``), on the client address only where none was
    #: resolved. ``rate_limit_general`` ("100/minute") was removed with them:
    #: no code ever read it.
    #:
    #: ``rate_limit_upload`` — every route that takes a file upload (attachments,
    #: plant and task photos, pest-image contributions, the CSV import). Each
    #: upload is buffered, magic-byte checked, EXIF-stripped and queues a
    #: thumbnail render. 30 a minute covers a user picking a whole batch from
    #: the gallery (the clients upload one request per photo).
    rate_limit_upload: str = "30/minute"
    #: ``rate_limit_inference`` — routes that run a model per request (CV
    #: diagnosis, pest detection, plant identification, reference contribution,
    #: and since #2110 every route that puts a prompt in front of an LLM: tip and
    #: daily-tip generation, "why?", chat message, glossary generation, KI
    #: diagnosis). Below the upload budget: one inference costs more than one
    #: upload, and nobody photographs twenty plants a minute for a diagnosis. The
    #: per-day caps of identification and contribution and the daily AI budgets
    #: (``ai_budget_*``) stay in force on top.
    rate_limit_inference: str = "20/minute"
    #: ``rate_limit_export`` — the PDF renders under ``/print``. A print is a
    #: deliberate act; twenty a minute leaves room for retries and several
    #: label sheets in a row.
    rate_limit_export: str = "20/minute"
    #: ``POST /api/v1/privacy/email-change`` (REQ-025 Art. 16), per client IP.
    #:
    #: Deliberately far below ``rate_limit_auth`` rather than equal to it. The
    #: ``/auth/*`` routes are interactive retry surfaces — a user who mistypes a
    #: password legitimately submits several times a minute — and their per-minute
    #: budget is sized for that. This endpoint is different in kind: every call
    #: mails a **caller-chosen address**, either the verification link (free
    #: address) or the "someone tried to use your address" notice (taken one), so
    #: its limit bounds outbound mail to third parties, not login retries.
    #: 20/minute would allow 1200 such mails an hour from one source. Changing an
    #: account's address is a rare, deliberate act; a handful of attempts an hour
    #: covers a typo plus a change of mind.
    rate_limit_email_change: str = "5/hour"
    #: ``POST /api/v1/tenants/{slug}/invitations/email`` (#2162 review W-1), per account
    #: (``user_rate_limit_key``). Like ``rate_limit_email_change`` every call mails an address the
    #: caller names; inviting a handful of people in a row is the legitimate burst. The daily
    #: ceiling per account is ``tenant_invitation_emails_per_day``.
    rate_limit_invitation_email: str = "10/minute"
    #: ``POST /api/v1/t/{slug}/notifications/test`` (REQ-030), per client address.
    #:
    #: **Why there is a limit at all.** The route's docstring claimed "Rate limited
    #: to 5 requests per hour per user" while no limiter existed anywhere in the
    #: module — found by the #1353 write-route sweep. Every call sends a real
    #: notification out through a configured channel (mail, push, Home Assistant),
    #: so an unbounded one is outbound volume and provider cost that any member can
    #: spend in a loop.
    #:
    #: **Per address, not per user, and the docstring now says so.** The shared
    #: ``limiter`` keys on ``resolve_client_ip`` (#1130), and a per-user bucket
    #: would need the key function to see the authenticated principal, which it
    #: does not. Bounding the burst from one source is the control that is actually
    #: implementable here; claiming the other one is how this started.
    #:
    #: **Why an hour.** The blast radius is the caller's *own* channel with a fixed
    #: body, so this is not a spam vector against third parties — it is cost and
    #: noise. Testing a channel is a rare, deliberate act: a handful of attempts an
    #: hour covers a misconfigured endpoint plus a retry after fixing it.
    rate_limit_notification_test: str = "5/hour"
    #: ``GET /api/v1/system/takeover-status`` and ``POST /api/v1/system/takeover`` (REQ-027 §7a, #1855 R3 W-5),
    #: per account. Every refused decision writes an audit row and the eligibility check scans the accounts;
    #: a person decides once, the dialog asks the status once per session - ten a minute is ample.
    rate_limit_takeover: str = "10/minute"
    #: ``POST /api/v1/privacy/email-change/confirm`` (REQ-025 Art. 16), per client IP.
    #:
    #: **Why there is a limit at all** (#990). The endpoint is unauthenticated and
    #: state-changing. The argument for leaving it alone — the token is 32 random
    #: bytes compared by hash, so guessing is not a realistic attack — is true
    #: today and is a property of *code*, which can change without anyone
    #: re-deriving this decision. A limit is cheap insurance that does not depend
    #: on that property holding.
    #:
    #: **Why not ``rate_limit_email_change``.** That one bounds outbound mail to a
    #: caller-chosen address, so its budget is cumulative and its window is an
    #: hour. Confirming sends no mail; it bounds token *attempts*, where the thing
    #: worth bounding is a burst from one source, not an hourly quota. An hourly
    #: budget would also keep punishing a legitimate user long after a retry storm
    #: spent it. A limit sized for a different threat is a limit nobody can reason
    #: about, so this is its own setting with its own window.
    #:
    #: **Where 10 comes from — the legitimate side, not the attacker side.** No
    #: per-IP figure makes a 2^256 token guessable or ungessable; an attacker with
    #: many source addresses is not bounded by anything ``get_remote_address`` can
    #: see. So the number is chosen as "comfortably above legitimate use, and no
    #: higher". Legitimate use is one request; a reload or a retry over a flaky
    #: connection makes two or three. Ten leaves room for several people
    #: confirming in the same minute behind one NAT — for an act each account
    #: performs a handful of times ever.
    #:
    #: **Link prefetching does not apply here**, which is the standard objection
    #: to a tight limit on a confirm link. Outlook Safe Links, Gmail's proxy and
    #: corporate URL detonation issue **GET** requests; this is a ``POST`` with a
    #: JSON body, so a prefetcher cannot spend the budget. A sandbox that renders
    #: the landing page and executes its JavaScript could — ten absorbs that too.
    rate_limit_email_change_confirm: str = "10/minute"
    #: ``GET /api/v1/privacy/export/{key}/download`` (REQ-025 Art. 15), per client IP.
    #:
    #: **Why a limit at all** (#1666). Every call streams a complete copy of an
    #: account's personal data out of object storage. The route is authenticated
    #: and ownership-checked, so this is not an access control; it bounds the
    #: cost and the blast radius of a leaked session or a client stuck in a loop,
    #: and it brings the route in line with its siblings, which all carry one.
    #:
    #: **Where 10 an hour comes from — the legitimate side.** A bundle is
    #: downloaded once, perhaps again after an interrupted transfer or on a second
    #: device, within its 72-hour window. Ten an hour covers that with room for
    #: several people behind one NAT address. It sits above
    #: ``rate_limit_email_change`` (that one bounds mail to third parties) and far
    #: below ``rate_limit_auth`` (an interactive retry surface): a download is
    #: neither.
    rate_limit_export_download: str = "10/hour"
    #: The garden-plan writes — ``POST /sites/{key}/plan/batch`` and ``PUT /sites/{key}/plan/boundary``
    #: (REQ-053 GP-NFR-056, SR-017), per account. A save is one Arango transaction of up to 500
    #: operations plus an O(n·m) containment check, and a grower who drags objects around saves
    #: in bursts, not in a stream: 10 a minute is the spec's figure and covers an editor that
    #: saves on every pause with room for a retry after a revision conflict.
    rate_limit_plan_batch: str = "10/minute"
    #: ``POST /irrigation-zones/{key}/log-watering`` (GP-API-053): a watering round writes one event per bed.
    rate_limit_zone_log_watering: str = "20/minute"
    #: ``POST /irrigation-zones/{key}/rain-skipped`` (GP-FR-117, WP 9.13): the same cost as a round - one event per
    #: bed in one transaction - so the same figure, in a bucket of its own so either can be tuned alone.
    rate_limit_zone_rain_skipped: str = "20/minute"
    #: The garden-plan exports — ``GET /t/{slug}/sites/{key}/plan/render.svg``, ``…/plan/export`` and
    #: ``GET /t/{slug}/print/garden-plan/{site_key}`` (REQ-053 GP-NFR-056, SR-017), **per account** and per route. A
    #: PDF is a WeasyPrint render of a full-size plan and the SVG and the JSON read every document of the site, so
    #: the cost is the same kind as ``rate_limit_export``; the spec's 10 a minute is the figure. A person who
    #: exports a few formats of one plan and retries a size stays well inside it. The bed list CSV
    #: (``GET /t/{slug}/locations?format=csv``, GP-FR-145, WP 8.25) is metered by it too, in a bucket of its own; the
    #: JSON list of that route is not.
    rate_limit_plan_export: str = "10/minute"
    #: The same three routes, per **tenant** (GP-NFR-056): 30 a minute across all members *and* all three routes
    #: (one bucket), so a club of thirty parcel holders cannot together keep the renderer busy while each stays
    #: inside the per-account budget. The bed list CSV (``GET /t/{slug}/locations?format=csv``, WP 8.25) draws on the
    #: same bucket.
    rate_limit_plan_export_tenant: str = "30/minute"
    #: ``POST /t/{slug}/sites/{key}/plan/import`` (REQ-053 GP-NFR-056, SR-017), per **tenant**: an import reads up to
    #: 5 MB, checks every entity against the plan and, applied, rewrites the whole structure in one transaction. The
    #: assistant needs two requests (the dry run, then the write) and a retry after a refused file; three a minute
    #: covers that for one person and keeps a club's members from queueing imports behind each other.
    rate_limit_plan_import: str = "3/minute"
    #: ``POST /t/{slug}/plant-instances/{key}/timeline/backfill`` (REQ-055 PS-SEC-037, F-26), started runs per
    #: **tenant**: a run reads every record of a plant and writes its events. Previews do not count.
    rate_limit_timeline_backfill: str = "20/hour"
    #: The same route per **account**, previews included: a preview reads as much as a run.
    rate_limit_timeline_backfill_requests: str = "30/minute"
    #: Answers "this address is taken" of the profile routes (REQ-055 PS-SEC-037, F-39), per **account**: an address is
    #: unique across the installation, so each answer says that somebody has it. After 30 no address is looked up.
    rate_limit_identity_slug_taken: str = "30/hour"
    #: ``GET /t/{slug}/identities/slug-suggestions`` (REQ-055 PS-SEC-037, F-39), per **account**.
    rate_limit_identity_slug_suggestions: str = "60/hour"
    #: Creating a plant profile, changing its fields and its visibility (REQ-055 PS-SEC-037, F-40), per **account** and
    #: together: the hint ``person_name`` answers whether somebody in the garden has a name.
    rate_limit_identity_changes: str = "120/hour"
    #: New display names (``PATCH /users/me``), per **account** (REQ-055 PS-SOC-072, F-44): each keeps the texts with
    #: the old name off the public profiles until somebody confirms them.
    rate_limit_display_name_changes: str = "10/day"
    #: ``POST /t/{slug}/bed-templates/import`` (REQ-053 GP-API-071, WP 9.9), per **tenant**: one document of at most
    #: 256 KB, cheap to check - but the dialog needs several requests (the dry run, a 409 with a proposed name, the
    #: check again, the confirmation). The plan import's 3 a minute would answer 429 inside that normal flow.
    rate_limit_bed_template_import: str = "10/minute"
    #: ``POST /t/{slug}/sites/{key}/beds/import-csv`` (REQ-053 GP-FR-174, WP 8.26), per **account**: a bed list is at
    #: most 1 MiB and 500 rows, and the wizard needs a dry run, the confirmation and a few correction loops (the user
    #: fixes the sheet and checks again). 10 a minute covers that for one person.
    rate_limit_plan_csv_import: str = "10/minute"
    #: The same route per **tenant** (GP-NFR-056, #2669 SEC-003): 30 a minute across all members, so a club cannot
    #: together keep the placement and the plan rules busy while each member stays inside the per-account budget.
    rate_limit_plan_csv_import_tenant: str = "30/minute"
    #: ``POST /t/{slug}/care-events`` and its supersede / void / redact siblings (REQ-053 GP-NFR-056, SR-017),
    #: per account. A care log entry is one small document; 60 a minute covers a round of quick-log chips in
    #: the field with room for a retry, and bounds a runaway client.
    rate_limit_care_events: str = "60/minute"
    #: ``GET /t/{slug}/care-events?format=csv`` (REQ-053 GP-FR-104, WP 8.4), per account; the JSON list is not
    #: limited by it. A download reads up to 50 000 rows and resolves every name, so it is the expensive form of the
    #: list: ten a minute covers a person who tries a few filters and retries.
    rate_limit_care_events_export: str = "10/minute"
    #: ``POST /t/{slug}/tasks/{key}/complete``, ``POST …/tasks/batch/status`` and ``POST …/tasks/{key}/reopen``
    #: (REQ-053 GP-FR-083/088/149, WP 4.3), per account. Each call is one Arango transaction over the task, its
    #: care-log line and its specialist document; a batch carries up to 200 tasks. 120 a minute covers a round of
    #: "Erledigt" taps and undo snackbars in the field (the UI debounces at 300 ms) and bounds a runaway client.
    rate_limit_task_completion: str = "120/minute"
    #: ``POST /t/{slug}/locations/{key}/quick-planting`` and ``…/clear`` (REQ-053 GP-NFR-056, SR-017), per account.
    #: Each call is one transaction that writes up to ``QUICK_PLANTING_MAX_QUANTITY`` plants (quick-planting) or
    #: ends every run of a bed (clear); a grower in the garden taps through a few beds, not a stream, and a
    #: retry after a dropped connection must fit. 20 a minute is the spec's figure.
    rate_limit_bed_actions: str = "20/minute"
    #: ``POST /api/v1/admin/platform/tenant-imports`` (REQ-056 §8.4, #2138), per account: each call reads,
    #: verifies and stores an archive of up to ``TENANT_IMPORT_MAX_UPLOAD_MB``.
    rate_limit_tenant_import: str = "10/hour"
    #: ``POST /api/v1/auth/refresh``, per client IP (#1131).
    #:
    #: **Why its own setting and not ``rate_limit_auth``.** That budget's own
    #: docstring sizes it for "an interactive retry surface — a user who mistypes
    #: a password". Refresh is the opposite of interactive: ``AuthProvider``
    #: dispatches one on **every** app bootstrap — every tab, every reload, and
    #: anonymous visitors too (they get 401, but the limiter runs first and the
    #: attempt is spent) — plus one per 401 the interceptor retries. Behind a
    #: corporate NAT or CGNAT, twenty page loads a minute from one address is
    #: ordinary traffic, and the twenty-first would be refused.
    #:
    #: **Why a limit at all**, given that the token is a 512-bit-class secret
    #: looked up by hash: this is the only public token-*accepting* endpoint in
    #: ``/auth/*`` with a body transport (#1118), and every other one carries a
    #: budget. Defence in depth, sized so it cannot fire on legitimate use.
    rate_limit_token_refresh: str = "60/minute"
    #: ``POST /api/v1/auth/device-pairing/redeem`` (#1118), per client IP.
    #:
    #: **Why its own setting and not ``rate_limit_auth``.** The ``/auth/*`` budget
    #: is sized for an interactive retry surface — a user who mistypes a password
    #: legitimately submits several times a minute. Redemption is not that: the
    #: code is scanned from a QR image, so the legitimate client submits it
    #: **once**, and a second attempt only happens after re-scanning a fresh code.
    #: There is no typo to retry, hence no reason to fund twenty attempts a minute.
    #:
    #: **What it does and does not bound.** It bounds a burst from one source
    #: address; it is not what makes the 256-bit code unguessable (nothing per-IP
    #: is, against an attacker with many addresses — that is the code's entropy
    #: plus the 60–120 s TTL). The behavioural guard is the per-IP lockout in
    #: ``AuthService.redeem_device_pairing``; this limit sits in front of it so a
    #: flood never reaches the code store at all.
    #:
    #: **Where 10 comes from — the legitimate side.** One scan is one request.
    #: Ten leaves room for several people pairing devices in the same minute
    #: behind one NAT address, and stays deliberately below ``rate_limit_auth`` so
    #: the two surfaces cannot be confused for one budget.
    rate_limit_device_pairing_redeem: str = "10/minute"
    #: ``POST /api/v1/auth/resend-verification`` (REQ-023 §3.2b, #2037), per client IP.
    #:
    #: **Why its own setting and not ``rate_limit_auth``.** Like
    #: ``rate_limit_email_change`` this route may mail a **caller-chosen address**,
    #: so its budget bounds outbound mail to third parties, not interactive
    #: retries; 20/minute would fund 1200 mails an hour from one source.
    #:
    #: **What it does not bound.** One recipient from many sources — that is the
    #: per-address budget (three requests, refilled after an hour without one;
    #: ``AuthService.MAX_VERIFICATION_RESENDS_PER_WINDOW``), which answers
    #: silently so it cannot become an enumeration oracle. This per-IP limit
    #: answers 429, which is safe because it is a property of the source, never
    #: of the address.
    #:
    #: **Where 10 an hour comes from — the legitimate side.** A user asks for a
    #: new link once, perhaps twice; ten leaves room for several people behind
    #: one NAT address.
    rate_limit_resend_verification: str = "10/hour"
    #: ``GET /api/v1/calendar/feeds/{key}/feed.ics`` (REQ-015 CF-004, #2226), per client IP.
    #:
    #: **Why a limit at all**, given that the feed token is a 256-bit secret looked
    #: up by hash: the route is unauthenticated and renders a calendar per call
    #: (five event-source reads), so a flood would drive database load one cheap
    #: request at a time. CF-004 puts it in the "anonymous" tier of NFR-001 §6.3:
    #: 30 a minute per address.
    #:
    #: **The legitimate side.** A calendar client polls a subscription every 15
    #: minutes to every few hours, Home Assistant's calendar coordinator about as
    #: often. Thirty a minute leaves room for many subscriptions behind one NAT
    #: address.
    rate_limit_calendar_feed: str = "30/minute"
    #: The same route, per presented feed token (#2226 review SEC-005), on top of
    #: the per-address limit above. A subscription URL pasted into several
    #: devices (phone, laptop, Home Assistant) is polled a few times an hour by
    #: each; sixty an hour leaves room for that and bounds a leaked URL polled
    #: from many addresses at once. Keyed by a digest of the token, so nobody
    #: without the token can spend its budget.
    rate_limit_calendar_feed_per_token: str = "60/hour"
    #: ``GET /api/health``, per client IP (#1210, SEC-003).
    #:
    #: **Why this endpoint has a limit and the Kubernetes probes do not.** The
    #: cluster probes ``/api/v1/health/live`` and ``/api/v1/health/ready``
    #: (``helm/kamerplanter/values.yaml``), which stay unlimited — throttling a
    #: kubelet would restart healthy pods. ``/api/health`` is the *public* M2M
    #: endpoint: unauthenticated by design (major negotiation happens before there
    #: is a token, #1124) and doing real work per call — it walks the whole router
    #: graph for ``supported_majors`` and, where those integrations are enabled,
    #: performs **synchronous** probes against TimescaleDB and the knowledge
    #: service. That last part is the actual amplification: an unauthenticated
    #: caller could drive load into internal services one cheap request at a time.
    #: The limiter had no ``default_limits``, so an undecorated route was
    #: unbounded; this route is decorated rather than a global default being
    #: introduced, because a global default would silently re-price every route in
    #: the application.
    #:
    #: **Where 60 comes from — the legitimate side.** A Home Assistant integration
    #: polls on the order of once a minute, an Android client calls this once per
    #: base-URL negotiation, an operator during an incident a handful of times.
    #: Sixty a minute leaves an order of magnitude of headroom for several such
    #: clients behind one NAT address while still bounding a flood.
    #:
    #: **Counted per process, in memory** (#2048, ``process_memory_limiter``):
    #: the bound is about amplification, not a budget that must hold across
    #: replicas, and a health request must never wait on the shared Valkey —
    #: least of all while it is down. The deployment-wide bound is this value
    #: times the number of backend processes.
    rate_limit_health: str = "60/minute"

    #: How many proxy addresses **our own** infrastructure appends to the right
    #: end of ``X-Forwarded-For`` (#1151).
    #:
    #: Every proxy in the chain appends, so the trustworthy entries sit at the
    #: right and anything a caller invents is pushed left. `resolve_client_ip`
    #: therefore counts in from the right by this many entries. Reading the
    #: *left-most* entry — what it did before — hands the caller the pen:
    #: ``nginx.conf`` proxies with ``$proxy_add_x_forwarded_for``, so a
    #: client-supplied header survives as the left-most value, and the controls
    #: that key on it (the device-pairing lockout, the service-account
    #: ``ip_allowlist``) could be walked around by rotating it.
    #:
    #:   * ``0`` — client → nginx → backend (the e2e and dev stacks): the caller
    #:     is the last entry, the one nginx wrote.
    #:   * ``1`` — client → ingress → nginx → backend (production): nginx
    #:     appended the ingress's address, so the caller is second to last.
    #:
    #: **The default is the shallow one deliberately.** Set too low, the resolved
    #: address drifts towards the nearest proxy and the controls bind more
    #: coarsely than intended — a degradation (this is the shared-bucket problem
    #: #1130 describes). Set too high, the resolver starts reading entries a
    #: caller can write — a bypass. A deployment that adds a hop must raise this;
    #: forgetting to is safe, forgetting the other direction is not.
    #:
    #: ``ge=0`` is not decoration: a negative value made `resolve_client_ip`
    #: index past the end of the chain and raise ``IndexError`` on every request
    #: carrying the header — a typo would have become an HTTP 500 crashloop on
    #: device pairing, MCP auth and service-account validation instead of a
    #: startup failure.
    trusted_proxy_hops: int = Field(default=0, ge=0)

    # REQ-025 Privacy / GDPR
    erasure_tombstone_salt: str = ""  # NFR-011 §4: must be >= 32 chars in production
    #: NFR-011 §3.4 L-1/L-2 (#1812): keys the log pseudonyms — the ``sub_…``
    #: subject references and ``email_sha256`` digests on log lines, and where
    #: such a reference is persisted (``requested_by_subject`` of erasure and
    #: tenant-erasure records, subject-redacted ``error_message`` texts). Nothing
    #: else: no lookup depends on it. Separate from the tombstone salt because that
    #: one can never rotate; this one can — a rotation stops references written
    #: before it from correlating with later ones, and an old reference can only be
    #: recomputed with the retired salt. >= 32 chars in production (API and worker
    #: refuse to start otherwise).
    log_pseudonym_salt: str = ""
    privacy_data_controller_name: str = "Kamerplanter Operator"
    privacy_data_controller_email: str = "privacy@kamerplanter.example"
    # NFR-011 §4 periods (#1782). Each is read in exactly one place,
    # ``RetentionService``, and applied by the flow or task named on it. The
    # three ``PRIVACY_*`` names they carried until #1782 keep working as
    # aliases; the documented ``RETENTION_*`` name is listed first in each
    # ``AliasChoices`` and wins when both are set. ``ge=1``: a zero period
    # would hard-delete at request time, expire a link or export before it
    # could be used, or anonymise a session's IP the moment it was issued.
    #:
    #: NFR-011 R-01 — a soft-deleted account is hard-deleted this many days after
    #: the erasure request (``PrivacyService.request_erasure`` schedules it,
    #: ``retention.execute_scheduled_erasures`` runs it).
    retention_soft_delete_retention_days: int = Field(
        default=90,
        ge=1,
        le=RETENTION_CEILINGS["retention_soft_delete_retention_days"],
        validation_alias=AliasChoices("retention_soft_delete_retention_days", "privacy_hard_delete_after_days"),
    )
    #: NFR-011 R-01a (#1960) — the hard delete of an erasure request whose other
    #: members of a personal tenant were told only *after* the request was
    #: scheduled (a request from before #1824, or one whose first notice failed)
    #: waits this many days after that notice; ``retention.execute_scheduled_erasures``
    #: sends the notice and applies the wait. A request told at request time is not
    #: delayed by it.
    retention_erasure_member_notice_days: int = Field(
        default=7,
        ge=1,
        le=RETENTION_CEILINGS["retention_erasure_member_notice_days"],
        validation_alias=AliasChoices("retention_erasure_member_notice_days"),
    )
    #: NFR-011 R-01b / REQ-024 AK-52 (#2123, MT-027) — a tenant deletion (its
    #: management, a platform admin, or an organisation orphaned by an account
    #: erasure) is *scheduled* this many days ahead: the tenant is frozen
    #: (``pending_deletion``), its members are told the date so they can export what
    #: is theirs (Art. 20), and the management can cancel until then
    #: (``POST /tenants/{slug}/erasure/cancel``). ``tenant_tasks.resume_tenant_erasures``
    #: erases it afterwards. ``0`` (self-hosted, single household) keeps the
    #: immediate erasure of #1792; the default and the ceiling are the 90 days of an
    #: account's grace (operator decision 2026-10-04).
    retention_tenant_erasure_grace_days: int = Field(
        default=90,
        ge=0,
        le=RETENTION_CEILINGS["retention_tenant_erasure_grace_days"],
        validation_alias=AliasChoices("retention_tenant_erasure_grace_days"),
    )
    #: NFR-011 R-03 — the IP address of a login session is anonymised this many
    #: days after the session was issued (``auth_tasks.anonymize_old_ips``).
    retention_ip_anonymization_days: int = Field(
        default=7,
        ge=1,
        le=RETENTION_CEILINGS["retention_ip_anonymization_days"],
        validation_alias=AliasChoices("retention_ip_anonymization_days"),
    )
    #: NFR-011 R-05 — a built Art. 15 bundle stays downloadable this many hours
    #: after completion (``PrivacyService.process_data_export`` stamps
    #: ``expires_at``, ``retention.expire_data_exports`` deletes the file).
    retention_export_file_retention_hours: int = Field(
        default=72,
        ge=1,
        le=RETENTION_CEILINGS["retention_export_file_retention_hours"],
        validation_alias=AliasChoices("retention_export_file_retention_hours", "privacy_export_retention_hours"),
    )
    #: NFR-011 R-07 — an email-change confirmation link is valid this many hours
    #: (``PrivacyService.request_email_change`` stamps ``expires_at``,
    #: ``retention.expire_email_change_requests`` flips it to ``expired``).
    retention_email_change_retention_hours: int = Field(
        default=24,
        ge=1,
        le=RETENTION_CEILINGS["retention_email_change_retention_hours"],
        validation_alias=AliasChoices("retention_email_change_retention_hours", "privacy_email_change_ttl_hours"),
    )
    #: NFR-011 R-07 / REQ-025 Art. 16 (#1848) — how long the previous address of a
    #: confirmed e-mail change can take the account back through the revert link
    #: mailed to it. ``previous_email`` and the revert token's hash are kept exactly
    #: this long, then cleared by ``retention.expire_email_change_requests``.
    retention_email_change_revert_days: int = Field(
        default=7, ge=1, le=RETENTION_CEILINGS["retention_email_change_revert_days"]
    )
    #: NFR-011 R-02 / §4 ``UNVERIFIED_ACCOUNT_DAYS`` and REQ-023 AK-17 — an account
    #: whose address was never confirmed is erased this many days after
    #: registration (``auth_tasks.cleanup_unverified_accounts``). The task carried
    #: a literal 72 hours until #1772; the spec's 7 days is canonical.
    retention_unverified_account_days: int = Field(
        default=7, ge=1, le=RETENTION_CEILINGS["retention_unverified_account_days"]
    )
    #: NFR-011 R-02 release switch (#2010) — ``False``: the cleanup reaches only
    #: provider-less accounts and merely *counts* the locally registered, never
    #: confirmed accounts it would erase once released (the dry run, logged and
    #: returned as ``local_registrations_pending``). ``True``: those are erased too.
    #: Operator decision 2026-10-03: nothing real is deleted before the operator has
    #: seen that count; the value is read by ``RetentionService.unverified_local_reap_enabled``.
    retention_unverified_local_reap_enabled: bool = False
    #: NFR-011 R-06 / §4 ``ERASURE_AUDIT_RETENTION_YEARS`` — a completed erasure
    #: request (pseudonymised at erasure) is kept this many years as the
    #: Art. 5(2) accountability proof, then hard-deleted by
    #: ``retention.purge_expired_erasure_records`` (#1772). The default and the
    #: ceiling are the spec's 3 years (Q-R12, §195 BGB; the code default was 1
    #: until #1946); an operator may shorten it, never lengthen it.
    retention_erasure_audit_retention_years: int = Field(
        default=3, ge=1, le=RETENTION_CEILINGS["retention_erasure_audit_retention_years"]
    )
    #: NFR-011 R-04 / §4 ``CONSENT_RETENTION_YEARS`` (#1800) — a consent record is
    #: hard-deleted this many years after it was revoked
    #: (``retention.purge_expired_consent_records``). Pseudonymised at account
    #: erasure instead of deleted immediately when the period has not run out yet
    #: (REQ-025 §3.1.3 rule 3); the clock keeps counting from ``revoked_at``.
    retention_consent_retention_years: int = Field(
        default=3, ge=1, le=RETENTION_CEILINGS["retention_consent_retention_years"]
    )
    #: NFR-011 R-04a (#1800) — the IP address on a consent record is anonymised this
    #: many days after it was recorded (``retention.anonymize_consent_ips``), the R-03
    #: analogue for ``consent_records`` instead of ``refresh_tokens``. Reset to
    #: unanonymised whenever the purpose is granted again (a fresh IP is recorded).
    retention_consent_ip_anonymization_days: int = Field(
        default=7, ge=1, le=RETENTION_CEILINGS["retention_consent_ip_anonymization_days"]
    )
    #: NFR-011 R-12 / §4 ``INVITATION_RETENTION_DAYS`` (#1800) — an expired invitation
    #: is hard-deleted this many days after its ``expires_at``
    #: (``tenant_tasks.cleanup_expired_invitations``, which already flips it to
    #: ``expired`` at expiry).
    retention_invitation_retention_days: int = Field(
        default=30, ge=1, le=RETENTION_CEILINGS["retention_invitation_retention_days"]
    )
    #: NFR-011 R-16 / §4 ``HARVEST_DATA_MIN_RETENTION_YEARS`` (#1789) — harvest
    #: documentation a tenant deletion kept (pseudonymised) is hard-deleted this many
    #: years after ``harvest_date`` (``retention.purge_expired_legal_retention_rows``).
    #: The floor is the legal minimum (CanG): it cannot be configured below it.
    retention_harvest_data_min_retention_years: int = Field(default=5, ge=5)
    #: NFR-011 R-17 / §4 ``TREATMENT_MIN_RETENTION_YEARS`` (#1789) — the same for
    #: treatment applications, counted from ``applied_at``; floor PflSchG §11.
    retention_treatment_min_retention_years: int = Field(default=3, ge=3)
    #: NFR-011 R-18 / §4 ``INSPECTION_MIN_RETENTION_YEARS`` (#1789) — the same for
    #: inspections, counted from ``inspected_at``; floor PflSchG §11.
    retention_inspection_min_retention_years: int = Field(default=3, ge=3)
    #: NFR-011 R-25 / REQ-053 GP-NFR-055 (SR-005) — a care event keeps its person fields, free texts and
    #: photos this many years after ``performed_at`` (the crop-rotation look-back, GP-FR-103); then
    #: ``retention.anonymize_expired_care_events`` anonymises them. Floor and ceiling are both five (SR-005). For
    #: ``pest_control`` / ``ipm`` the longer of this and ``retention_treatment_min_retention_years`` (PflSchG §11)
    #: applies.
    retention_care_event_retention_years: int = Field(
        default=5,
        ge=CARE_EVENT_MIN_RETENTION_YEARS,
        le=RETENTION_CEILINGS["retention_care_event_retention_years"],
    )
    #: NFR-011 R-26 / REQ-053 GP-NFR-055 (SR-011) — a ``garden_plan_audit`` row is hard-deleted this many
    #: days after ``at`` (``retention.purge_expired_garden_plan_audit``).
    retention_garden_plan_audit_retention_days: int = Field(
        default=365, ge=1, le=RETENTION_CEILINGS["retention_garden_plan_audit_retention_days"]
    )
    #: NFR-011 R-48 (#3426) — a notification that was read is hard-deleted this many days after ``read_at``
    #: (``retention.purge_notifications``); the reminder of an open task or a living plant stays.
    retention_notification_read_days: int = Field(
        default=90, ge=NOTIFICATION_MIN_RETENTION_DAYS, le=RETENTION_CEILINGS["retention_notification_read_days"]
    )
    #: NFR-011 R-48 (#3426) — the same for a notification nobody read, counted from ``created_at``.
    retention_notification_unread_days: int = Field(
        default=180, ge=NOTIFICATION_MIN_RETENTION_DAYS, le=RETENTION_CEILINGS["retention_notification_unread_days"]
    )

    #: NFR-011 R-66 / REQ-055 PS-UX-016 — how many days, today included, the looks at a plant profile are kept by day;
    #: ``retention.fold_profile_views`` adds older days to one sum.
    retention_profile_view_days: int = Field(default=30, ge=1, le=RETENTION_CEILINGS["retention_profile_view_days"])

    #: REQ-053 GP-FR-105 / WP 8.2 — the daily ``care_events.consistency`` job closes the gaps of the last this many
    #: days (a technical window, not an agronomic value). A gap older than the window is not repaired by the job.
    care_events_consistency_window_days: int = Field(default=7, ge=1, le=365)

    # REQ-030 Notifications
    vapid_private_key: str = ""
    vapid_public_key: str = ""
    vapid_contact_email: str = ""
    # SEC-001 — optional operator allowlist for Web Push endpoints (SSRF hardening).
    # Comma-separated host suffixes (e.g. "fcm.googleapis.com,updates.push.services.mozilla.com").
    # Empty (default) → fall back to https + private-IP rejection so self-hosted push works.
    pwa_push_endpoint_allowed_hosts: str = ""
    notification_quiet_hours_default: str = "22:00-07:00"
    notification_batch_window_minutes: int = 30
    notification_escalation_days: str = "2,4,7"

    # NFR-013 Object storage (§4.1) — defaults target the local-fs backend.
    #: A ``Literal`` since #1887: an unknown backend stopped at first use only; now at start.
    storage_backend: Literal["local-fs", "s3"] = "local-fs"
    storage_max_file_size_mb: int = 25
    #: #2254 — byte budget shared by concurrent multipart bodies in one process.
    #: Starlette spools every file part above 1 MiB into ``/tmp`` before the route
    #: runs; the chart mounts a memory-backed ``/tmp`` of 64 MiB, so the default
    #: holds two bodies at the default ceiling (25 + 1 MiB each) with room left.
    #: Keep it below the backend's ``/tmp`` size when you raise either value.
    #: Counted in bytes actually received, not in announced lengths.
    upload_spool_budget_mb: int = Field(default=52, ge=1)
    #: #2254 — how long an upload waits for spool budget before it gets ``503``.
    upload_spool_wait_seconds: int = Field(default=30, ge=0)

    @field_validator("upload_spool_budget_mb")
    @classmethod
    def _spool_budget_holds_one_full_upload(cls, value: int, info: ValidationInfo) -> int:
        """Refuse a budget below one full-size multipart body at load (#2254).

        A smaller budget could never admit an upload of the configured maximum:
        every such upload would wait and end in ``503``. Field validator (not a
        model validator) so the error echoes only this number, never the
        environment.
        """
        max_file_mb = info.data.get("storage_max_file_size_mb")
        if isinstance(max_file_mb, int) and value < max_file_mb + 1:
            msg = (
                f"UPLOAD_SPOOL_BUDGET_MB ({value}) must be at least STORAGE_MAX_FILE_SIZE_MB + 1 "
                f"({max_file_mb + 1}): one full-size upload plus its multipart framing"
            )
            raise ValueError(msg)
        return value

    storage_presign_ttl_seconds: int = 900
    storage_virus_scan_enabled: bool = False
    storage_virus_scan_endpoint: str = ""
    # NFR-013 §5.1 step 1 — per-tenant attachment quota (0 = unlimited).
    storage_tenant_quota_mb: int = 2048
    # NFR-013 §5.1 step 7 — strip image EXIF/GPS on upload by default.
    storage_strip_exif: bool = True
    # #1393 — how long a task photo may sit unreferenced before the orphan sweep
    # **deletes** it. ``0`` disables the sweep, and that is the shipped default.
    #
    # Off by default deliberately, not by oversight. Four review rounds on #1424 each
    # found a way this job destroyed a photo something still referenced, every one of
    # them a ``photo_refs`` spelling the resolver did not know — most sharply
    # ``/attachments/{ulid}/thumbnails/{size}``, which the product builds itself. The
    # sweep now protects any photo whose key is *mentioned* by any reference, which
    # closes the class rather than a fourth instance of it; but a background job that
    # deletes data, over a reference history spanning every client version and a
    # manual migration, does not earn its first release switched on.
    #
    # Nothing else in #1393 depends on it: the delete route, the task-deletion
    # cleanup and the staged/persisted split all work with the sweep off. What an
    # installation keeps without it is the leak itself — abandoned uploads counting
    # against ``STORAGE_TENANT_QUOTA_MB`` — which is where it already was.
    #
    # Switching it on: any positive number of hours. Every upload is briefly an
    # orphan by design (the attachment row is written before the form that will
    # reference it is submitted), so a value is a wide margin over the longest
    # plausible form-filling session, never a tuning knob — 48 was the figure this
    # change was built and tested around.
    storage_task_photo_orphan_hours: int = 0
    # REQ-053 GP-FR-051 — how long a bed photo (category ``location``) may sit unreferenced before its nightly sweep
    # **deletes** it. ``0`` disables the sweep; 48 ships, ON, unlike the task-photo sweep above. The upload and the
    # link to the bed are two requests of one client flow (``POST /attachments`` then
    # ``POST /locations/{key}/photos``), so a never-linked upload is minutes old at most when it is legitimate, and
    # a bed photo is only ever referenced by the bed's ``photo_refs`` / ``cover_photo_ref`` under its attachment
    # id. The same task catches a photo whose post-commit discard failed (``LocationPhotoService`` only logs it).
    storage_location_photo_orphan_hours: int = Field(default=48, ge=0)
    # #2715 item 1 — the same two-step gap for the background picture of a garden plan (category
    # ``garden_plan_underlay``): uploaded through ``POST /attachments``, then named by
    # ``PUT /sites/{key}/plan/underlay``.
    # A refused or never-sent PUT leaves the upload unreferenced, counted against the quota, holding an aerial photo.
    # Its only carrier is ``sites.plan.underlay.attachment_key`` (written by one service, under the attachment id), so
    # the location sweep's reasoning holds: ON by default with a 48 h floor, ``0`` disables.
    storage_garden_plan_underlay_orphan_hours: int = Field(default=48, ge=0)
    # #1834 — periodic reconciliation of the object store against the attachment
    # catalogue: objects under ``t/{tenant}/`` that no record holds any more.
    #
    # **Report-only unless ``STORAGE_RECONCILE_DELETE_ENABLED`` is true, and false is
    # the shipped default** (operator decision, Datenschutzplan): the first release
    # counts what it would delete and deletes nothing, so the operator reads a run's
    # report before arming a job that removes bytes. Flip it only after a report
    # shows ``eligible`` objects that match expectations.
    storage_reconcile_delete_enabled: bool = False
    # An upload writes the object *before* its record (``AttachmentService.upload``
    # step 8 then 9), so a young unheld object is legitimate in flight. The longest
    # plausible window is one request (<= ``STORAGE_MAX_FILE_SIZE_MB`` through virus
    # scan and EXIF strip) plus the thumbnail task's three retries at 60 s: minutes.
    # ``ge=1`` enforces an hour as the floor — never a tuning knob. 24 h ships.
    storage_reconcile_min_age_hours: int = Field(default=24, ge=1)
    # Objects examined per run; the listing resumes where the last run stopped, so a
    # bucket larger than this is covered over several nights.
    storage_reconcile_max_objects_per_run: int = Field(default=200_000, ge=1000)
    # The brake: a page (>= 20 objects) in which more than this share of the objects is
    # unheld is never deleted from. A wrong database over a bucket, a restore older than
    # the store, or two installations on one bucket make *every* object look unheld
    # without any query failing; this is what stops the first armed run there.
    storage_reconcile_max_orphan_fraction: float = Field(default=0.5, gt=0, le=1)
    # REQ-034 §3 (SR-004) — max gallery photos per plant instance (0 = unlimited).
    storage_max_photos_per_instance: int = 50
    # REQ-034 §4.3 (SR-005a) — per-tenant cap on open ``pending_review``
    # user-contributed DINOv2 reference embeddings (index-poisoning guard).
    reference_contribution_pending_limit: int = 100
    # SEC-002 (issue #447) — per-user daily cap on interactive reference
    # contributions (``POST /identification/reference``). Guards the global
    # reference index against a single account poisoning/flooding it. ``0``
    # disables the limit. Local (self-hosted) path → fails open on a Redis outage.
    reference_contribution_rate_limit_per_user_day: int = 20
    # NFR-013 §5.2 — global MIME whitelist (CSV string). Per-category overrides
    # are read from ``storage_allowed_mime_types_<category>`` (empty = default).
    # #2139: no HEIC/HEIF — the EXIF strip cannot re-encode them, so they were
    # stored with their GPS block; the app's clients convert to JPEG first.
    storage_allowed_mime_types: str = "image/jpeg,image/png,image/webp,application/pdf,text/csv,application/zip"
    storage_allowed_mime_types_diary: str = ""
    storage_allowed_mime_types_ipm: str = ""
    storage_allowed_mime_types_harvest: str = ""
    storage_allowed_mime_types_post_harvest: str = ""
    storage_allowed_mime_types_plant: str = ""
    storage_allowed_mime_types_pest_reference: str = ""
    storage_allowed_mime_types_garden_plan_underlay: str = ""
    storage_allowed_mime_types_location: str = ""
    storage_allowed_mime_types_id_recognition: str = ""
    storage_allowed_mime_types_task: str = ""
    storage_allowed_mime_types_import: str = "text/csv,application/zip"
    storage_allowed_mime_types_export: str = "application/pdf,text/csv,application/zip"
    storage_allowed_mime_types_tenant_export: str = "application/pdf,text/csv,application/zip"
    # local-fs backend
    storage_local_fs_root: str = "/data/attachments"
    # Refuse to save where no volume is mounted. The production image sets it: there
    # the files would be lost with the container (#3522).
    storage_local_fs_require_mount: bool = False
    storage_local_fs_public_base_url: str = ""
    # Signing secret for local-fs token URLs; falls back to jwt_secret_key /
    # fernet_key when left empty (resolved at adapter construction).
    storage_localfs_signing_secret: str = ""
    # s3 backend
    storage_s3_endpoint_url: str = ""
    storage_s3_region: str = ""
    storage_s3_bucket: str = ""
    storage_s3_access_key_id: str = ""
    storage_s3_secret_access_key: str = ""
    storage_s3_use_path_style: bool = False
    storage_s3_kms_key_id: str = ""
    storage_s3_force_tls: bool = True
    # SSRF guard for the admin "test connection" probe (SEC-002, NFR-013).
    # Link-local / cloud-metadata ranges (169.254.0.0/16, fd00:ec2::254) are
    # ALWAYS blocked. Private / loopback S3 endpoints (e.g. an in-cluster MinIO
    # at http://minio.default.svc or http://localhost:9000) are legitimate but
    # are only probed when this opt-in is enabled by the operator.
    storage_s3_allow_private_endpoint: bool = False

    model_config = {"env_prefix": "", "case_sensitive": False, "env_nested_delimiter": "__"}

    def resolve_build_revision(self) -> str:
        """Resolve the git SHA the running build was made from (#1210).

        The resolution is deliberately trivial, and each part of it is a decision:

        * **Verbatim when set and shaped like a revision.** The value exists to be
          compared against the image's ``org.opencontainers.image.revision``
          annotation and against ``git log``. Truncating, case-folding or deriving
          anything here would defeat the one question it answers — "is the build I
          am looking at the commit I think it is?".
        * **``"unknown"`` when absent.** An unset ``BUILD_REVISION`` and the empty
          ``ENV BUILD_REVISION=""`` that an unbaked image carries are the same
          situation and must not be told apart. Never substituted with
          ``app_version``: a plausible-looking wrong answer is worse than no
          answer, because it is the answer an operator would act on.
        * **``"unknown"`` when malformed** (SEC-002). Only ``[0-9a-f]{7,40}``
          leaves this method. Surrounding whitespace is stripped first, because a
          Helm- or shell-rendered value arrives padded and the SHA inside it is
          recoverable *exactly* — reporting "unknown" for a correctly stamped build
          because YAML added a newline would destroy information, not protect it.
          Anything the strip does not rescue is not a revision and is not reported
          as one.

        **What this field is evidence of — and what it is not** (SEC-007). It is an
        **operational** signal answering "did my fix arrive?". It is **not an
        integrity attestation**. ``Settings`` runs with ``env_prefix: ""``, so any
        ``BUILD_REVISION`` present in the environment overrides whatever the image
        baked in; a compromised or hand-edited deployment can therefore report a
        benign SHA while running something else. The authoritative proof of what an
        image contains is ``gh attestation verify`` against the image digest read
        from ``.status.containerStatuses[].imageID`` — the same distinction
        ``.github/workflows/docker-publish.yml`` draws for build provenance. Never
        cite this field as a compliance record.

        Returns:
            The full git SHA as baked into the image, or :data:`UNKNOWN_BUILD_REVISION`.
        """
        candidate = self.build_revision.strip()
        # ``fullmatch``, not ``match``: Python's ``$`` also matches before a
        # trailing newline, so ``match`` would admit ``"<sha>\n"`` if the strip
        # above were ever removed. Two guards, because only one of them is visible
        # in the pattern text.
        return candidate if _BUILD_REVISION_SHAPE.fullmatch(candidate) else UNKNOWN_BUILD_REVISION

    def allowed_mime_types_for_category(self, category: str) -> list[str]:
        """Resolve the allowed-MIME whitelist for an attachment category (NFR-013 §5.2).

        Resolution order:
          1. An explicit ``storage_allowed_mime_types_<category>`` override, if set.
          2. For photo categories without an override, an image-only subset of
             the global whitelist (``image/jpeg,png,webp``).
          3. The global ``storage_allowed_mime_types`` list.
        """
        global_types = _split_csv(self.storage_allowed_mime_types)

        override = _split_csv(getattr(self, f"storage_allowed_mime_types_{category}", ""))
        if override:
            return override

        if category in _PHOTO_CATEGORIES:
            image_types = [m for m in global_types if m in _PHOTO_MIME_TYPES]
            return image_types or global_types

        return global_types


# Categories that semantically only accept images (NFR-013 §5.2). Without an
# explicit override these fall back to the image-only subset of the whitelist.
_PHOTO_CATEGORIES: frozenset[str] = frozenset(
    {
        "diary",
        "ipm",
        "harvest",
        "post_harvest",
        "plant",
        "pest_reference",
        "id_recognition",
        "task",
        "garden_plan_underlay",
        "location",
    }
)
# #2139 — only the types the EXIF strip can re-encode (``exif_stripper``).
_PHOTO_MIME_TYPES: frozenset[str] = frozenset({"image/jpeg", "image/png", "image/webp"})


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


class SettingsError(RuntimeError):
    """The environment does not configure a valid ``Settings`` — named by field, never by value (#1832)."""


def load_settings() -> Settings:
    """Build ``Settings`` from the environment, or fail without echoing any value (#1832).

    A pydantic ``ValidationError`` renders ``input_value=`` — the raw value of
    the offending variable, which may be a password or a key — and it surfaces
    before any log redaction can run: ``settings`` is built while ``app.main``
    and ``app.tasks`` are still being imported, so the interpreter prints the
    uncaught error to stderr. The replacement names each failing variable and
    pydantic's reason only, and is raised outside the ``except`` block so the
    original is not even its context.
    """
    try:
        return Settings()
    except ValidationError as exc:
        problems = [
            f"{'.'.join(str(part) for part in error['loc']).upper() or '<settings>'}: {error['msg']} [{error['type']}]"
            for error in exc.errors(include_url=False, include_input=False, include_context=False)
        ]
    # Raised outside the ``except`` block: ``from None`` would only *suppress*
    # the context — ``__context__`` would still hold the ValidationError with
    # its ``input_value`` for any renderer that ignores the flag (#1877 review).
    raise SettingsError(
        f"{len(problems)} invalid setting(s) in the environment (values withheld):\n  " + "\n  ".join(problems)
    )


# NFR-011 §4 — (deprecated ``PRIVACY_*`` name, documented ``RETENTION_*`` name). The
# first one still works as an alias; the second one wins when both are set.
_DEPRECATED_RETENTION_ALIASES: tuple[tuple[str, str], ...] = (
    ("PRIVACY_HARD_DELETE_AFTER_DAYS", "RETENTION_SOFT_DELETE_RETENTION_DAYS"),
    ("PRIVACY_EXPORT_RETENTION_HOURS", "RETENTION_EXPORT_FILE_RETENTION_HOURS"),
    ("PRIVACY_EMAIL_CHANGE_TTL_HOURS", "RETENTION_EMAIL_CHANGE_RETENTION_HOURS"),
)


def report_retention_alias_use(environ: Mapping[str, str] | None = None) -> list[tuple[str, str, bool]]:
    """Log which deprecated retention names the environment still sets (#1806 GDPR-008).

    A ``PRIVACY_*`` name keeps working, but an operator who set both it and the
    ``RETENTION_*`` name was silently overruled: the ``RETENTION_*`` value wins.
    A deprecated name alone gets a warning; both names set to *different* values
    get an error-level line, because the effective period is not the one the
    operator's older variable says. Only names are logged, never values (the same
    rule as :func:`load_settings`); the comparison is made in memory.

    Returns ``(deprecated, canonical, conflicting)`` for each deprecated name set.
    """
    import structlog  # noqa: PLC0415 — keeps the settings module importable without logging configured

    env = {key.upper(): value for key, value in (os.environ if environ is None else environ).items()}
    found: list[tuple[str, str, bool]] = []
    log = structlog.get_logger("app.config.settings")
    for deprecated, canonical in _DEPRECATED_RETENTION_ALIASES:
        if deprecated not in env:
            continue
        conflicting = canonical in env and env[canonical].strip() != env[deprecated].strip()
        found.append((deprecated, canonical, conflicting))
        if conflicting:
            log.error(
                "retention_setting_conflict",
                deprecated=deprecated,
                canonical=canonical,
                effective=canonical,
                hint="both names are set to different values; the canonical name wins, remove the deprecated one",
            )
        else:
            log.warning("retention_setting_deprecated_name", deprecated=deprecated, canonical=canonical)
    return found


def app_base_url_is_absolute_http(value: str) -> bool:
    """Whether ``value`` is an absolute ``http://`` or ``https://`` URL with a host."""
    parts = urlsplit(value.strip())
    return parts.scheme.lower() in {"http", "https"} and bool(parts.hostname)


def report_app_base_url_shape(value: str | None = None) -> bool:
    """Warn - never fail - when ``APP_BASE_URL`` is not an absolute ``http(s)://host`` URL (#2226 re-review I3).

    The value bases every link the server hands out: QR codes, the OAuth callback,
    the iCal subscription URL. A start that fails over it would take the whole
    backend down for a link-shape problem (the precedent: an unresolvable
    ``HA_URL`` crashed the start), so the start goes on and the operator gets a
    structured warning naming the variable, never its value. The iCal URL builder
    adds a missing scheme itself (``tenant_router.public_base_url``).

    Returns whether the value is well-formed.
    """
    import structlog  # noqa: PLC0415 — keeps the settings module importable without logging configured

    configured = settings.app_base_url if value is None else value
    if app_base_url_is_absolute_http(configured):
        return True
    structlog.get_logger("app.config.settings").warning(
        "app_base_url_not_absolute_http",
        variable="APP_BASE_URL",
        hint="set it to the public http:// or https:// address with a host; issued links may be broken",
    )
    return False


settings = load_settings()
report_retention_alias_use()
report_app_base_url_shape()
