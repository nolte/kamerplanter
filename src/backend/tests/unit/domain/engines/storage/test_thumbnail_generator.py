"""NFR-013 §8.2 — ThumbnailGenerator unit tests."""

from __future__ import annotations

import io

from PIL import Image

from app.common.enums import AttachmentCategory
from app.domain.engines.storage.storage_key_builder import MIME_TO_EXTENSION, StorageKeyBuilder
from app.domain.engines.storage.thumbnail_generator import (
    THUMBNAIL_SIZES,
    ThumbnailGenerator,
    is_rendition_key,
    thumbnail_key,
)


class TestThumbnailGenerator:
    def setup_method(self) -> None:
        self.generator = ThumbnailGenerator()

    def test_generates_three_webp_variants(self, plain_jpeg: bytes) -> None:
        thumbs = self.generator.generate(plain_jpeg, "image/jpeg")
        assert len(thumbs) == 3
        assert [t.size for t in thumbs] == list(THUMBNAIL_SIZES)
        for thumb in thumbs:
            assert thumb.mime_type == "image/webp"
            with Image.open(io.BytesIO(thumb.data)) as img:
                assert img.format == "WEBP"

    def test_longest_edge_clamped_to_size(self, plain_jpeg: bytes) -> None:
        # source is 640x480 → longest edge must not exceed the target.
        for thumb in self.generator.generate(plain_jpeg, "image/jpeg"):
            with Image.open(io.BytesIO(thumb.data)) as img:
                assert max(img.size) <= thumb.size

    def test_never_upscales(self) -> None:
        # 64x64 source is smaller than every target → renditions stay <= source.
        small = Image.new("RGB", (64, 64), (10, 20, 30))
        buffer = io.BytesIO()
        small.save(buffer, format="PNG")
        thumbs = self.generator.generate(buffer.getvalue(), "image/png")
        for thumb in thumbs:
            with Image.open(io.BytesIO(thumb.data)) as img:
                assert max(img.size) <= 64

    def test_non_renderable_returns_empty(self) -> None:
        assert self.generator.generate(b"%PDF-1.7", "application/pdf") == []

    def test_thumbnail_key_scheme(self) -> None:
        original = "t/tenant_a/diary/2026/06/01ABCDEF.jpg"
        assert thumbnail_key(original, 128) == "t/tenant_a/diary/2026/06/01ABCDEF_t128.webp"
        assert thumbnail_key(original, 512) == "t/tenant_a/diary/2026/06/01ABCDEF_t512.webp"

    def test_every_rendition_is_recognised_by_its_place(self) -> None:
        for original in ("t/a/plant/2026/06/01ABCDEF.jpg", "t/a/plant/no-ending", "t/a/dir.with.dots/no-ending"):
            for size in THUMBNAIL_SIZES:
                assert is_rendition_key(thumbnail_key(original, size))
                assert is_rendition_key(thumbnail_key(original, size).upper())
            assert not is_rendition_key(original)

    def test_no_original_this_installation_names_itself_has_the_place_of_a_rendition(self) -> None:
        """Uploads, presigned uploads and copies all get their key here, whatever their category and type."""
        keys = [
            StorageKeyBuilder().build(tenant_key="a_t512.webp", category=category, mime_type=mime_type)
            for category in AttachmentCategory
            for mime_type in MIME_TO_EXTENSION
        ]
        assert [key for key in keys if is_rendition_key(key)] == []
