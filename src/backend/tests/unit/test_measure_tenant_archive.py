"""#3140 (F-15 acceptance-1) — the measuring script of the manual 500 MiB run reports what the run records.

The run itself is manual (runbook "Handlauf mit rund 500 MiB"); this pins that the script counts every file
of the archive, measures ``manifest.json`` against the reader's own limit and gives the reader's verdict.
"""

from __future__ import annotations

import io
import os
from pathlib import Path

import pytest

from app.domain.engines.tenant_export_engine import MAX_TENANT_JSON_BYTES, TenantArchiveWriter
from scripts.measure_tenant_archive import main, measure


def _archive(path: Path, *, objects: int, object_bytes: int = 1024) -> Path:
    buffer = io.BytesIO()
    writer = TenantArchiveWriter(buffer, max_bytes=None)
    writer.write_json("tenant.json", {"name": "Garden"})
    writer.write_lines("collections/sites.jsonl", [[{"_key": "s1", "tenant_key": "t-src"}]])
    writer.write_lines("members.jsonl", [[{"user_key": "u1", "role": "lead"}]])
    for i in range(objects):
        writer.write_object(f"plant/2026/11/p{i}.jpg", os.urandom(object_bytes))
    writer.finish({"format": "kamerplanter-tenant-export/1", "source_tenant_key": "t-src"})
    path.write_bytes(buffer.getvalue())
    return path


def test_every_file_and_the_manifest_are_measured_against_the_readers_limits(tmp_path: Path) -> None:
    figures = measure(_archive(tmp_path / "garden.zip", objects=3))

    assert figures["entries"]["value"] == 3 + 4  # three photos, tenant.json, sites, members, manifest
    assert figures["objects"] == 3 and figures["objects_bytes"] == 3 * 1024
    assert figures["manifest_bytes"]["limit"] == MAX_TENANT_JSON_BYTES
    assert 0 < figures["manifest_bytes"]["value"] < MAX_TENANT_JSON_BYTES
    assert figures["rows_total"]["value"] == 2
    assert figures["reader"] == "accepted"


def test_a_refused_archive_is_named_and_exits_non_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.domain.engines.tenant_export_engine as engine

    monkeypatch.setattr(engine, "MAX_ARCHIVE_ENTRIES", 5)
    path = _archive(tmp_path / "garden.zip", objects=3)

    assert measure(path)["reader"].startswith("refused: IMPORT_FORMAT_UNSUPPORTED")
    assert main([str(path), "--json"]) == 1


def test_no_part_is_read_when_the_directory_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """SEC-006 of the #3140 review — the directory bounds come first; a crafted archive is not decompressed."""
    import zipfile

    import app.domain.engines.tenant_export_engine as engine

    monkeypatch.setattr(engine, "MAX_ARCHIVE_ENTRIES", 5)
    path = _archive(tmp_path / "garden.zip", objects=3)

    def no_read(*_: object, **__: object) -> bytes:
        raise AssertionError("a part was decompressed")

    monkeypatch.setattr(zipfile.ZipFile, "read", no_read)
    monkeypatch.setattr(zipfile.ZipFile, "open", no_read)

    figures = measure(path)

    assert figures["reader"].startswith("refused: IMPORT_FORMAT_UNSUPPORTED")
    assert figures["rows_total"]["value"] == 0


def test_the_entry_bound_is_the_imports_object_limit(tmp_path: Path) -> None:
    """The verdict matches the import: an object above ``STORAGE_MAX_FILE_SIZE_MB`` is refused as the import would."""
    from app.config.settings import Settings
    from scripts.measure_tenant_archive import import_entry_bytes

    path = _archive(tmp_path / "garden.zip", objects=1, object_bytes=4096)

    assert import_entry_bytes(Settings(storage_max_file_size_mb=7)) == 7 * 1024 * 1024
    assert measure(path, max_entry_bytes=4096)["reader"] == "accepted"
    assert "an entry unpacks beyond the limit of 4095 bytes" in measure(path, max_entry_bytes=4095)["reader"]
