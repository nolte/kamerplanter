"""Which server of a foreign service an account may live on (REQ-055 PS-MAS-010, PS-SEC-005; F-46)."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.common.exceptions import (
    ConnectionInstanceBlockedError,
    ConnectionInstanceInvalidError,
    ConnectionInstanceUnreachableError,
    ValidationError,
)
from app.common.link_url import ascii_host
from app.common.url_safety import AddressPolicy, resolved_addresses, social_address_policy

#: Part of the key of ``social_provider_apps``; ArangoDB keys are at most 254 bytes long.
MAX_DOMAIN_LENGTH = 200
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
#: A resolver reads a name that ends in a number as an IPv4 address, however it is written.
_LAST_LABEL = re.compile(r"[a-z](?:[a-z0-9-]*[a-z0-9])?")


@dataclass(frozen=True)
class SocialInstanceRules:
    """The operator's rules. ``allowed`` and ``denied`` name servers, each for itself and its subdomains."""

    allowed: frozenset[str] = frozenset()
    denied: frozenset[str] = frozenset()
    allow_private: bool = False

    @classmethod
    def of(cls, *, allowlist: str, denylist: str, allow_private: bool) -> SocialInstanceRules:
        """From the comma-separated settings. A name that is none is an error: a typo must not unblock a server."""
        return cls(allowed=_names(allowlist), denied=_names(denylist), allow_private=allow_private)

    def domain(self, instance: str) -> str:
        """The name of the server, normalised. Without any network access.

        Raises:
            ConnectionInstanceInvalidError: Not the name of a server that is reached over ``https``.
            ConnectionInstanceBlockedError: The operator does not allow this server.
        """
        domain = _host_name(instance, allow_private=self.allow_private)
        if domain is None or _is_this_machine(domain):
            raise ConnectionInstanceInvalidError
        if _is_named(domain, self.denied) or (self.allowed and not _is_named(domain, self.allowed)):
            raise ConnectionInstanceBlockedError
        return domain

    def require_reachable(self, instance: str) -> str:
        """:meth:`domain`, and its addresses as of now are ones the rules allow.

        For an early answer only: each request resolves and judges anew when it connects (``SocialInstanceHttp``).
        """
        domain = self.domain(instance)
        try:
            self.address_policy()(domain, resolved_addresses(domain))
        except OSError:
            raise ConnectionInstanceUnreachableError from None
        except ValidationError:
            raise ConnectionInstanceInvalidError from None
        return domain

    def address_policy(self) -> AddressPolicy:
        return social_address_policy(allow_private=self.allow_private)


def _is_this_machine(domain: str) -> bool:
    """By its name or as an address: refused before anything is looked up, whatever the operator allows."""
    return _is_named(domain, frozenset({"localhost"})) or (
        domain.startswith("127.") and domain.replace(".", "").isdigit()
    )


def _names(setting: str) -> frozenset[str]:
    names: set[str] = set()
    for entry in filter(None, map(str.strip, setting.split(","))):
        name = _host_name(entry, allow_private=True)
        if name is None:
            raise ValueError(f"{entry!r} is not the name of a server")
        names.add(name)
    return frozenset(names)


def _is_named(domain: str, names: frozenset[str]) -> bool:
    return any(domain == name or domain.endswith(f".{name}") for name in names)


def _host_name(instance: str, *, allow_private: bool) -> str | None:
    """``mastodon.example``, or ``https://mastodon.example/``, as a lower-case ASCII name.

    An IPv4 address or a name without a dot is a server of the operator's own network.
    """
    text = instance.strip()
    try:
        parts = urlsplit(text if "://" in text else f"https://{text}")
        bare = parts.port is None and parts.path in ("", "/") and not parts.query and not parts.fragment
        host = (parts.hostname or "").removesuffix(".")
    except ValueError:
        return None
    if parts.scheme != "https" or not bare or "@" in parts.netloc or not host:
        return None
    try:
        address = ipaddress.IPv4Address(host).compressed
    except ValueError:
        address = None
    if address is not None:
        return address if allow_private else None
    name = ascii_host(host)
    labels = name.split(".") if name else []
    if name is None or len(name) > MAX_DOMAIN_LENGTH or len(labels) < (1 if allow_private else 2):
        return None
    return name if all(map(_LABEL.fullmatch, labels)) and _LAST_LABEL.fullmatch(labels[-1]) else None
