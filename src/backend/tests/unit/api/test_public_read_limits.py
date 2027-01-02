"""F-42 — who is one sender at the public pages (REQ-055 PS-SEC-010)."""

from __future__ import annotations

import pytest
from starlette.requests import Request

from app.api.v1.public_plants import limits


def _sender(monkeypatch: pytest.MonkeyPatch, address: str) -> str:
    monkeypatch.setattr(limits, "_rate_limit_key", lambda _request: address)
    return limits.sender_of(Request({"type": "http", "headers": []}))


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", True),
        ("2001:db8:1:2::1", "2001:db8:1:3::1", False),
        ("192.0.2.1", "192.0.2.2", False),
        ("::ffff:192.0.2.1", "192.0.2.1", True),
        ("::ffff:192.0.2.1", "::ffff:192.0.2.2", False),
        ("2001:DB8:1:2::1", "2001:db8:1:2::1", True),
        ("testclient", "testclient", True),
    ],
)
def test_an_ipv6_network_is_one_sender_and_an_ipv4_address_is(monkeypatch, one, other, same) -> None:
    assert (_sender(monkeypatch, one) == _sender(monkeypatch, other)) is same
