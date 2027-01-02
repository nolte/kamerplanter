"""REQ-055 PS-SOC-004a (F-44) — whose action counts as their own consent: a person in the app, not a key for one."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.security import HTTPAuthorizationCredentials

from app.common import auth
from app.common.request_context import bind_actor, clear_request, current_request, start_request
from app.domain.models.user import User


@pytest.fixture(autouse=True)
def _request():
    start_request("5f0c2e8a-1d4b-4c55-9a39-2b8e7f1c0d42")
    yield
    clear_request()


@pytest.mark.parametrize(
    ("token", "account_type", "signed_in"),
    [
        ("a.session.token", "human", "usr_1"),
        (None, "human", "usr_1"),
        ("kp_0123456789abcdef", "human", None),
        ("kp_0123456789abcdef", "service", None),
        ("a.session.token", "service", None),
    ],
    ids=["session", "light mode", "API key", "API key of a service account", "service account"],
)
def test_who_is_signed_in(monkeypatch, token, account_type, signed_in) -> None:
    monkeypatch.setattr(auth, "resolve_client_ip", lambda _: "127.0.0.1")
    user = User(_key="usr_1", email="a@example.org", display_name="A", account_type=account_type)
    provider = SimpleNamespace(resolve_user=lambda *_, **__: user)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token) if token else None
    auth._resolve_principal(SimpleNamespace(state=SimpleNamespace()), credentials, provider, optional=False)
    request = current_request()
    assert (request.user_key, request.signed_in_user_key) == ("usr_1", signed_in)


def test_whoever_is_only_named_is_not_signed_in() -> None:
    bind_actor("usr_1")
    assert current_request().signed_in_user_key is None
