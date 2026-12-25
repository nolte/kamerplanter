"""Typed boundary around ``authlib.jose`` — the one module under ``app/`` that imports it.

authlib's JOSE classes carry no annotations. Since 1.10.0 the package ships a
``py.typed`` marker, so mypy reads it and reports every call into it as a call
to an untyped function. Instead of one suppression per call site, the shapes
this application relies on are stated once, here, as protocols; the engines
import from this module and never from ``authlib`` directly.

A ``cast`` asserts and does not check. What keeps the protocols honest is
``tests/unit/common/test_jose.py``, which runs every member named here against
the installed library.
"""

from collections.abc import Callable, Iterable, Sequence
from typing import Any, Protocol, cast

from authlib.jose import JsonWebKey as _JsonWebKey
from authlib.jose import JsonWebToken as _JsonWebToken
from authlib.jose import KeySet as _KeySet
from authlib.jose.errors import ExpiredTokenError, JoseError

__all__ = [
    "ExpiredTokenError",
    "JoseError",
    "Jwk",
    "JwkSet",
    "JwtClaims",
    "JwtCodec",
    "import_jwk",
    "jwk_set",
    "jwt_codec",
]


class Jwk(Protocol):
    """One imported key."""

    @property
    def kid(self) -> str | None: ...


class JwkSet(Protocol):
    """A set of keys a token signature is verified against."""

    @property
    def keys(self) -> Sequence[Jwk]: ...


class JwtClaims(Protocol):
    """The decoded payload: a mapping whose registered claims are checked by :meth:`validate`."""

    def validate(self) -> None: ...

    def get(self, key: str, default: Any = None, /) -> Any: ...

    def keys(self) -> Iterable[str]: ...

    def __getitem__(self, key: str, /) -> Any: ...


class JwtCodec(Protocol):
    """Encodes and decodes compact JWTs for the algorithms it was created with — and no other."""

    # ``dict``, not ``Mapping``: authlib writes into both (``typ``, ``kid``, datetime claims).
    def encode(self, header: dict[str, Any], payload: dict[str, Any], key: str) -> bytes: ...

    def decode(self, s: str, key: str | JwkSet) -> JwtClaims: ...


_new_codec = cast("Callable[[list[str]], JwtCodec]", _JsonWebToken)
_import_key = cast("Callable[[Any], Jwk]", _JsonWebKey.import_key)
_new_key_set = cast("Callable[[list[Jwk]], JwkSet]", _KeySet)


def jwt_codec(algorithms: Sequence[str]) -> JwtCodec:
    """A codec that accepts exactly *algorithms*; a token whose header names another is rejected."""
    return _new_codec(list(algorithms))


def import_jwk(entry: Any) -> Jwk:
    """Import one JWK (a ``dict`` from a JWKS document).

    Raises on an unknown ``kty`` or missing required fields. Key material may be parsed only on
    first use, and symmetric (``oct``) keys import too — a caller that must not accept them
    filters on ``kty`` itself.
    """
    return _import_key(entry)


def jwk_set(keys: Sequence[Jwk]) -> JwkSet:
    """Bundle imported keys into the set a decode verifies against."""
    return _new_key_set(list(keys))
