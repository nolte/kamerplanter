"""REQ-055 PS-MAS-010, PS-SEC-005, PS-ACC-043, PS-ACC-081 (F-46): the server a linked account may live on.

The tests replace the resolver and the opening of a socket, and leave everything between them as it is in production.
"""

from __future__ import annotations

import asyncio
import gzip
import ipaddress
import socket
import threading
import time
from collections.abc import AsyncIterator, Callable
from types import SimpleNamespace

import httpcore
import httpx
import pytest

from app.common.exceptions import (
    ConnectionInstanceBlockedError,
    ConnectionInstanceInvalidError,
    ConnectionInstanceUnreachableError,
)
from app.common.social_instance import SocialInstanceRules
from app.common.url_safety import APPRISE_RESOLVER_WORKERS
from app.data_access.external.social import instance_http
from app.data_access.external.social.instance_http import SocialInstanceHttp
from app.domain.services.social_connection_service import SocialConnectionService

PUBLIC = "93.184.216.34"
PRIVATE = "10.0.0.5"


class _Net:
    """What was looked up and dialled; each look-up takes the next answer, the last one repeats."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.answers: list[list[str]] = [[PUBLIC]]
        self.looked_up: list[str] = []
        self.dialled: list[str] = []
        monkeypatch.setattr(socket, "getaddrinfo", self._look_up)
        monkeypatch.setattr(httpcore.AnyIOBackend, "connect_tcp", self._dial)

    def _look_up(self, host: str, *_args: object, **_kwargs: object) -> list:
        self.looked_up.append(host)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if not answer:
            raise socket.gaierror(socket.EAI_NONAME, "unknown")
        family = {4: socket.AF_INET, 6: socket.AF_INET6}
        return [(family[ipaddress.ip_address(a).version], socket.SOCK_STREAM, 6, "", (a, 0)) for a in answer]

    async def _dial(self, host: str, port: int, **_: object) -> httpcore.AsyncNetworkStream:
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


@pytest.mark.parametrize("address", [PRIVATE, "192.168.1.5", "100.64.0.1", "fd00::5"])
def test_an_address_of_a_private_network_needs_the_operator(net: _Net, address: str) -> None:
    net.answers = [[PUBLIC, address]]
    with pytest.raises(ConnectionInstanceInvalidError):
        _rules().require_reachable("plants.example")
    with pytest.raises(ConnectionInstanceInvalidError):
        _call(_rules(), "plants.example")()
    assert not net.dialled
    assert _rules(private=True).require_reachable("plants.example") == "plants.example"


@pytest.mark.parametrize(
    "address",
    [
        "169.254.169.254",
        "fe80::1",
        "0.0.0.0",
        "224.0.0.1",
        "fd00:ec2::254",
        "::1",
        "127.0.0.1",
        "127.0.0.53",
        "::ffff:127.0.0.1",
        "2002:7f00:1::",
        "64:ff9b::7f00:1",
    ],
)
def test_no_setting_opens_the_addresses_of_the_infrastructure_or_of_the_own_machine(net: _Net, address: str) -> None:
    net.answers = [[address]]
    for act in (
        lambda: _rules(private=True).require_reachable("plants.example"),
        _call(_rules(private=True), "plants.example"),
    ):
        with pytest.raises(ConnectionInstanceInvalidError):
            act()
    assert not net.dialled


@pytest.mark.parametrize("name", ["localhost", "LOCALHOST.", "mastodon.localhost", "127.0.0.1", "127.8.9.1"])
def test_the_own_machine_is_no_server_whatever_the_operator_allows(net: _Net, name: str) -> None:
    with pytest.raises(ConnectionInstanceInvalidError):
        _rules(private=True).domain(name)
    assert not net.looked_up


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

    monkeypatch.setattr(instance_http, "pinned_async_transport", lambda _policy: httpx.MockTransport(record))
    return asked


def test_a_redirect_is_not_followed(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = _answering(monkeypatch, lambda _: httpx.Response(302, headers={"location": "https://other.example/"}))
    with pytest.raises(ConnectionInstanceUnreachableError):
        _call(_rules(), "plants.example")()
    assert asked == ["GET https://plants.example/api/v2/instance"]


class _Dribble(httpx.AsyncByteStream):
    async def __aiter__(self) -> AsyncIterator[bytes]:
        for _ in range(100):
            await asyncio.sleep(0.02)
            yield b"x"


def test_an_answer_that_is_too_long_or_too_slow_is_given_up(monkeypatch: pytest.MonkeyPatch) -> None:
    _answering(monkeypatch, lambda _: httpx.Response(200, stream=httpx.ByteStream(b"x" * (2 * 1024 * 1024 + 1))))
    with pytest.raises(ConnectionInstanceUnreachableError):
        _call(_rules(), "plants.example")()
    _answering(monkeypatch, lambda _: httpx.Response(200, stream=_Dribble()))
    monkeypatch.setattr(instance_http, "_MAX_SECONDS", 0.2)
    with pytest.raises(ConnectionInstanceUnreachableError):
        _call(_rules(), "plants.example")()


@pytest.mark.parametrize("coding", ["gzip", "GZIP", "br", "identity, gzip"])
def test_a_compressed_answer_is_refused_and_never_unpacked(monkeypatch: pytest.MonkeyPatch, coding: str) -> None:
    asked_for: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked_for.append(request.headers["accept-encoding"])
        return httpx.Response(200, headers={"content-encoding": coding}, stream=httpx.ByteStream(packed))

    plain = b"\0" * (64 * 1024 * 1024)
    packed = gzip.compress(plain)
    assert len(packed) < 100_000
    _answering(monkeypatch, answer)
    with pytest.raises(ConnectionInstanceUnreachableError):
        SocialInstanceHttp(_rules()).request("GET", "plants.example", "/x", headers={"Accept-Encoding": "gzip"})
    assert asked_for == ["identity"]


def test_what_is_counted_is_what_came_over_the_wire(monkeypatch: pytest.MonkeyPatch) -> None:
    _answering(monkeypatch, lambda _: httpx.Response(200, stream=httpx.ByteStream(b"x" * (2 * 1024 * 1024))))
    answer = SocialInstanceHttp(_rules()).request("GET", "plants.example", "/x")
    assert len(answer.content) == 2 * 1024 * 1024


@pytest.mark.parametrize("before", [b"", b"HTTP/1.1 200 OK\r\nX-Slow: "], ids=["nothing", "headers"])
def test_a_server_that_dribbles_its_headers_is_given_up_in_time(monkeypatch: pytest.MonkeyPatch, before: bytes) -> None:
    """Over a real socket: each byte comes well within the limit for one read, and the headers never end."""
    given_up = threading.Event()

    def serve() -> None:
        caller, _ = server.accept()
        with caller:
            caller.recv(4096)
            caller.sendall(before)
            for _ in range(200):
                if before:
                    try:
                        caller.sendall(b"a")
                    except OSError:
                        return
                if given_up.wait(0.05):
                    return

    class _ToTheServer(httpx.AsyncHTTPTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            request.url = request.url.copy_with(scheme="http", host="127.0.0.1", port=server.getsockname()[1])
            return await super().handle_async_request(request)

    monkeypatch.setattr(instance_http, "pinned_async_transport", lambda _policy: _ToTheServer())
    monkeypatch.setattr(instance_http, "_MAX_SECONDS", 0.5)
    running = set(threading.enumerate())
    with socket.create_server(("127.0.0.1", 0)) as server:
        serving = threading.Thread(target=serve, daemon=True)
        serving.start()
        began = time.monotonic()
        with pytest.raises(ConnectionInstanceUnreachableError):
            _call(_rules(), "plants.example")()
        took = time.monotonic() - began
        given_up.set()
        serving.join(5)
    assert took < 3
    assert set(threading.enumerate()) <= running


def test_what_the_server_says_is_handed_on_also_when_it_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    body = httpx.ByteStream(b"no")
    _answering(monkeypatch, lambda _: httpx.Response(401, headers={"x-ratelimit-remaining": "3"}, stream=body))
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


def test_more_servers_than_look_ups_at_once_are_all_asked(net: _Net, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ending many accounts must not fill the look-ups itself: the one too many is refused, and never asked again."""
    answer = net._look_up

    def slowly(host: str, *args: object, **kwargs: object) -> list:
        time.sleep(0.03)
        return answer(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", slowly)
    service = object.__new__(SocialConnectionService)
    reached: list[str] = []

    def withdraw(connection: SimpleNamespace) -> bool:
        with pytest.raises(ConnectionInstanceUnreachableError):
            _call(_rules(), connection.instance_domain)()
        reached.append(connection.instance_domain)
        return False

    monkeypatch.setattr(service, "_is_withdrawn", withdraw)
    servers = [SimpleNamespace(instance_domain=f"s{n}.example") for n in range(APPRISE_RESOLVER_WORKERS * 3)]
    service._tell_services(servers, seconds=20)
    assert len(reached) == len(servers)
    assert len(net.dialled) == len(servers)
