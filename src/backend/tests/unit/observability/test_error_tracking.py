"""Tests for the shared error-tracking wiring (#777).

These run against the *backend's* copy of the module. The copies in the two
microservices are byte-identical and a drift guard enforces that, so testing one
tests all three — that is the whole point of the sync pattern.

The two properties worth protecting are the optionality contract (no DSN => the
SDK is never touched) and the scrubbing rules (no credential or personal datum
leaves the process). Both are the kind of thing that only ever fails silently,
which is exactly why they are asserted rather than trusted.
"""

from __future__ import annotations

import logging
import sys
import types

import pytest

from app.observability.error_tracking import (
    ENVIRONMENTS,
    init_error_tracking,
    resolve_release,
    scrub_breadcrumb,
    scrub_event,
)


class _FakeSentry(types.ModuleType):
    """Stand-in for ``sentry_sdk`` that records what it was configured with."""

    def __init__(self, known_options: tuple[str, ...] = ("send_default_pii", "include_local_variables")) -> None:
        super().__init__("sentry_sdk")
        # ``sentry_sdk.consts.DEFAULT_OPTIONS`` is where the module asks which
        # init options the installed SDK accepts (2.x vs 3.x).
        self.consts = types.SimpleNamespace(DEFAULT_OPTIONS=dict.fromkeys(known_options))
        self.init_kwargs: dict | None = None
        self.tags: dict[str, str] = {}
        #: What the fake client reports as resolved ``data_collection``; ``None``
        #: echoes what ``init`` was given (an SDK that applied the request).
        self.resolved_data_collection: dict | None = None
        self.closed = False
        self.unbound = False

    def init(self, **kwargs) -> None:
        self.init_kwargs = kwargs

    def get_client(self) -> types.SimpleNamespace:
        resolved = self.resolved_data_collection
        if resolved is None:
            resolved = (self.init_kwargs or {}).get("data_collection")
        return types.SimpleNamespace(options={"data_collection": resolved}, close=self._close)

    def _close(self) -> None:
        self.closed = True

    def get_global_scope(self) -> types.SimpleNamespace:
        return types.SimpleNamespace(set_client=self._set_client)

    def _set_client(self, client: object) -> None:
        self.unbound = client is None

    def set_tag(self, key: str, value: str) -> None:
        self.tags[key] = value


@pytest.fixture
def fake_sentry(monkeypatch: pytest.MonkeyPatch) -> _FakeSentry:
    module = _FakeSentry()
    monkeypatch.setitem(sys.modules, "sentry_sdk", module)
    return module


# ── Optionality contract ──────────────────────────────────────────────────


def test_no_dsn_means_the_sdk_is_never_touched(monkeypatch: pytest.MonkeyPatch, fake_sentry: _FakeSentry) -> None:
    monkeypatch.delenv("SENTRY_DSN", raising=False)

    assert init_error_tracking(component="backend", release="x@1", redact_text=None) is False
    assert fake_sentry.init_kwargs is None


def test_blank_dsn_is_treated_as_absent(monkeypatch: pytest.MonkeyPatch, fake_sentry: _FakeSentry) -> None:
    # A Helm value or compose default of "" arrives as whitespace, not as unset.
    monkeypatch.setenv("SENTRY_DSN", "   ")

    assert init_error_tracking(component="backend", release="x@1", redact_text=None) is False
    assert fake_sentry.init_kwargs is None


def test_dsn_enables_the_sdk_with_the_mandated_settings(
    monkeypatch: pytest.MonkeyPatch, fake_sentry: _FakeSentry
) -> None:
    monkeypatch.setenv("SENTRY_DSN", "https://key@tracker.example/1")
    monkeypatch.setenv("SENTRY_ENVIRONMENT", "staging")

    assert init_error_tracking(component="backend", release="kamerplanter-backend@1.0.0", redact_text=None) is True

    kwargs = fake_sentry.init_kwargs
    assert kwargs is not None
    assert kwargs["dsn"] == "https://key@tracker.example/1"
    assert kwargs["environment"] == "staging"
    assert kwargs["release"] == "kamerplanter-backend@1.0.0"
    # The three non-negotiables of the integration contract.
    assert kwargs["send_default_pii"] is False
    assert kwargs["before_send"] is scrub_event
    # #1880: a frame local's name does not say what it holds — locals stay home.
    assert kwargs["include_local_variables"] is False
    assert kwargs["before_breadcrumb"] is scrub_breadcrumb
    assert "data_collection" not in kwargs
    # 2.x enables the logging integration itself; nothing is passed.
    assert "integrations" not in kwargs
    assert fake_sentry.tags["component"] == "backend"


class _FakeLoggingIntegration:
    def __init__(self, **kwargs: object) -> None:
        self.kwargs = kwargs


def _install_fake_sdk3(monkeypatch: pytest.MonkeyPatch) -> _FakeSentry:
    module = _FakeSentry(known_options=("data_collection",))
    monkeypatch.setitem(sys.modules, "sentry_sdk", module)
    integrations = types.ModuleType("sentry_sdk.integrations")
    logging_integration = types.ModuleType("sentry_sdk.integrations.logging")
    logging_integration.LoggingIntegration = _FakeLoggingIntegration  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sentry_sdk.integrations", integrations)
    monkeypatch.setitem(sys.modules, "sentry_sdk.integrations.logging", logging_integration)
    monkeypatch.setenv("SENTRY_DSN", "https://key@tracker.example/1")
    return module


def test_an_sdk_without_send_default_pii_gets_data_collection_with_everything_personal_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """sentry-sdk 3 rejects ``send_default_pii``/``include_local_variables``; its own defaults collect more."""
    module = _install_fake_sdk3(monkeypatch)

    assert init_error_tracking(component="backend", release="x@1", redact_text=None) is True

    kwargs = module.init_kwargs
    assert kwargs is not None
    assert "send_default_pii" not in kwargs
    assert "include_local_variables" not in kwargs
    collection = kwargs["data_collection"]
    assert collection["user_info"] is False
    assert collection["http_bodies"] == []
    assert collection["cookies"] == {"mode": "off"}
    assert collection["stack_frame_variables"] is False
    assert collection["database_query_data"] is False
    assert collection["queues"] is False
    for payload in ("graphql", "gen_ai", "mcp"):
        assert not any(collection[payload].values()), payload
    # An allow-list without terms keeps the parameter names and withholds every value.
    assert collection["url_query_params"] == {"mode": "allowlist", "terms": []}
    assert kwargs["before_send"] is scrub_event
    assert kwargs["before_breadcrumb"] is scrub_breadcrumb
    # 3.0 no longer enables the logging integration, and its event_level default
    # is None: ERROR records become events again, nothing leaves as a Sentry log.
    (integration,) = kwargs["integrations"]
    assert integration.kwargs == {"level": None, "event_level": logging.ERROR, "breadcrumb_level": logging.INFO}
    assert module.closed is False
    assert module.tags["component"] == "backend"


@pytest.mark.parametrize(
    "drift",
    [
        {"user_info": True},
        {"http_bodies": ["incoming_request"]},
        {"stack_frame_variables": True},
        {"cookies": {"mode": "denylist", "terms": []}},
        {"database_query_data": True},
    ],
    ids=["user_info", "http_bodies", "stack_frame_variables", "cookies", "database_query_data"],
)
def test_an_sdk_that_did_not_apply_data_collection_is_switched_off(
    monkeypatch: pytest.MonkeyPatch, drift: dict
) -> None:
    """Fail closed: a 3.x that resolves another collection than requested must not stay enabled."""
    module = _install_fake_sdk3(monkeypatch)
    module.resolved_data_collection = {
        "user_info": False,
        "http_bodies": [],
        "stack_frame_variables": False,
        "cookies": {"mode": "off"},
        "database_query_data": False,
        **drift,
    }

    assert init_error_tracking(component="backend", release="x@1", redact_text=None) is False

    assert module.closed is True
    assert module.unbound is True
    assert "component" not in module.tags


def test_a_full_breadcrumb_url_loses_query_values_and_fragment() -> None:
    """OpenTelemetry-style keys: the whole URL under ``url.full``, its parts under ``url.query``/``url.fragment``."""
    crumb = {
        "type": "http",
        "data": {
            "url.full": "https://api.example/data/2.5/weather?lat=52.52&appid=s3cr3tvalue#frag",
            "url.query": "lat=52.52&appid=s3cr3tvalue",
            "url.fragment": "frag",
        },
    }

    data = scrub_breadcrumb(crumb)["data"]

    assert data["url.full"] == "https://api.example/data/2.5/weather?lat=[redacted]&appid=[redacted]"
    assert data["url.query"] == "[redacted]"
    assert data["url.fragment"] == "[redacted]"


def test_an_httpx_breadcrumb_of_sentry_sdk_3_loses_query_values_and_fragment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """sentry-sdk 3's httpx integration puts the full URL, query and fragment included, under ``url``."""
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    init_error_tracking(component="backend", release="x@1", redact_text=None)  # no text redactor registered
    crumb = {
        "type": "http",
        "category": "httpx",
        "data": {"url": "https://h/p?appid=1#f", "http.method": "GET", "http.query": "appid=1", "http.fragment": "f"},
    }

    data = scrub_breadcrumb(crumb)["data"]

    assert data["url"] == "https://h/p?appid=[redacted]"
    assert data["http.query"] == "[redacted]"
    assert data["http.fragment"] == "[redacted]"
    assert data["http.method"] == "GET"


def test_names_of_the_former_sdk_denylist_are_withheld() -> None:
    """sentry-sdk 3 dropped the EventScrubber; its denylist lives on in the name rules, ``author`` survives."""
    event = {"extra": {"ip_address": "1.2.3.4", "private_key": "x", "author": "keep", "sid": "s", "auth": "a"}}

    extra = scrub_event(event)["extra"]

    assert extra["ip_address"] == "[redacted]"
    assert extra["private_key"] == "[redacted]"
    assert extra["sid"] == "[redacted]"
    assert extra["auth"] == "[redacted]"
    assert extra["author"] == "keep"


def test_the_request_environment_never_leaves_the_process() -> None:
    """``request.env`` carries REMOTE_ADDR, the full client address."""
    event = {"request": {"url": "https://app/x", "env": {"REMOTE_ADDR": "203.0.113.9", "SERVER_NAME": "app"}}}

    assert "env" not in scrub_event(event)["request"]


def test_unknown_environment_still_initialises(monkeypatch: pytest.MonkeyPatch, fake_sentry: _FakeSentry) -> None:
    monkeypatch.setenv("SENTRY_DSN", "https://key@tracker.example/1")
    monkeypatch.setenv("SENTRY_ENVIRONMENT", "producton")

    assert init_error_tracking(component="backend", release="x@1", redact_text=None) is True
    # Passed through, not corrected: a stray value is visible in the tracker's
    # environment list, whereas a refusal looks like a healthy quiet service.
    assert fake_sentry.init_kwargs is not None
    assert fake_sentry.init_kwargs["environment"] == "producton"
    assert "producton" not in ENVIRONMENTS


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1.0", 1.0), ("0.25", 0.25), ("0", 0.0), ("not-a-number", 1.0), ("2.5", 1.0), ("-1", 1.0)],
)
def test_sample_rate_falls_back_to_full_capture_on_nonsense(
    monkeypatch: pytest.MonkeyPatch, fake_sentry: _FakeSentry, raw: str, expected: float
) -> None:
    monkeypatch.setenv("SENTRY_DSN", "https://key@tracker.example/1")
    monkeypatch.setenv("SENTRY_SAMPLE_RATE", raw)

    init_error_tracking(component="backend", release="x@1", redact_text=None)

    assert fake_sentry.init_kwargs is not None
    assert fake_sentry.init_kwargs["sample_rate"] == expected


def test_release_prefers_the_deployment_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTRY_RELEASE", "sha-abc123")
    assert resolve_release("kamerplanter-backend", "1.0.0") == "sha-abc123"


def test_release_falls_back_to_component_and_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SENTRY_RELEASE", raising=False)
    assert resolve_release("kamerplanter-backend", "1.0.0") == "kamerplanter-backend@1.0.0"


# ── Scrubbing ─────────────────────────────────────────────────────────────


def test_request_body_and_cookies_never_leave_the_process() -> None:
    event = {
        "transaction": "/api/v1/auth/login",
        "transaction_info": {"source": "route"},
        "request": {
            "url": "https://kp.example/api/v1/auth/login",
            "data": {"email": "grower@example.org", "password": "hunter2"},
            "cookies": {"refresh_token": "eyJ..."},
        },
    }

    scrubbed = scrub_event(event)

    assert "data" not in scrubbed["request"]
    assert "cookies" not in scrubbed["request"]
    # The route survives: it is the most valuable grouping signal there is.
    assert scrubbed["request"]["url"] == "https://kp.example/api/v1/auth/login"


def test_headers_are_allow_listed_not_deny_listed() -> None:
    event = {
        "request": {
            "headers": {
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0",
                "Authorization": "Bearer eyJhbGciOi...",
                "Cookie": "session=abc",
                "X-Some-Future-Proxy-Header": "whatever it carries",
            }
        }
    }

    headers = scrub_event(event)["request"]["headers"]

    assert set(headers) == {"Content-Type", "User-Agent"}
    # The point of the allow-list: a header nobody thought about is withheld by
    # default rather than leaking until someone remembers to blocklist it.
    assert "X-Some-Future-Proxy-Header" not in headers


def test_every_query_string_value_is_withheld_names_stay() -> None:
    # #1880 review SEC-002: a search term (knowledge-service ``q=``) or a
    # coordinate is as personal as a token, and has no name that says so.
    event = {"request": {"query_string": "page=2&api_key=s3cr3t&q=ficus&session_id=abc&flag"}}

    query = scrub_event(event)["request"]["query_string"]

    assert query == "page=[redacted]&api_key=[redacted]&q=[redacted]&session_id=[redacted]&flag"


def test_breadcrumb_raw_query_and_fragment_are_withheld() -> None:
    """#1880 review SEC-001: the httpx/stdlib integrations store the raw query under ``http.query``."""
    crumb = {
        "category": "httpx",
        "data": {"url": "https://api.example.org/v1", "http.query": "appid=SECRET&lat=52.5", "http.fragment": "t=x"},
    }

    data = scrub_breadcrumb(crumb)["data"]

    assert data == {"url": "https://api.example.org/v1", "http.query": "[redacted]", "http.fragment": "[redacted]"}


_SDK_USER = {
    "id": "users/42",
    "tenant": "acme",
    "email": "grower@example.org",
    "username": "grower",
    "ip_address": "203.0.113.7",
}


def test_a_user_block_the_sdk_set_never_leaves_the_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """#2129: ``set_user`` with a raw key (``users/42``) or an address is dropped wholesale."""
    from app.observability import error_tracking

    monkeypatch.setattr(error_tracking, "_user_context", None)

    assert "user" not in scrub_event({"user": dict(_SDK_USER)})


def test_the_user_block_is_the_service_providers_join_keys_only(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.observability import error_tracking

    monkeypatch.setattr(
        error_tracking,
        "_user_context",
        lambda: {"id": "sub_0123456789abcdef", "tenant": "ten_0123456789abcdef", "email": "grower@example.org"},
    )

    scrubbed = scrub_event({"user": dict(_SDK_USER)})

    assert scrubbed["user"] == {"id": "sub_0123456789abcdef", "tenant": "ten_0123456789abcdef"}


@pytest.mark.parametrize(
    "provider",
    [
        lambda: None,
        lambda: {},
        lambda: {"id": 42},
        lambda: {"id": "x" * 65},
        lambda: (_ for _ in ()).throw(RuntimeError("consent store down")),
    ],
)
def test_a_provider_that_names_nobody_or_fails_yields_no_user_block(
    monkeypatch: pytest.MonkeyPatch, provider: object
) -> None:
    from app.observability import error_tracking

    monkeypatch.setattr(error_tracking, "_user_context", provider)

    assert "user" not in scrub_event({"user": dict(_SDK_USER)})


def test_stack_frame_locals_are_redacted() -> None:
    # The frame that raised inside an authentication call is the one holding a
    # plaintext password — the single most likely PII leak in a Python trace.
    event = {
        "exception": {
            "values": [
                {
                    "stacktrace": {
                        "frames": [
                            {
                                "function": "authenticate",
                                "vars": {
                                    "email": "grower@example.org",
                                    "password": "hunter2",
                                    "attempt": "3",
                                },
                            }
                        ]
                    }
                }
            ]
        }
    }

    frame_vars = scrub_event(event)["exception"]["values"][0]["stacktrace"]["frames"][0]["vars"]

    assert frame_vars["password"] == "[redacted]"
    assert frame_vars["email"] == "[redacted]"
    # Non-sensitive locals survive — the trace has to stay useful.
    assert frame_vars["attempt"] == "3"


def test_extra_context_is_redacted_by_key_name() -> None:
    event = {"extra": {"tenant_slug": "acme", "internal_service_token": "abc123"}}

    extra = scrub_event(event)["extra"]

    assert extra["tenant_slug"] == "acme"
    assert extra["internal_service_token"] == "[redacted]"


def test_breadcrumb_data_is_redacted() -> None:
    crumb = {"category": "httplib", "data": {"url": "/api/v1/x", "access_token": "abc"}}

    assert scrub_breadcrumb(crumb)["data"]["access_token"] == "[redacted]"


def test_scrubbing_tolerates_a_minimal_event() -> None:
    # The hook runs on every event the SDK produces, including ones with none of
    # the sections above. A KeyError here would drop the event entirely.
    assert scrub_event({"message": "something broke"}) == {"message": "something broke"}


# ── Text redaction is wired at every process entry (#1880) ──────────────────


def test_every_backend_process_entry_passes_the_log_redaction() -> None:
    """``redact_text`` has no default, and no backend entry may opt out with ``None``.

    The API (``app.main``) and the worker (``app.tasks``) each call
    ``init_error_tracking``; an entry that passed ``None`` would send exception
    texts and log messages to the tracker as the SDK built them.
    """
    import ast
    import pathlib

    app_root = pathlib.Path(__file__).resolve().parents[3] / "app"
    calls: dict[str, str] = {}
    for path in sorted(app_root.rglob("*.py")):
        if path.parent.name == "observability":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == (
                "init_error_tracking"
            ):
                keywords = {kw.arg: ast.unparse(kw.value) for kw in node.keywords}
                calls[str(path.relative_to(app_root))] = keywords.get("redact_text", "<missing>")

    assert calls == {"main.py": "redact_text_in_flight", "tasks/__init__.py": "redact_text_in_flight"}


def test_init_registers_the_redactor_even_without_a_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.observability import error_tracking

    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.setattr(error_tracking, "_text_redactor", None)

    init_error_tracking(component="backend", release="x@1", redact_text=lambda text, _exceptions: text.upper())

    assert scrub_event({"message": "kept"}, None)["message"] == "KEPT"
