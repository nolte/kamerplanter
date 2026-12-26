"""#1812 — the Celery worker refuses to start without the log pseudonym salt, like the API.

``LOG_PSEUDONYM_SALT`` keys every ``sub_…`` subject reference and ``email_sha256``
digest the worker writes (retention, erasure, notification tasks). Without it
each one is a constant, and the lines of different accounts become
indistinguishable. The API refuses to start (only ``ALLOW_INSECURE_DEFAULTS``
relaxes that, #3239) with a salt
shorter than 32 characters (``app.main.insecure_default_secrets``); the worker
never imports ``app.main`` and needs its own ``celeryd_init`` receiver.

The tests send the **real** signal (see ``test_worker_salt_fail_fast.py`` for
why a swallowed exception type or an unconnected receiver fails here).

Traces to issue #1812 (no TC-ID: process start-up is not a user-facing case).
"""

from __future__ import annotations

import base64

import pytest
import structlog.testing
from celery.signals import celeryd_init

import app.tasks  # noqa: F401  importing the package is what connects the receivers
from app.config.settings import settings


@pytest.fixture(autouse=True)
def _sibling_gates_satisfied(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the other receivers inert: no DSN, a valid Fernet key, a valid tombstone salt."""
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.setattr(settings, "allow_insecure_defaults", False)  # #3239: the only relaxation
    monkeypatch.setattr(settings, "jwt_secret_key", "a-real-jwt-secret")  # the #3239 credential gate
    monkeypatch.setattr(settings, "arangodb_password", "a-real-arango-password")
    monkeypatch.setattr(settings, "timescaledb_enabled", False)
    monkeypatch.setattr(settings, "fernet_key", base64.urlsafe_b64encode(bytes(range(32))).decode())
    monkeypatch.setattr(settings, "erasure_tombstone_salt", "t" * 32)


@pytest.mark.parametrize("debug", [False, True], ids=["debug-off", "debug-on"])
@pytest.mark.parametrize("salt", ["", "x" * 31])
def test_worker_start_without_a_log_salt_exits_whatever_debug_says(
    monkeypatch: pytest.MonkeyPatch, salt: str, debug: bool
) -> None:
    """#3239: ``DEBUG`` no longer relaxes the gate — only ``ALLOW_INSECURE_DEFAULTS`` does."""
    monkeypatch.setattr(settings, "debug", debug)
    monkeypatch.setattr(settings, "log_pseudonym_salt", salt)

    with pytest.raises(SystemExit) as excinfo:
        celeryd_init.send(sender="worker@test", conf=None, instance=None)

    assert "LOG_PSEUDONYM_SALT" in str(excinfo.value)
    assert salt not in str(excinfo.value) or not salt


def test_worker_start_with_a_valid_log_salt_proceeds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "debug", False)
    monkeypatch.setattr(settings, "log_pseudonym_salt", "x" * 32)

    responses = celeryd_init.send(sender="worker@test", conf=None, instance=None)

    assert not [r for _receiver, r in responses if isinstance(r, BaseException)], responses


def test_worker_start_with_allow_insecure_defaults_proceeds_without_log_salt(monkeypatch: pytest.MonkeyPatch) -> None:
    """#3239: the explicit dev/CI flag — not ``DEBUG`` — lets the worker start, and it says so."""
    monkeypatch.setattr(settings, "debug", False)
    monkeypatch.setattr(settings, "allow_insecure_defaults", True)
    monkeypatch.setattr(settings, "log_pseudonym_salt", "")

    with structlog.testing.capture_logs() as logs:
        responses = celeryd_init.send(sender="worker@test", conf=None, instance=None)

    assert not [r for _receiver, r in responses if isinstance(r, BaseException)], responses
    (warning,) = [entry for entry in logs if entry["event"] == "insecure_defaults_allowed"]
    assert warning["log_level"] == "warning"
    assert warning["fields"] == ["log_pseudonym_salt"]
