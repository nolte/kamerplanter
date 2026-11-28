#!/usr/bin/env python
"""Measure a tenant archive against the import's reading limits (REQ-056 §8.3 v1.9, #3140, feature F-15).

**Read-only.** Opens one archive a tenant export wrote (``kamerplanter-tenant-export/1``) and reports what
the manual run with about 500 MiB (runbook ``docs/de/deployment/tenant-export-import.md``, "Handlauf mit
rund 500 MiB") has to record: the archive's size, the number of files (every entry, so every file a photo
contributes), the size of ``manifest.json`` against its 1 MiB limit, the unpacked total and the document
bytes against theirs, the rows per part, the highest compression ratio and the longest line. The limits are
the reader's own constants, imported from ``app.domain.engines.tenant_export_engine``, never restated.

Finally the archive goes through :func:`read_tenant_archive` with the import's defaults: ``accepted`` means
this installation's archive reader takes it (the object check and the catalogue are the installation's and
not measured here).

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

from app.domain.engines.tenant_export_engine import (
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
    is_ignored_part,
    read_tenant_archive,
)

_MIB = 1024 * 1024


def measure(path: Path) -> dict[str, Any]:
    """The figures of one archive, each beside the limit the import reads it against."""
    with zipfile.ZipFile(path) as archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        read = [info for info in infos if not is_ignored_part(info.filename)]
        objects = [info for info in read if info.filename.startswith(OBJECTS_DIR)]
        documents = [info for info in read if not info.filename.startswith(OBJECTS_DIR)]
        rows: dict[str, int] = {}
        longest_line = 0
        for info in documents:
            name = info.filename
            if not (name.startswith((COLLECTIONS_DIR, EDGES_DIR)) or name == MEMBERS_NAME):
                continue
            data = archive.read(name)
            lines = [line for line in data.splitlines() if line.strip()]
            rows[name] = len(lines)
            longest_line = max([longest_line, *(len(line) for line in lines)])
        ratios = [
            info.file_size / max(info.compress_size, 1) for info in read if info.file_size > _MIB
        ]  # the reader checks the ratio only above 1 MiB unpacked
        manifest = next((info for info in infos if info.filename == MANIFEST_NAME), None)
    try:
        with path.open("rb") as handle:
            read_tenant_archive(handle)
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
