"""REQ-055 PS-MAS-010, PS-SEC-005, PS-ACC-043, PS-ACC-081 (F-46): the server a linked account may live on.

The tests replace the resolver and the opening of a socket, and leave everything between them as it is in production.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable

import httpcore
import httpx
import pytest

from app.common.exceptions import (
    ConnectionInstanceBlockedError,
    ConnectionInstanceInvalidError,
    ConnectionInstanceUnreachableError,
)
from app.common.social_instance import SocialInstanceRules
from app.data_access.external.social import instance_http
from app.data_access.external.social.instance_http import SocialInstanceHttp

PUBLIC = "93.184.216.34"
PRIVATE = "10.0.0.5"


class _Net:
    """What was looked up and dialled; each look-up takes the next answer, the last one repeats."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.answers: list[list[str]] = [[PUBLIC]]
        self.looked_up: list[str] = []
        self.dialled: list[str] = []
        monkeypatch.setattr(socket, "getaddrinfo", self._look_up)
        monkeypatch.setattr(httpcore.SyncBackend, "connect_tcp", lambda _self, host, port, **_: self._dial(host, port))

    def _look_up(self, host: str, *_args: object, **_kwargs: object) -> list:
        self.looked_up.append(host)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if not answer:
            raise socket.gaierror(socket.EAI_NONAME, "unknown")
        family = {4: socket.AF_INET, 6: socket.AF_INET6}
        return [(family[ipaddress.ip_address(a).version], socket.SOCK_STREAM, 6, "", (a, 0)) for a in answer]

    def _dial(self, host: str, port: int) -> httpcore.NetworkStream:
        self.dialled.append(f"{host}:{port}")
        raise httpcore.ConnectError("nobody is there")


@pytest.fixture
def net(monkeypatch: pytest.MonkeyPatch) -> _Net:
    return _Net(monkeypatch)


def _rules(*, allow: str = "", deny: str = "", private: bool = False) -> SocialInstanceRules:
    return SocialInstanceRules.of(allowlist=allow, denylist=deny, allow_private=private)


def _call(rules: SocialInstanceRules, domain: str) -> Callable[[], object]:
    return lambda: SocialInstanceHttp(rules).request("GET", domain, "/api/v2/instance")


# ── The name ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("given", "domain"),
    [
        ("Plants.Example", "plants.example"),
        (" https://plants.example/ ", "plants.example"),
        ("plants.example.", "plants.example"),
        ("gärten.example", "xn--grten-gra.example"),
    ],
)
def test_a_server_is_known_by_one_spelling_of_its_name(net: _Net, given: str, domain: str) -> None:
    assert _rules().domain(given) == domain
    assert not net.looked_up


@pytest.mark.parametrize(
    "given",
    [
        "",
        "http://plants.example",
        "ftp://plants.example",
        "https://somebody@plants.example",
        "https://plants.example/web",
        "plants.example?x=1",
        "plants.example:8443",
        "localhost",
        "127.0.0.1",
        "10.0.0.5",
        "127.1",
        "0x7f.1",
        "[::1]",
        "plants example",
        "a" * 190 + ".plants.example",
    ],
)
def test_what_is_no_public_server_over_https_is_refused_without_a_network_call(net: _Net, given: str) -> None:
    for act in (lambda: _rules().require_reachable(given), _call(_rules(), given)):
        with pytest.raises(ConnectionInstanceInvalidError) as refused:
            act()
        assert (refused.value.status_code, refused.value.error_code) == (422, "connection.instance_invalid_url")
    assert not net.looked_up
    assert not net.dialled


@pytest.mark.parametrize("domain", ["bad.example", "sub.bad.example", "BAD.example.", "https://bad.example"])
def test_a_blocked_server_is_refused_without_a_network_call(net: _Net, domain: str) -> None:
    rules = _rules(deny="other.example, Bad.Example")
    for act in (lambda: rules.require_reachable(domain), _call(rules, domain)):
        with pytest.raises(ConnectionInstanceBlockedError) as refused:
            act()
        assert (refused.value.status_code, refused.value.error_code) == (422, "connection.instance_blocked")
    assert not net.looked_up


def test_with_a_list_of_allowed_servers_no_other_one_can_be_linked(net: _Net) -> None:
    rules = _rules(allow="plants.example", deny="bad.plants.example")
    assert rules.require_reachable("plants.example") == "plants.example"
    for domain in ("other.example", "notplants.example", "bad.plants.example"):
        with pytest.raises(ConnectionInstanceBlockedError):
            rules.domain(domain)


@pytest.mark.parametrize("entry", ["http://bad.example", "bad example", "bad.example/x"])
def test_a_list_with_something_that_is_no_server_is_an_error(entry: str) -> None:
    with pytest.raises(ValueError, match="not the name of a server"):
        _rules(deny=f"good.example,{entry}")


# ── Its addresses ─────────────────────────────────────────────────────


@pytest.mark.parametrize("address", [PRIVATE, "127.0.0.1", "192.168.1.5", "100.64.0.1", "fd00::5"])
def test_an_address_of_a_private_network_needs_the_operator(net: _Net, address: str) -> None:
    net.answers = [[PUBLIC, address]]
    with pytest.raises(ConnectionInstanceInvalidError):
        _rules().require_reachable("plants.example")
    with pytest.raises(ConnectionInstanceInvalidError):
        _call(_rules(), "plants.example")()
    assert not net.dialled
    assert _rules(private=True).require_reachable("plants.example") == "plants.example"


@pytest.mark.parametrize("address", ["169.254.169.254", "::1", "fe80::1", "0.0.0.0", "224.0.0.1", "fd00:ec2::254"])
def test_no_setting_opens_the_addresses_of_the_infrastructure(net: _Net, address: str) -> None:
    net.answers = [[address]]
    with pytest.raises(ConnectionInstanceInvalidError):
        _rules(private=True).require_reachable("plants.example")


@pytest.mark.parametrize("name", ["mastodon", PRIVATE])
def test_a_server_of_the_own_network_may_have_a_short_name_or_only_an_address(net: _Net, name: str) -> None:
    net.answers = [[PRIVATE]]
    assert _rules(private=True).require_reachable(name) == name


def test_a_server_that_has_no_address_is_unreachable(net: _Net) -> None:
    net.answers = [[]]
    for act in (lambda: _rules().require_reachable("plants.example"), _call(_rules(), "plants.example")):
        with pytest.raises(ConnectionInstanceUnreachableError) as refused:
            act()
        assert (refused.value.status_code, refused.value.error_code) == (502, "connection.instance_unreachable")


def test_every_call_looks_the_name_up_again_and_dials_what_it_judged(net: _Net) -> None:
    net.answers = [["93.184.216.34"], ["93.184.216.35"]]
    for _ in range(2):
        with pytest.raises(ConnectionInstanceUnreachableError):
            _call(_rules(), "plants.example")()
    assert net.dialled == ["93.184.216.34:443", "93.184.216.35:443"]
    assert net.looked_up == ["plants.example"] * 2


def test_a_name_that_turns_to_the_own_machine_later_is_not_connected_to(net: _Net) -> None:
    net.answers = [[PUBLIC], ["127.0.0.1"]]
    assert _rules().require_reachable("plants.example") == "plants.example"
    with pytest.raises(ConnectionInstanceInvalidError):
        _call(_rules(), "plants.example")()
    assert not net.dialled


# ── The answer ────────────────────────────────────────────────────────


def _answering(monkeypatch: pytest.MonkeyPatch, answer: Callable[[httpx.Request], httpx.Response]) -> list[str]:
    asked: list[str] = []

    def record(request: httpx.Request) -> httpx.Response:
        asked.append(f"{request.method} {request.url}")
        return answer(request)

    monkeypatch.setattr(instance_http, "pinned_transport", lambda _policy: httpx.MockTransport(record))
    return asked


def test_a_redirect_is_not_followed(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = _answering(monkeypatch, lambda _: httpx.Response(302, headers={"location": "https://other.example/"}))
    with pytest.raises(ConnectionInstanceUnreachableError):
        _call(_rules(), "plants.example")()
    assert asked == ["GET https://plants.example/api/v2/instance"]


def test_an_answer_that_is_too_long_or_too_slow_is_given_up(monkeypatch: pytest.MonkeyPatch) -> None:
    _answering(monkeypatch, lambda _: httpx.Response(200, content=b"x" * (2 * 1024 * 1024 + 1)))
    with pytest.raises(ConnectionInstanceUnreachableError):
        _call(_rules(), "plants.example")()
    _answering(monkeypatch, lambda _: httpx.Response(200, content=b"x"))
    monkeypatch.setattr(instance_http, "_MAX_SECONDS", -1.0)
    with pytest.raises(ConnectionInstanceUnreachableError):
        _call(_rules(), "plants.example")()


def test_what_the_server_says_is_handed_on_also_when_it_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _answering(monkeypatch, lambda _: httpx.Response(401, headers={"x-ratelimit-remaining": "3"}, content=b"no"))
    answer = SocialInstanceHttp(_rules()).request("POST", "plants.example", "/oauth/revoke", data={"token": "x"})
    assert (answer.status_code, answer.headers["x-ratelimit-remaining"], answer.content) == (401, "3", b"no")


def test_an_error_of_the_connection_does_not_carry_the_request(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadError(f"broke at {request.url}", request=request)

    _answering(monkeypatch, fail)
    with pytest.raises(ConnectionInstanceUnreachableError) as refused:
        SocialInstanceHttp(_rules()).request("GET", "plants.example", "/x?code=abc")
    assert "abc" not in str(refused.value)
    assert refused.value.__cause__ is None


def test_a_path_cannot_change_the_server() -> None:
    with pytest.raises(ValueError, match="path"):
        SocialInstanceHttp(_rules()).request("GET", "plants.example", ".evil.example/x")
