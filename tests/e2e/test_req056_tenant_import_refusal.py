"""E2E test for a refused garden import on ``/admin/tenant-imports`` (F-57, issue #3393).

Spec-TC Mapping (test -> spec/e2e-testcases/TC-REQ-023.md, Abschnitt 12):
  test_refusal_names_the_entry_and_the_next_step  ->  TC-023-087  Abgelehnter Garten-Import nennt den nächsten Schritt

The archive is written here: a garden with three plants of a species this installation does not have, as an export of
another installation names it. Nothing is founded, so the test leaves only the refused record behind. The other reasons
need a second installation or a changed catalogue; they are covered by the integration and vitest suites.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any, Callable

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from ._journey_helpers import unique_suffix
from .conftest import PLATFORM_ADMIN_PASSWORD
from .pages.tenant_imports_page import TenantImportsPage

_SPECIES_KEY = "48213"


def _archive(species_name: str) -> bytes:
    """A garden archive (format 2, unsigned) whose three plants are of the shared species *species_name*."""
    tenant_key = "e2e-source"
    plants = [
        {
            "_key": f"p{number}",
            "tenant_key": tenant_key,
            "instance_id": f"E2E-{number}",
            "species_key": _SPECIES_KEY,
            "planted_on": "2026-03-01",
        }
        for number in range(3)
    ]
    parts: dict[str, list[dict[str, Any]]] = {
        "tenant.json": [{"name": "E2E Quellgarten", "slug": "e2e-quellgarten", "settings": {}}],
        "collections/plant_instances.jsonl": plants,
        "catalogue.jsonl": [
            {
                "collection": "species",
                "key": _SPECIES_KEY,
                "name": {"scientific_name": species_name},
            }
        ],
        "members.jsonl": [
            {
                "user_key": "old-lead",
                "role": "lead",
                "admin_scopes": ["management"],
                "joined_at": "2026-01-01",
            }
        ],
    }
    files: dict[str, dict[str, Any]] = {}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, rows in parts.items():
            lines = [json.dumps(row, ensure_ascii=False) for row in rows]
            data = (
                lines[0] if name.endswith(".json") else "".join(f"{line}\n" for line in lines)
            ).encode()
            archive.writestr(name, data)
            files[name] = {"rows": len(rows), "sha256": hashlib.sha256(data).hexdigest()}
        manifest = {
            "format": "kamerplanter-tenant-export/2",
            "source_tenant_key": tenant_key,
            "files": files,
        }
        archive.writestr("manifest.json", json.dumps(manifest))
    return buffer.getvalue()


@pytest.fixture
def imports(browser: WebDriver, base_url: str, app_mode: str) -> TenantImportsPage:
    if app_mode == "light":
        pytest.skip("the garden import exists in full mode only (REQ-056 §14)")
    return TenantImportsPage(browser, base_url)


@pytest.mark.platform_admin
class TestRefusedGardenImport:
    """A refusal says what is missing, for how many records, and what helps (F-57 acceptance-1)."""

    def test_refusal_names_the_entry_and_the_next_step(
        self, imports: TenantImportsPage, screenshot: Callable[..., Path], tmp_path: Path
    ) -> None:
        """TC-023-087: the message names the species, its three plants and the next step, and no internal number."""
        species_name = f"Fabulosa e2e-{unique_suffix()}"
        archive = tmp_path / "garten.zip"
        archive.write_bytes(_archive(species_name))

        imports.open()
        imports.upload(str(archive), archive.name, PLATFORM_ADMIN_PASSWORD)
        message = imports.refusal_text()
        screenshot(
            "TC-023-087_garden-import-refused",
            "Refused garden import: the missing species, its records and the next step",
        )

        entries = imports.refused_entries()
        assert len(entries) == 1, f"TC-023-087 FAIL: expected one entry, got {entries}"
        # The name ends in random characters, so a bare "3" would prove nothing.
        counted = any(text in entries[0] for text in ("3 Datensätze", "3 records"))
        assert species_name in entries[0] and counted, (
            f"TC-023-087 FAIL: the entry must name the species and its three records, got {entries[0]!r}"
        )
        assert imports.advice(), "TC-023-087 FAIL: the message gives no next step"
        assert _SPECIES_KEY not in message, "TC-023-087 FAIL: the message shows an internal number"
        assert imports.message_fits_its_width(), "TC-023-087 FAIL: the message scrolls horizontally"
