"""REQ-055 PS-NFR-011, PS-ACC-056 (F-46): linked accounts switched on without a key stop the backend and the worker.

Also with ``ALLOW_INSECURE_DEFAULTS``: that switch lets a development setup start on known secrets, and for every other
secret a missing key means "stored in plain text". For the permission of somebody's account that is never an option.
"""

from __future__ import annotations

import base64
from collections.abc import Callable

import pytest
from celery.signals import celeryd_init

import app.tasks  # noqa: F401  importing the package is what connects the receivers
from app.config.settings import settings
from app.main import enforce_default_secret_gate

_KEY = base64.urlsafe_b64encode(bytes(range(32))).decode()


def _start_worker() -> None:
    errors = [
        response
        for _receiver, response in celeryd_init.send(sender="worker@test", conf=None, instance=None)
        if isinstance(response, BaseException)
    ]
    assert not errors, errors


_STARTS = pytest.mark.parametrize("start", [enforce_default_secret_gate, _start_worker], ids=["backend", "worker"])


@pytest.fixture(autouse=True)
def _an_otherwise_complete_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    for name, value in {
        "social_enabled": True,
        "fernet_key": "",
        "social_fernet_key": "",
        "allow_insecure_defaults": True,
    }.items():
        monkeypatch.setattr(settings, name, value)


@_STARTS
@pytest.mark.parametrize("key", ["", "not-a-key"], ids=["missing", "malformed"])
def test_the_start_is_refused_and_names_both_settings(
    monkeypatch: pytest.MonkeyPatch, start: Callable[[], object], key: str
) -> None:
    monkeypatch.setattr(settings, "fernet_key", key)
    with pytest.raises(SystemExit) as refused:
        start()
    message = str(refused.value)
    assert "SOCIAL_ENABLED" in message
    assert "FERNET_KEY" in message
    assert not key or key not in message


@_STARTS
@pytest.mark.parametrize("name", ["fernet_key", "social_fernet_key"])
def test_either_key_is_enough(monkeypatch: pytest.MonkeyPatch, start: Callable[[], object], name: str) -> None:
    monkeypatch.setattr(settings, name, _KEY)
    start()


@_STARTS
def test_without_linked_accounts_nothing_changes(monkeypatch: pytest.MonkeyPatch, start: Callable[[], object]) -> None:
    monkeypatch.setattr(settings, "social_enabled", False)
    start()


@_STARTS
@pytest.mark.parametrize("name", ["social_instance_allowlist", "social_instance_denylist"])
def test_a_typo_in_a_list_of_servers_stops_the_start(
    monkeypatch: pytest.MonkeyPatch, start: Callable[[], object], name: str
) -> None:
    """A denied server with a typo in its name would stay open without anybody noticing."""
    monkeypatch.setattr(settings, "fernet_key", _KEY)
    monkeypatch.setattr(settings, name, "good.example, https://bad.example/x")
    with pytest.raises(SystemExit, match=name.upper()):
        start()
