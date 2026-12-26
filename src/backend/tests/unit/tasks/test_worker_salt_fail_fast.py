"""#1781 — the Celery worker refuses to start without the tombstone salt, like the API.

The API refuses to start (only ``ALLOW_INSECURE_DEFAULTS`` relaxes that, #3239) with an ``ERASURE_TOMBSTONE_SALT``
shorter than 32 characters (``app.main.insecure_default_secrets``). The worker
never imports ``app.main``: without a check of its own it started, and every log
line naming a data subject carried ``subject=anon_unavailable`` — silently
uncorrelatable — while the scheduled erasure refused to run.

The check is a ``celeryd_init`` receiver. Celery's ``Signal.send`` catches
``Exception`` raised by a receiver and only logs it; ``SystemExit`` is not an
``Exception`` and propagates. The tests send the **real** signal, so a receiver
that raised a swallowed exception type — or was never connected — fails here.

Traces to issue #1781 (no TC-ID: process start-up is not a user-facing case).
"""

from __future__ import annotations

import base64

import pytest
import structlog.testing
from celery.signals import celeryd_init

import app.tasks  # noqa: F401  importing the package is what connects the receivers
from app.config.settings import settings


@pytest.fixture(autouse=True)
def _no_error_tracking(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the sibling receivers inert: no DSN, no SDK initialisation, a valid Fernet key (#1859)."""
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.setattr(settings, "allow_insecure_defaults", False)  # #3239: the only relaxation
    monkeypatch.setattr(settings, "jwt_secret_key", "a-real-jwt-secret")  # the #3239 credential gate
    monkeypatch.setattr(settings, "arangodb_password", "a-real-arango-password")
    monkeypatch.setattr(settings, "timescaledb_enabled", False)
    monkeypatch.setattr(settings, "fernet_key", base64.urlsafe_b64encode(bytes(range(32))).decode())
    monkeypatch.setattr(settings, "log_pseudonym_salt", "l" * 32)  # the #1812 gate


@pytest.mark.parametrize("debug", [False, True], ids=["debug-off", "debug-on"])
@pytest.mark.parametrize("salt", ["", "x" * 31])
def test_worker_start_without_a_salt_exits_whatever_debug_says(
    monkeypatch: pytest.MonkeyPatch, salt: str, debug: bool
) -> None:
    """#3239: ``DEBUG`` no longer relaxes the gate — only ``ALLOW_INSECURE_DEFAULTS`` does."""
    monkeypatch.setattr(settings, "debug", debug)
    monkeypatch.setattr(settings, "erasure_tombstone_salt", salt)

    with pytest.raises(SystemExit) as excinfo:
        celeryd_init.send(sender="worker@test", conf=None, instance=None)

    assert "ERASURE_TOMBSTONE_SALT" in str(excinfo.value)


def test_worker_start_with_a_valid_salt_proceeds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "debug", False)
    monkeypatch.setattr(settings, "erasure_tombstone_salt", "x" * 32)

    responses = celeryd_init.send(sender="worker@test", conf=None, instance=None)

    assert not [r for _receiver, r in responses if isinstance(r, BaseException)], responses


def test_worker_start_with_allow_insecure_defaults_proceeds_without_salt(monkeypatch: pytest.MonkeyPatch) -> None:
    """#3239: the explicit dev/CI flag — not ``DEBUG`` — lets the worker start, and it says so."""
    monkeypatch.setattr(settings, "debug", False)
    monkeypatch.setattr(settings, "allow_insecure_defaults", True)
    monkeypatch.setattr(settings, "erasure_tombstone_salt", "")

    with structlog.testing.capture_logs() as logs:
        responses = celeryd_init.send(sender="worker@test", conf=None, instance=None)

    assert not [r for _receiver, r in responses if isinstance(r, BaseException)], responses
    (warning,) = [entry for entry in logs if entry["event"] == "insecure_defaults_allowed"]
    assert warning["log_level"] == "warning"
    assert warning["fields"] == ["erasure_tombstone_salt"]
