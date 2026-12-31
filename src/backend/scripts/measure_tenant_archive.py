#!/usr/bin/env python
"""Measure a tenant archive against the import's reading limits (REQ-056 §8.3 v1.9, #3140, feature F-15).

**Read-only.** Opens one archive a tenant export wrote (``kamerplanter-tenant-export/2``) and reports what
the manual run with about 500 MiB (runbook ``docs/de/deployment/tenant-export-import.md``, "Handlauf mit
rund 500 MiB") has to record: the archive's size, the number of files (every entry, so every file a photo
contributes), the size of ``manifest.json`` against its 1 MiB limit, the unpacked total and the document
bytes against theirs, the rows per part, the highest compression ratio and the longest line. The limits are
the reader's own constants, imported from ``app.domain.engines.tenant_export_engine``, never restated.

First the ZIP directory is checked with the reader's own bounds (:func:`check_tenant_archive_directory`):
a part is decompressed only when the directory passes, so a crafted archive cannot make this script read
more than the import would. Finally the archive goes through :func:`read_tenant_archive` with the import's
defaults and the import's per-entry bound (``STORAGE_MAX_FILE_SIZE_MB``, as the import service passes it),
objects streamed: ``accepted`` means this installation's archive reader takes it (the object check and the
catalogue are the installation's and not measured here).

## Usage

    cd src/backend && uv run python -m scripts.measure_tenant_archive /path/to/garden.zip [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

from app.config.settings import Settings
from app.domain.engines.tenant_export_engine import (
    CATALOGUE_NAME,
    COLLECTIONS_DIR,
    EDGES_DIR,
    MANIFEST_NAME,
    MAX_ARCHIVE_ENTRIES,
    MAX_COMPRESSION_RATIO,
    MAX_DOCUMENT_BYTES,
    MAX_LINE_BYTES,
    MAX_ROWS,
    MAX_ROWS_PER_PART,
    MAX_TENANT_JSON_BYTES,
    MAX_UNCOMPRESSED_BYTES,
    MEMBERS_NAME,
    OBJECTS_DIR,
    TenantArchiveError,
    check_tenant_archive_directory,
    is_timeseries_part,
    read_tenant_archive,
)

_MIB = 1024 * 1024


def import_entry_bytes(settings: Settings | None = None) -> int:
    """The per-entry bound the import passes to the reader: the stored-object ceiling (``STORAGE_MAX_FILE_SIZE_MB``)."""
    return (settings or Settings()).storage_max_file_size_mb * _MIB


def measure(path: Path, *, max_entry_bytes: int | None = None) -> dict[str, Any]:
    """The figures of one archive, each beside the limit the import reads it against.

    The parts are decompressed (rows, longest line) only when the ZIP directory passes the reader's bounds.
    """
    entry_bytes = import_entry_bytes() if max_entry_bytes is None else max_entry_bytes
    directory_refusal: str | None = None
    try:
        with path.open("rb") as handle:
            check_tenant_archive_directory(handle, max_entry_bytes=entry_bytes)
    except TenantArchiveError as exc:
        directory_refusal = f"refused: {exc.code}: {exc}"
    with zipfile.ZipFile(path) as archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        read = [info for info in infos if not is_timeseries_part(info.filename)]
        objects = [info for info in read if info.filename.startswith(OBJECTS_DIR)]
        documents = [info for info in read if not info.filename.startswith(OBJECTS_DIR)]
        rows: dict[str, int] = {}
        longest_line = 0
        for info in documents if directory_refusal is None else []:
            name = info.filename
            if not (name.startswith((COLLECTIONS_DIR, EDGES_DIR)) or name in (CATALOGUE_NAME, MEMBERS_NAME)):
                continue
            data = archive.read(name)
            lines = [line for line in data.splitlines() if line.strip()]
            rows[name] = len(lines)
            longest_line = max([longest_line, *(len(line) for line in lines)])
        ratios = [
            info.file_size / max(info.compress_size, 1) for info in infos if info.file_size > _MIB
        ]  # the reader checks the ratio of every entry (timeseries/ too) only above 1 MiB unpacked
        manifest = next((info for info in infos if info.filename == MANIFEST_NAME), None)
    if directory_refusal is not None:
        verdict = directory_refusal
    else:
        try:
            with path.open("rb") as handle:
                read_tenant_archive(handle, max_entry_bytes=entry_bytes, keep_objects=False)
            verdict = "accepted"
        except TenantArchiveError as exc:
            verdict = f"refused: {exc.code}: {exc}"
    return {
        "archive_bytes": path.stat().st_size,
        "entries": {"value": len(infos), "limit": MAX_ARCHIVE_ENTRIES},
        "objects": len(objects),
        "objects_bytes": sum(info.file_size for info in objects),
        "manifest_bytes": {"value": manifest.file_size if manifest else None, "limit": MAX_TENANT_JSON_BYTES},
        "manifest_bytes_per_entry": round(manifest.file_size / max(len(infos), 1)) if manifest else None,
        "unpacked_bytes": {"value": sum(info.file_size for info in read), "limit": MAX_UNCOMPRESSED_BYTES},
        "document_bytes": {"value": sum(info.file_size for info in documents), "limit": MAX_DOCUMENT_BYTES},
        "rows_total": {"value": sum(rows.values()), "limit": MAX_ROWS},
        "rows_largest_part": {"value": max(rows.values(), default=0), "limit": MAX_ROWS_PER_PART},
        "longest_line_bytes": {"value": longest_line, "limit": MAX_LINE_BYTES},
        "highest_compression_ratio": {"value": round(max(ratios, default=0.0), 1), "limit": MAX_COMPRESSION_RATIO},
        "reader": verdict,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("archive", type=Path, help="the downloaded tenant archive (.zip)")
    parser.add_argument("--json", action="store_true", help="print the figures as one JSON object")
    args = parser.parse_args(argv)
    figures = measure(args.archive)
    if args.json:
        sys.stdout.write(json.dumps(figures, indent=2) + "\n")
    else:
        for name, value in figures.items():
            if isinstance(value, dict):
                sys.stdout.write(f"{name:28} {value['value']!s:>14}  (limit {value['limit']})\n")
            else:
                sys.stdout.write(f"{name:28} {value!s:>14}\n")
    return 0 if figures["reader"] == "accepted" else 1


if __name__ == "__main__":
    raise SystemExit(main())
