"""REQ-055 PS-PRI-014, F-41 acceptance-1, acceptance-4 — no way from the public picture route to an original.

Nor to an address of the storage or of a member: whoever calls one of these names there has opened a second way.
"""

from __future__ import annotations

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[3] / "app"
PUBLIC = (
    "api/v1/plant_identities/public_media_router.py",
    "domain/services/public_media_service.py",
    "domain/engines/public_media_address_engine.py",
    "domain/engines/public_projection_engine.py",
    "domain/services/plant_identity_service.py",
)
#: What ``AttachmentService`` offers besides a finished rendition, and what the storage offers directly.
OTHER_WAYS = {
    "open_stream",
    "get_download",
    "presign_download",
    "presign_upload",
    "presign_download_url",
    "presign_upload_url",
    "get_object",
    "request_thumbnails",
    "storage_key",
    "RedirectResponse",
    "FileResponse",
}


def _names(source: str) -> set[str]:
    nodes = list(ast.walk(ast.parse(source)))
    names = {node.attr for node in nodes if isinstance(node, ast.Attribute)}
    names |= {node.id for node in nodes if isinstance(node, ast.Name)}
    return names | {node.value for node in nodes if isinstance(node, ast.Constant) and isinstance(node.value, str)}


def test_the_public_route_opens_a_rendition_and_nothing_else() -> None:
    names = {path: _names((APP / path).read_text(encoding="utf-8")) for path in PUBLIC}
    assert "open_thumbnail_stream" in names["domain/services/public_media_service.py"]
    assert {path: found & OTHER_WAYS for path, found in names.items() if found & OTHER_WAYS} == {}


def test_the_other_ways_still_have_these_names() -> None:
    service = (APP / "domain/services/attachment_service.py").read_text(encoding="utf-8")
    defined = {
        node.name for node in ast.walk(ast.parse(service)) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    }
    assert {"open_stream", "get_download", "presign_download", "request_thumbnails"} <= defined
    opens = {name for name in defined if name.startswith(("open_", "presign", "get_download", "create_presign"))}
    assert opens <= OTHER_WAYS | {"open_thumbnail_stream"}


def test_it_sees_a_second_way_however_it_is_written() -> None:
    """Counter-probe."""
    for written in ("service.open_stream(photo)", "getattr(service, 'open_stream')", "RedirectResponse(url)"):
        assert _names(written) & OTHER_WAYS, written
