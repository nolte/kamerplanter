"""#3239 review W-3 — the Celery worker refuses the shipped default credentials, like the API.

The API refuses to start on the placeholder ``JWT_SECRET_KEY``, the default
``ARANGODB_PASSWORD`` and — with TimescaleDB on — the default
``TIMESCALEDB_PASSWORD`` (``app.main.insecure_default_secrets``). The worker
never imports ``app.main`` and needs its own ``celeryd_init`` receiver:

* it runs tenant export and import, which sign and verify archives with a key
  derived from ``JWT_SECRET_KEY`` when no ``TENANT_EXPORT_SIGNING_SECRET`` is set —
  on the public placeholder anyone could forge a "verified" archive;
* it connects to ArangoDB and TimescaleDB with the same passwords as the API.

Only ``ALLOW_INSECURE_DEFAULTS`` relaxes it, never ``DEBUG``. The tests send the
**real** signal (see ``test_worker_salt_fail_fast.py`` for why).

Traces to issue #3239 (no TC-ID: process start-up is not a user-facing case).
"""

from __future__ import annotations

import base64

import pytest
import structlog.testing
from celery.signals import celeryd_init

import app.tasks  # noqa: F401  importing the package is what connects the receivers
from app.config.settings import settings

_PLACEHOLDER_JWT = "change-me-in-production-use-openssl-rand-hex-32"


@pytest.fixture(autouse=True)
def _every_other_gate_satisfied(monkeypatch: pytest.MonkeyPatch) -> None:
    """Real values for every gated secret; each test then breaks exactly one."""
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.setattr(settings, "allow_insecure_defaults", False)
    monkeypatch.setattr(settings, "fernet_key", base64.urlsafe_b64encode(bytes(range(32))).decode())
    monkeypatch.setattr(settings, "erasure_tombstone_salt", "t" * 32)
    monkeypatch.setattr(settings, "log_pseudonym_salt", "l" * 32)
    monkeypatch.setattr(settings, "jwt_secret_key", "a-real-jwt-secret")
    monkeypatch.setattr(settings, "arangodb_password", "a-real-arango-password")
    monkeypatch.setattr(settings, "timescaledb_enabled", True)
    monkeypatch.setattr(settings, "timescaledb_password", "a-real-timescale-password")


def _errors(responses: list) -> list:
    return [r for _receiver, r in responses if isinstance(r, BaseException)]


_DEFAULTS = [
    ("jwt_secret_key", _PLACEHOLDER_JWT, "JWT_SECRET_KEY"),
    ("arangodb_password", "rootpassword", "ARANGODB_PASSWORD"),
    ("timescaledb_password", "changeme", "TIMESCALEDB_PASSWORD"),
]


@pytest.mark.parametrize("debug", [False, True], ids=["debug-off", "debug-on"])
@pytest.mark.parametrize(("field", "default", "env_name"), _DEFAULTS, ids=[d[0] for d in _DEFAULTS])
def test_worker_start_on_a_default_credential_exits_whatever_debug_says(
    monkeypatch: pytest.MonkeyPatch, field: str, default: str, env_name: str, debug: bool
) -> None:
    monkeypatch.setattr(settings, "debug", debug)
    monkeypatch.setattr(settings, field, default)

    with pytest.raises(SystemExit) as excinfo:
        celeryd_init.send(sender="worker@test", conf=None, instance=None)

    assert env_name in str(excinfo.value)
    assert default not in str(excinfo.value)  # the refusal names the setting, never the value


def test_worker_start_with_real_credentials_proceeds() -> None:
    assert _errors(celeryd_init.send(sender="worker@test", conf=None, instance=None)) == []


def test_default_timescale_password_is_not_refused_while_timescale_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Same condition as the API: without TimescaleDB the worker never uses the password."""
    monkeypatch.setattr(settings, "timescaledb_enabled", False)
    monkeypatch.setattr(settings, "timescaledb_password", "changeme")

    assert _errors(celeryd_init.send(sender="worker@test", conf=None, instance=None)) == []


def test_allow_insecure_defaults_lets_the_worker_start_and_names_every_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "allow_insecure_defaults", True)
    for field, default, _env_name in _DEFAULTS:
        monkeypatch.setattr(settings, field, default)

    with structlog.testing.capture_logs() as logs:
        responses = celeryd_init.send(sender="worker@test", conf=None, instance=None)

    assert _errors(responses) == []
    (warning,) = [entry for entry in logs if entry["event"] == "insecure_defaults_allowed"]
    assert warning["log_level"] == "warning"
    assert warning["fields"] == ["jwt_secret_key", "arangodb_password", "timescaledb_password"]
    assert "rootpassword" not in repr(logs)
    assert _PLACEHOLDER_JWT not in repr(logs)


def test_the_gated_defaults_are_the_ones_settings_ships() -> None:
    """Both gates compare against these constants; a changed ``Settings`` default must move them too."""
    from app.config.constants import DEFAULT_ARANGODB_PASSWORD, DEFAULT_JWT_SECRET_KEY, DEFAULT_TIMESCALEDB_PASSWORD
    from app.config.settings import Settings

    fields = Settings.model_fields
    assert fields["jwt_secret_key"].default == DEFAULT_JWT_SECRET_KEY == _PLACEHOLDER_JWT
    assert fields["arangodb_password"].default == DEFAULT_ARANGODB_PASSWORD
    assert fields["timescaledb_password"].default == DEFAULT_TIMESCALEDB_PASSWORD


def test_the_worker_names_a_set_dev_flag_even_with_real_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """#3246 review: with nothing defaulted ``insecure_defaults_allowed`` stays silent; the flag is still named."""
    from app.tasks import _warn_worker_start_on_insecure_defaults, _worker_insecure_defaults

    monkeypatch.setattr(settings, "allow_insecure_defaults", True)
    monkeypatch.setattr("app.tasks._worker_insecure_defaults", lambda: [])
    assert _worker_insecure_defaults() == []

    with structlog.testing.capture_logs() as logs:
        _warn_worker_start_on_insecure_defaults()

    assert [entry["event"] for entry in logs] == ["insecure_dev_conveniences_enabled"]
