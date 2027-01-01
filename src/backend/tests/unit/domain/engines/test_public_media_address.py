"""REQ-055 PS-PRI-014, F-41 - the address of a public picture: nobody but the server can read or make one."""

from __future__ import annotations

import base64
import string

import pytest

from app.common import dependencies
from app.config.constants import DEFAULT_JWT_SECRET_KEY
from app.domain.engines.public_media_address_engine import PublicImage, PublicMediaAddressEngine

ENGINE = PublicMediaAddressEngine("a-secret-of-this-installation")
IMAGE = PublicImage(identity_key="48213", publication_epoch=3, attachment_id="att_4711", size=512)


def test_an_address_leads_back_to_its_picture_and_is_the_same_every_time() -> None:
    address = ENGINE.address_of(IMAGE)
    assert ENGINE.image_at(address) == IMAGE
    assert ENGINE.address_of(IMAGE) == address
    assert set(address) <= set(string.ascii_letters + string.digits + "-_")


def test_every_part_changes_the_address() -> None:
    images = [
        IMAGE,
        PublicImage("48214", 3, "att_4711", 512),
        PublicImage("48213", 4, "att_4711", 512),
        PublicImage("48213", 3, "att_4712", 512),
        PublicImage("48213", 3, "att_4711", 1280),
    ]
    assert len({ENGINE.address_of(image)[:20] for image in images}) == len(images)


def test_it_says_nothing_readable_and_not_how_long_the_keys_are() -> None:
    raw = base64.urlsafe_b64decode(ENGINE.address_of(IMAGE) + "==")
    for part in (b"48213", b"att_", b"4711", b"512", b"_key"):
        assert part not in raw
    assert len(ENGINE.address_of(IMAGE)) == len(ENGINE.address_of(PublicImage("1", 12, "2", 1280)))


def test_an_altered_address_opens_nothing() -> None:
    address = ENGINE.address_of(IMAGE)
    for place in range(0, len(address) - 1, 7):
        other = "A" if address[place] != "A" else "B"
        assert ENGINE.image_at(f"{address[:place]}{other}{address[place + 1 :]}") is None
    assert ENGINE.image_at(address[:-4]) is None
    assert ENGINE.image_at(f"{address}AAAA") is None
    assert PublicMediaAddressEngine("another-secret").image_at(address) is None


@pytest.mark.parametrize(
    "garbage", ["", "x", "%", "ä" * 40, "A" * 31, "A" * 64, "A" * 100_000, "../../etc/passwd", "a b"]
)
def test_what_is_no_address_opens_nothing(garbage) -> None:
    assert ENGINE.image_at(garbage) is None


def test_one_picture_has_one_address() -> None:
    """A spelling that decodes to the same bytes would be a second address for one picture, and a second cache entry."""
    address = ENGINE.address_of(IMAGE)
    assert ENGINE.image_at(f"{address}=") is None
    assert ENGINE.image_at(f" {address}") is None
    assert ENGINE.image_at(f"{address[:5]}!{address[5:]}") is None


def test_without_a_secret_there_is_no_engine() -> None:
    with pytest.raises(ValueError, match="secret"):
        PublicMediaAddressEngine("")


@pytest.mark.parametrize("secret", ["", DEFAULT_JWT_SECRET_KEY])
def test_an_installation_without_a_secret_of_its_own_makes_no_addresses(monkeypatch, secret) -> None:
    monkeypatch.setattr(dependencies.settings, "jwt_secret_key", "a-secret-of-its-own")
    assert dependencies.get_public_media_addresses() is not None
    monkeypatch.setattr(dependencies.settings, "jwt_secret_key", secret)
    assert dependencies.get_public_media_addresses() is None
