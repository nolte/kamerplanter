"""Shared image fixtures for the storage-engine tests."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from tests.support.images_with_capture_data import XMP_MARKER, gps_exif


def _make_image(fmt: str, *, size: tuple[int, int] = (640, 480), exif: bytes | None = None, **params) -> bytes:
    img = Image.new("RGB", size, color=(120, 200, 80))
    buffer = io.BytesIO()
    if exif is not None:
        img.save(buffer, format=fmt, exif=exif, **params)
    else:
        img.save(buffer, format=fmt, **params)
    return buffer.getvalue()


@pytest.fixture
def jpeg_with_gps() -> bytes:
    """A JPEG carrying EXIF GPS coordinates, device tags and capture time.

    The GPS IFD holds an actual position (Berlin), not just the N/E reference
    letters — a rendition that leaked only the refs but not the coordinates
    would otherwise pass a weaker test while still being a location disclosure.
    """
    return _make_image("JPEG", exif=gps_exif().tobytes())


@pytest.fixture
def png_with_gps() -> bytes:
    """A PNG carrying the same EXIF block in an ``eXIf`` chunk."""
    return _make_image("PNG", exif=gps_exif().tobytes())


@pytest.fixture
def webp_with_gps() -> bytes:
    """A WEBP carrying EXIF *and* XMP — the source format is also a thumbnail target."""
    return _make_image("WEBP", exif=gps_exif().tobytes(), xmp=XMP_MARKER)


@pytest.fixture
def plain_jpeg() -> bytes:
    return _make_image("JPEG")


@pytest.fixture
def plain_png() -> bytes:
    return _make_image("PNG")


@pytest.fixture
def plain_webp() -> bytes:
    return _make_image("WEBP")
