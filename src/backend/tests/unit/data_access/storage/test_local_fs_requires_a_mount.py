"""#3522 — the published image saves nothing where it would be lost with the container."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from app.data_access.storage import local_fs_adapter
from app.data_access.storage.local_fs_adapter import LocalFsStorageAdapter, _lies_on_a_mount

LINE = "36 35 98:0 /x {} rw,noatime master:1 - ext4 /dev/root rw"


async def _bytes() -> AsyncIterator[bytes]:
    yield b"x"


def _adapter(root: Path, *, require_mount: bool) -> LocalFsStorageAdapter:
    return LocalFsStorageAdapter(
        root=str(root),
        public_base_url="",
        signing_secret="x" * 32,
        max_object_size_bytes=1024,
        require_mount=require_mount,
    )


@pytest.mark.parametrize(
    ("mounted", "expected"),
    [
        (["/", "/data/attachments"], True),
        (["/", "/data"], True),
        (["/", "/proc"], False),
        (["/", "/data/attachments-old"], False),
        (["/", "/data/attachments/t"], False),
    ],
)
def test_what_counts_as_a_mount(tmp_path: Path, mounted: list[str], expected: bool) -> None:
    listing = tmp_path / "mountinfo"
    listing.write_text("\n".join(LINE.format(place) for place in mounted), encoding="utf-8")
    assert _lies_on_a_mount(Path("/data/attachments"), listing) is expected


def test_a_space_in_the_place(tmp_path: Path) -> None:
    listing = tmp_path / "mountinfo"
    listing.write_text(LINE.format("/my\\040photos"), encoding="utf-8")
    assert _lies_on_a_mount(Path("/my photos/store"), listing) is True


def test_without_a_list_nothing_is_refused(tmp_path: Path) -> None:
    assert _lies_on_a_mount(Path("/data/attachments"), tmp_path / "missing") is True


def test_nothing_is_saved_without_a_volume(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(local_fs_adapter, "_lies_on_a_mount", lambda _path: False)
    root = tmp_path / "store"
    adapter = _adapter(root, require_mount=True)
    with pytest.raises(PermissionError, match="No volume is mounted"):
        asyncio.run(adapter.put_object("t/a/x.txt", _bytes(), "text/plain", {}))
    assert asyncio.run(adapter.health_check())["ready"] is False
    assert not root.exists()


@pytest.mark.parametrize(("mounted", "require_mount"), [(True, True), (False, False)])
def test_with_a_volume_or_outside_the_image_it_saves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mounted: bool, require_mount: bool
) -> None:
    monkeypatch.setattr(local_fs_adapter, "_lies_on_a_mount", lambda _path: mounted)
    adapter = _adapter(tmp_path, require_mount=require_mount)
    asyncio.run(adapter.put_object("t/a/x.txt", _bytes(), "text/plain", {}))
    assert (tmp_path / "t/a/x.txt").read_bytes() == b"x"
