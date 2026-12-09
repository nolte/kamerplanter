"""#3239 — how ``ALLOW_INSECURE_DEFAULTS`` and a blank ``JWT_SECRET_KEY`` load from the environment.

The flag is the only relaxation of the default-secret start gates, so what an
operator's spelling of it turns into matters: ``true``/``1`` switch it on,
``false``/``0`` and an unset variable leave it off, and anything else — an empty
string (``ALLOW_INSECURE_DEFAULTS:`` in a compose file without a default) or a
typo — refuses to load (``SettingsError``, value never echoed) instead of
guessing. Measured against pydantic's ``bool`` parsing, not assumed.

A blank ``JWT_SECRET_KEY`` (a compose file passing ``${JWT_SECRET_KEY:-}`` with
nothing in ``.env``) loads as the public placeholder, which the start gates refuse:
before #3239 it loaded as an empty signing key that no gate looked at.
"""

from __future__ import annotations

import pytest

from app.config.constants import DEFAULT_JWT_SECRET_KEY
from app.config.settings import SettingsError, load_settings


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ALLOW_INSECURE_DEFAULTS", "JWT_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)


def test_unset_flag_is_off() -> None:
    assert load_settings().allow_insecure_defaults is False


@pytest.mark.parametrize("value", ["false", "False", "0", "off", "no"])
def test_off_spellings(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("ALLOW_INSECURE_DEFAULTS", value)
    assert load_settings().allow_insecure_defaults is False


@pytest.mark.parametrize("value", ["true", "True", "1", "on", "yes"])
def test_on_spellings(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("ALLOW_INSECURE_DEFAULTS", value)
    assert load_settings().allow_insecure_defaults is True


@pytest.mark.parametrize("value", ["", "ture", "enabled", "2"], ids=["empty", "typo", "word", "number"])
def test_empty_or_unknown_value_fails_closed(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("ALLOW_INSECURE_DEFAULTS", value)

    with pytest.raises(SettingsError) as excinfo:
        load_settings()

    assert "allow_insecure_defaults" in str(excinfo.value).lower()


@pytest.mark.parametrize("value", ["", "   "], ids=["empty", "blank"])
def test_blank_jwt_secret_loads_as_the_refused_placeholder(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", value)
    assert load_settings().jwt_secret_key == DEFAULT_JWT_SECRET_KEY


def test_a_real_jwt_secret_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", "a-real-jwt-secret")
    assert load_settings().jwt_secret_key == "a-real-jwt-secret"
