"""Startup security gate tests (AP-4, INF-S5).

Covers ``insecure_default_secrets`` — the fail-fast list evaluated in the
FastAPI lifespan that refuses to boot with default/missing secrets in
production. The check now includes ``fernet_key``, ``erasure_tombstone_salt``
and the internal M2M ``internal_service_token`` in addition to the original
three (jwt/arango/timescale).
"""

import base64

import pytest
import structlog.testing

from app import main
from app.config.settings import settings

_VALID_SALT = "x" * 32
# Assembled at runtime (BACKEND.md §16.3): a key-shaped literal is a scanner hit.
_VALID_FERNET_KEY = base64.urlsafe_b64encode(bytes(range(32))).decode()


@pytest.fixture
def secure_settings(monkeypatch):
    """Set every gated secret to a secure, non-default value."""
    monkeypatch.setattr(settings, "jwt_secret_key", "a-real-jwt-secret")
    monkeypatch.setattr(settings, "arangodb_password", "a-real-arango-password")
    monkeypatch.setattr(settings, "timescaledb_enabled", False)
    monkeypatch.setattr(settings, "fernet_key", _VALID_FERNET_KEY)
    monkeypatch.setattr(settings, "erasure_tombstone_salt", _VALID_SALT)
    monkeypatch.setattr(settings, "log_pseudonym_salt", "l" * 32)
    monkeypatch.setattr(settings, "knowledge_service_enabled", False)
    monkeypatch.setattr(settings, "inference_service_enabled", False)
    monkeypatch.setattr(settings, "internal_service_token", "")
    monkeypatch.setattr(settings, "allow_insecure_defaults", False)
    return settings


def test_secure_config_yields_empty_list(secure_settings):
    assert main.insecure_default_secrets() == []


def test_default_jwt_secret_flagged(secure_settings, monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret_key", "change-me-in-production-use-openssl-rand-hex-32")
    assert "jwt_secret_key" in main.insecure_default_secrets()


def test_default_arango_password_flagged(secure_settings, monkeypatch):
    monkeypatch.setattr(settings, "arangodb_password", "rootpassword")
    assert "arangodb_password" in main.insecure_default_secrets()


def test_missing_fernet_key_flagged(secure_settings, monkeypatch):
    monkeypatch.setattr(settings, "fernet_key", "")
    assert "fernet_key" in main.insecure_default_secrets()


@pytest.mark.parametrize("key", ["a-real-fernet-key", "x" * 44], ids=["short", "not-base64-32"])
def test_malformed_fernet_key_flagged(secure_settings, monkeypatch, key):
    # #1859 review: the worker refuses a malformed key; the API gate must too,
    # or every endpoint touching a secret answers 500 at the first request.
    monkeypatch.setattr(settings, "fernet_key", key)
    assert "fernet_key" in main.insecure_default_secrets()


def test_short_tombstone_salt_flagged(secure_settings, monkeypatch):
    monkeypatch.setattr(settings, "erasure_tombstone_salt", "too-short")
    assert "erasure_tombstone_salt" in main.insecure_default_secrets()


def test_exactly_32_char_salt_is_accepted(secure_settings, monkeypatch):
    monkeypatch.setattr(settings, "erasure_tombstone_salt", "y" * 32)
    assert "erasure_tombstone_salt" not in main.insecure_default_secrets()


@pytest.mark.parametrize("salt", ["", "z" * 31])
def test_missing_or_short_log_pseudonym_salt_flagged(secure_settings, monkeypatch, salt):
    """#1812: the API refuses to start without a >= 32-char LOG_PSEUDONYM_SALT, like the tombstone salt."""
    monkeypatch.setattr(settings, "log_pseudonym_salt", salt)
    assert "log_pseudonym_salt" in main.insecure_default_secrets()


def test_exactly_32_char_log_salt_is_accepted(secure_settings, monkeypatch):
    monkeypatch.setattr(settings, "log_pseudonym_salt", "z" * 32)
    assert "log_pseudonym_salt" not in main.insecure_default_secrets()


def test_service_token_required_when_knowledge_service_enabled(secure_settings, monkeypatch):
    monkeypatch.setattr(settings, "knowledge_service_enabled", True)
    monkeypatch.setattr(settings, "internal_service_token", "")
    assert "internal_service_token" in main.insecure_default_secrets()


def test_service_token_required_when_inference_service_enabled(secure_settings, monkeypatch):
    monkeypatch.setattr(settings, "inference_service_enabled", True)
    monkeypatch.setattr(settings, "internal_service_token", "")
    assert "internal_service_token" in main.insecure_default_secrets()


def test_service_token_not_required_when_services_disabled(secure_settings):
    # Both services disabled + empty token -> not flagged.
    assert "internal_service_token" not in main.insecure_default_secrets()


def test_service_token_satisfied_when_set(secure_settings, monkeypatch):
    monkeypatch.setattr(settings, "knowledge_service_enabled", True)
    monkeypatch.setattr(settings, "internal_service_token", "a-real-token")
    assert "internal_service_token" not in main.insecure_default_secrets()


# ── #3239: DEBUG no longer opens the gate ────────────────────────────────────


class _ReachedTheDatabaseError(Exception):
    """Raised by the patched ``get_connection``: the lifespan got past the secret gate."""


def _reached_the_database() -> None:
    raise _ReachedTheDatabaseError


@pytest.fixture
def lifespan_up_to_the_database(monkeypatch):
    """Drive the real lifespan until it opens the database, without touching logging or a store."""
    monkeypatch.setattr(main, "setup_logging", lambda _debug: None)
    monkeypatch.setattr(main, "get_connection", _reached_the_database)


async def _run_lifespan() -> None:
    async with main.lifespan(main.app):
        pass  # pragma: no cover - the patched database stops the start before the yield


@pytest.mark.parametrize("debug", [False, True], ids=["debug-off", "debug-on"])
async def test_lifespan_refuses_default_secrets_whatever_debug_says(
    secure_settings, lifespan_up_to_the_database, monkeypatch, debug
):
    """The placeholder JWT secret is a token-forgery lever; ``DEBUG=true`` must not let it boot."""
    monkeypatch.setattr(settings, "debug", debug)
    monkeypatch.setattr(settings, "jwt_secret_key", "change-me-in-production-use-openssl-rand-hex-32")

    with pytest.raises(SystemExit) as excinfo:
        await _run_lifespan()

    assert "jwt_secret_key" in str(excinfo.value)
    assert "change-me-in-production" not in str(excinfo.value)


async def test_lifespan_with_real_secrets_passes_the_gate(secure_settings, lifespan_up_to_the_database, monkeypatch):
    monkeypatch.setattr(settings, "debug", False)

    with pytest.raises(_ReachedTheDatabaseError):
        await _run_lifespan()


async def test_lifespan_with_allow_insecure_defaults_starts_on_default_secrets(
    secure_settings, lifespan_up_to_the_database, monkeypatch
):
    monkeypatch.setattr(settings, "debug", True)
    monkeypatch.setattr(settings, "allow_insecure_defaults", True)
    monkeypatch.setattr(settings, "jwt_secret_key", "change-me-in-production-use-openssl-rand-hex-32")

    with pytest.raises(_ReachedTheDatabaseError):
        await _run_lifespan()


def test_gate_with_real_secrets_is_silent(secure_settings):
    with structlog.testing.capture_logs() as logs:
        assert main.enforce_default_secret_gate() == []

    assert logs == []


def test_gate_with_real_secrets_and_the_flag_is_silent(secure_settings, monkeypatch):
    """The flag alone is inert: nothing is defaulted, so there is nothing to warn about."""
    monkeypatch.setattr(settings, "allow_insecure_defaults", True)

    with structlog.testing.capture_logs() as logs:
        assert main.enforce_default_secret_gate() == []

    assert logs == []


def test_gate_refuses_and_names_the_defaults_without_the_flag(secure_settings, monkeypatch):
    monkeypatch.setattr(settings, "debug", True)
    monkeypatch.setattr(settings, "jwt_secret_key", "change-me-in-production-use-openssl-rand-hex-32")
    monkeypatch.setattr(settings, "arangodb_password", "rootpassword")

    with structlog.testing.capture_logs() as logs, pytest.raises(SystemExit) as excinfo:
        main.enforce_default_secret_gate()

    assert "jwt_secret_key, arangodb_password" in str(excinfo.value)
    assert [(entry["event"], entry["log_level"]) for entry in logs] == [("insecure_defaults", "critical")]


def test_gate_with_the_flag_warns_once_naming_the_defaults_never_their_values(secure_settings, monkeypatch):
    monkeypatch.setattr(settings, "allow_insecure_defaults", True)
    monkeypatch.setattr(settings, "jwt_secret_key", "change-me-in-production-use-openssl-rand-hex-32")
    monkeypatch.setattr(settings, "arangodb_password", "rootpassword")
    monkeypatch.setattr(settings, "fernet_key", "")

    with structlog.testing.capture_logs() as logs:
        assert main.enforce_default_secret_gate() == ["jwt_secret_key", "arangodb_password", "fernet_key"]

    (warning,) = logs
    assert (warning["event"], warning["log_level"]) == ("insecure_defaults_allowed", "warning")
    assert warning["fields"] == ["jwt_secret_key", "arangodb_password", "fernet_key"]
    assert "change-me-in-production" not in repr(logs)
    assert "rootpassword" not in repr(logs)


@pytest.mark.parametrize("debug", [False, True], ids=["debug-off", "debug-on"])
def test_a_set_dev_flag_is_named_at_start_even_with_real_secrets(secure_settings, monkeypatch, debug):
    """#3246 review: the flag also opens the console adapter's links and loopback OIDC — with real
    secrets the gate has nothing to name, so a flag left behind would act without a line saying so."""
    from app.common.dev_flag import warn_if_dev_conveniences_enabled

    monkeypatch.setattr(settings, "debug", debug)
    monkeypatch.setattr(settings, "allow_insecure_defaults", True)

    with structlog.testing.capture_logs() as logs:
        assert main.enforce_default_secret_gate() == []
        assert warn_if_dev_conveniences_enabled() is True

    assert [(entry["event"], entry["log_level"]) for entry in logs] == [
        ("insecure_dev_conveniences_enabled", "warning")
    ]


@pytest.mark.parametrize("debug", [False, True], ids=["debug-off", "debug-on"])
def test_without_the_dev_flag_nothing_is_named(secure_settings, monkeypatch, debug):
    from app.common.dev_flag import warn_if_dev_conveniences_enabled

    monkeypatch.setattr(settings, "debug", debug)
    monkeypatch.setattr(settings, "allow_insecure_defaults", False)

    with structlog.testing.capture_logs() as logs:
        assert warn_if_dev_conveniences_enabled() is False

    assert logs == []


async def test_the_lifespan_names_a_set_dev_flag(secure_settings, lifespan_up_to_the_database, monkeypatch):
    monkeypatch.setattr(settings, "allow_insecure_defaults", True)

    with structlog.testing.capture_logs() as logs, pytest.raises(_ReachedTheDatabaseError):
        await _run_lifespan()

    assert "insecure_dev_conveniences_enabled" in [entry["event"] for entry in logs]
