"""The protocols in ``app.common.jose`` against the installed authlib.

The boundary states authlib's shapes with ``cast``, which asserts and does not
check. Every member a protocol names is exercised here, so a library release
that renames or reshapes one fails in this file and not at a login.
"""

import time

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.common.jose import ExpiredTokenError, JoseError, import_jwk, jwk_set, jwt_codec

_SECRET = "s" * 32


def test_codec_encodes_to_bytes_and_decodes_to_validatable_claims() -> None:
    codec = jwt_codec(["HS256"])
    now = int(time.time())

    token = codec.encode({"alg": "HS256"}, {"sub": "u1", "exp": now + 60}, _SECRET)
    assert isinstance(token, bytes)

    claims = codec.decode(token.decode("utf-8"), _SECRET)
    claims.validate()
    assert claims["sub"] == "u1"
    assert claims.get("missing") is None
    assert claims.get("missing", 7) == 7
    assert set(claims.keys()) == {"sub", "exp"}
    assert dict(claims) == {"sub": "u1", "exp": now + 60}


def test_validate_raises_the_exported_error_for_an_expired_token() -> None:
    codec = jwt_codec(["HS256"])
    token = codec.encode({"alg": "HS256"}, {"sub": "u1", "exp": int(time.time()) - 60}, _SECRET)

    claims = codec.decode(token.decode("utf-8"), _SECRET)
    with pytest.raises(ExpiredTokenError):
        claims.validate()
    assert issubclass(ExpiredTokenError, JoseError)


def test_codec_rejects_an_algorithm_it_was_not_created_with() -> None:
    token = jwt_codec(["HS256"]).encode({"alg": "HS256"}, {"sub": "u1"}, _SECRET)

    with pytest.raises(JoseError):
        jwt_codec(["HS512"]).decode(token.decode("utf-8"), _SECRET)


def test_imported_key_has_a_kid_and_a_key_set_verifies_a_signature() -> None:
    private = ec.generate_private_key(ec.SECP256R1())
    pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    numbers = private.public_key().public_numbers()

    def b64(value: int) -> str:
        import base64

        return base64.urlsafe_b64encode(value.to_bytes(32, "big")).rstrip(b"=").decode()

    key = import_jwk({"kty": "EC", "crv": "P-256", "kid": "k1", "x": b64(numbers.x), "y": b64(numbers.y)})
    assert key.kid == "k1"

    keys = jwk_set([key])
    assert [k.kid for k in keys.keys] == ["k1"]

    token = jwt_codec(["ES256"]).encode({"alg": "ES256", "kid": "k1"}, {"sub": "u1"}, pem)
    assert jwt_codec(["ES256"]).decode(token.decode("utf-8"), keys)["sub"] == "u1"


def test_import_rejects_what_is_no_key() -> None:
    with pytest.raises((JoseError, ValueError, KeyError, TypeError, AttributeError)):
        import_jwk({"kty": "nonsense"})
