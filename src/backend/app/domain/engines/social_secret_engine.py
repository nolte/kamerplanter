"""The key of the secrets of linked accounts (REQ-055 PS-SEC-002, PS-SEC-039; F-46).

Apart from :class:`~app.domain.engines.encryption_engine.EncryptionEngine`, which hands plain text through in both
directions while no key is set and when a stored value is older than the encryption. Neither may happen here: these
secrets act in the name of somebody's account at a foreign service, and none of them was ever stored in plain text.
"""

from __future__ import annotations

import base64

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.domain.engines.encryption_engine import SecretKeyMismatchError, is_fernet_token, is_usable_fernet_key

_PURPOSE = b"kp-social-v1"


def _keys(fernet_key: str, social_fernet_key: str) -> list[str]:
    """The keys of these secrets, the one that encrypts first; empty when one that is set cannot be used.

    ``SOCIAL_FERNET_KEY`` names one or several. The one derived from ``FERNET_KEY`` comes after them, so that what it
    encrypted stays readable until the nightly run has renewed it.
    """
    own = [key.strip() for key in social_fernet_key.split(",") if key.strip()]
    if not all(map(is_usable_fernet_key, own)):
        return []
    if is_usable_fernet_key(fernet_key):
        own.append(_derived(fernet_key))
    elif fernet_key:
        return []
    return own


def _derived(fernet_key: str) -> str:
    material = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=_PURPOSE).derive(
        base64.urlsafe_b64decode(fernet_key)
    )
    return base64.urlsafe_b64encode(material).decode()


def social_key_is_usable(fernet_key: str, social_fernet_key: str) -> bool:
    """Whether the configuration names a key for these secrets; both start gates ask this (PS-NFR-011)."""
    return bool(_keys(fernet_key, social_fernet_key))


def social_key_is_apart(fernet_key: str, social_fernet_key: str) -> bool:
    """Whether ``SOCIAL_FERNET_KEY`` leaves ``FERNET_KEY`` out: with it, one key would open both kinds of secrets."""
    keys = _keys(fernet_key, social_fernet_key)
    return base64.urlsafe_b64decode(fernet_key) not in map(base64.urlsafe_b64decode, keys)


class SocialSecretEngine:
    """Encrypts and opens them. Built without a usable key it refuses both, so that whatever needs no secret works."""

    def __init__(self, fernet_key: str, social_fernet_key: str = "") -> None:
        ciphers = [Fernet(key) for key in _keys(fernet_key, social_fernet_key)]
        self._all = MultiFernet(ciphers) if ciphers else None
        self._newest = ciphers[0] if ciphers else None

    def encrypt(self, secret: str) -> str:
        if self._all is None:
            raise SecretKeyMismatchError("There is no usable key for the secrets of linked accounts.")
        return self._all.encrypt(secret.encode()).decode()

    def decrypt(self, stored: str) -> str:
        if self._all is None:
            raise SecretKeyMismatchError("There is no usable key for the secrets of linked accounts.")
        if not is_fernet_token(stored):
            raise SecretKeyMismatchError("A stored secret of a linked account is not encrypted.")
        try:
            return self._all.decrypt(stored.encode()).decode()
        except InvalidToken:
            raise SecretKeyMismatchError(
                "A stored secret of a linked account cannot be opened with the configured keys."
            ) from None

    def renewed(self, stored: str) -> str | None:
        """``stored`` under the newest key, or ``None`` when it already is."""
        if self._newest is not None and is_fernet_token(stored):
            try:
                self._newest.decrypt(stored.encode())
            except InvalidToken:
                pass
            else:
                return None
        return self.encrypt(self.decrypt(stored))
