"""The address of a picture on a public plant profile (REQ-055 PS-PRI-014, R-37; F-41).

It carries what it stands for, encrypted and authenticated: only this installation can read or make one, and nothing is
stored that would have to expire. Whether the picture may be seen is decided at each request and not here.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
from dataclasses import astuple, dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESSIV

#: Keeps the key apart from everything else that is derived from the same secret; a new form gets a new number.
_LABEL = b"kamerplanter-public-media-address/1"
#: Filled up to a multiple of this, so that the length does not tell how long the keys inside are.
_BLOCK = 64
_MAX_LENGTH = 1024


@dataclass(frozen=True)
class PublicImage:
    """One picture of one profile in one size, as long as the profile's publication epoch lasts."""

    identity_key: str
    publication_epoch: int
    attachment_id: str
    size: int


class PublicMediaAddressEngine:
    """AES-SIV: the same picture always has the same address, so a browser can keep it for its ``max-age``."""

    def __init__(self, secret: str) -> None:
        if not secret:
            raise ValueError("A public picture address needs a secret of this installation.")
        self._cipher = AESSIV(hmac.new(secret.encode(), _LABEL, hashlib.sha512).digest())

    def address_of(self, image: PublicImage) -> str:
        plain = json.dumps(astuple(image), separators=(",", ":"))
        sealed = self._cipher.encrypt(plain.ljust(-(-len(plain) // _BLOCK) * _BLOCK).encode(), [_LABEL])
        return base64.urlsafe_b64encode(sealed).decode().rstrip("=")

    def image_at(self, address: str) -> PublicImage | None:
        """The picture ``address`` was made for, or ``None`` when this installation did not make it."""
        if len(address) > _MAX_LENGTH:
            return None
        try:
            sealed = base64.b64decode(address + "=" * (-len(address) % 4), altchars=b"-_", validate=True)
            plain = self._cipher.decrypt(sealed, [_LABEL])
        except (ValueError, binascii.Error, InvalidTag) as exc:  # noqa: F841
            return None
        image = PublicImage(*json.loads(plain))
        # Base64 has more than one spelling for the same bytes; only the one that was given out counts.
        return image if self.address_of(image) == address else None
