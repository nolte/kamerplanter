"""``CORS_ORIGINS`` may not contain ``"*"`` because the API sends credentials (SEC-002).

``app.main`` registers ``CORSMiddleware`` with ``allow_credentials=True``. Starlette, given
``"*"`` in ``allow_origins`` together with credentials, reflects the request's ``Origin``
back and sets ``Access-Control-Allow-Credentials: true`` — turning the wildcard into a
"trust every site" rule that can read a signed-in user's responses cross-origin, carried by
the HttpOnly refresh cookie. The setting is refused at load so a misconfigured deployment
fails closed instead of silently opening that hole. The safe default (an explicit origin
list) and every other explicit list still load unchanged.
"""

from __future__ import annotations

import pytest

from app.config.settings import Settings, SettingsError, load_settings

_VARIABLE = "CORS_ORIGINS"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(_VARIABLE, raising=False)


@pytest.mark.parametrize(
    "value",
    [
        ["*"],
        ["http://localhost:5173", "*"],
        ["*", "https://app.example.com"],
    ],
)
def test_a_wildcard_origin_refuses_to_load(monkeypatch: pytest.MonkeyPatch, value: list[str]) -> None:
    import json

    monkeypatch.setenv(_VARIABLE, json.dumps(value))

    with pytest.raises(SettingsError) as raised:
        load_settings()

    assert _VARIABLE in str(raised.value)


def test_the_validator_rejects_a_wildcard_on_direct_construction() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError) as raised:
        Settings(cors_origins=["*"])

    assert [error["loc"] for error in raised.value.errors()] == [("cors_origins",)]


@pytest.mark.parametrize(
    "value",
    [
        ["http://localhost:3000", "http://localhost:5173"],  # the default
        ["https://app.example.com"],
        ["https://app.example.com", "https://admin.example.com"],
        [],
    ],
)
def test_an_explicit_origin_list_loads_unchanged(monkeypatch: pytest.MonkeyPatch, value: list[str]) -> None:
    import json

    monkeypatch.setenv(_VARIABLE, json.dumps(value))

    assert load_settings().cors_origins == value


def test_the_default_carries_no_wildcard() -> None:
    assert "*" not in Settings().cors_origins
