import hashlib
import secrets
import time
import uuid

from authlib.jose import JsonWebToken
from authlib.jose.errors import ExpiredTokenError, JoseError

from app.domain.models.auth import TokenPair, TokenPayload


class TokenEngine:
    """Pure logic for JWT access tokens and refresh token generation."""

    def __init__(self, secret_key: str, algorithm: str = "HS256") -> None:
        self._secret_key = secret_key
        self._algorithm = algorithm
        # Bind decode/encode to a single-algorithm allowlist (SEC-B1): the
        # instance rejects any token whose header ``alg`` is not the configured
        # one (e.g. ``none`` / a swapped asymmetric alg), closing the
        # algorithm-confusion surface instead of trusting the token header.
        self._jwt = JsonWebToken([algorithm])

    def create_access_token(
        self,
        user_key: str,
        expire_minutes: int = 15,
        tenant_roles: dict[str, str] | None = None,
        is_platform_admin: bool = False,
        *,
        generation: int = 0,
        session_id: str | None = None,
    ) -> TokenPair:
        """Mint an access token.

        ``generation`` is the account's ``access_token_generation`` and travels as
        ``gen``; ``session_id`` is the refresh-token family and travels as ``sid``
        (#2116). The resolver refuses a token whose ``gen`` is not the account's.
        """
        now = int(time.time())
        payload: dict[str, object] = {
            "sub": user_key,
            "tenant_roles": tenant_roles or {},
            "is_platform_admin": is_platform_admin,
            "exp": now + (expire_minutes * 60),
            "iat": now,
            "jti": str(uuid.uuid4()),
            "type": "access",
            "gen": generation,
        }
        if session_id is not None:
            payload["sid"] = session_id
        header = {"alg": self._algorithm}
        token = self._jwt.encode(header, payload, self._secret_key)
        return TokenPair(
            access_token=token.decode("utf-8") if isinstance(token, bytes) else str(token),
            expires_in=expire_minutes * 60,
        )

    def decode_access_token(self, token: str) -> TokenPayload:
        """Decode and validate a JWT access token. Raises on invalid/expired."""
        try:
            claims = self._jwt.decode(token, self._secret_key)
            claims.validate()
        except ExpiredTokenError as e:
            raise ValueError("Token has expired.") from e
        except (JoseError, ValueError, KeyError) as e:
            # ``JoseError`` is the authlib base for DecodeError / BadSignatureError
            # / InvalidClaimError / UnsupportedAlgorithmError (alg=none). Catch it
            # (plus ValueError/KeyError) instead of a bare ``Exception`` so genuine
            # programming errors are not masked as "Invalid token.".
            raise ValueError("Invalid token.") from e

        # SEC-B2: only access tokens grant API access — a refresh/session token
        # (or any token minted with a different ``type``) must be rejected here.
        if claims.get("type") != "access":
            raise ValueError("Invalid token type.")

        return TokenPayload(
            sub=claims["sub"],
            tenant_roles=claims.get("tenant_roles", {}),
            is_platform_admin=claims.get("is_platform_admin", False),
            exp=claims["exp"],
            iat=claims["iat"],
            jti=claims["jti"],
            type=claims["type"],
            gen=claims.get("gen", 0),
            sid=claims.get("sid"),
        )

    def signed_platform_admin_claim(self, token: str, *, max_age_seconds: int) -> bool:
        """Whether *token* is an access token this installation signed, claiming platform admin, at most
        *max_age_seconds* old — its expiry deliberately **not** checked.

        Only for a pre-filter that decides which body ceiling applies before the body is parsed (SEC-001 of the
        #3140 review): an admin whose 15-minute token just expired must reach the route and get its ``401`` (the
        client refreshes and retries), not a ``413`` that names a size the archive does not have. Never an
        authorisation: :meth:`decode_access_token` with its expiry stays the only one.
        """
        try:
            claims = self._jwt.decode(token, self._secret_key)
        except JoseError, ValueError, KeyError:
            return False
        issued = claims.get("iat")
        if claims.get("type") != "access" or not isinstance(issued, int) or isinstance(issued, bool):
            return False
        return claims.get("is_platform_admin") is True and issued >= int(time.time()) - max_age_seconds

    def create_refresh_token(self) -> tuple[str, str]:
        """Generate a random refresh token. Returns (raw_token, token_hash)."""
        raw = secrets.token_urlsafe(64)
        hashed = self.hash_token(raw)
        return raw, hashed

    @staticmethod
    def hash_token(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()
