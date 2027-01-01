"""NFR-013 — API tests for the attachment routers (tenant + token).

End-to-end through ``TestClient`` against a real local-fs storage adapter
(``tmp_path``) and an in-memory attachment repository. Covers the full
lifecycle (upload → list → download → delete), type rejection (415), the
viewer 403 path, and local-fs token redemption.
"""

from __future__ import annotations

import asyncio
import io
import uuid

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from PIL import Image

from app.api.v1.attachments.tenant_router import router as tenant_attachments_router
from app.api.v1.attachments.token_router import router as token_router
from app.common.auth import get_current_tenant
from app.common.dependencies import get_attachment_service, get_object_storage
from app.common.enums import AttachmentCategory, TenantRole
from app.common.exceptions import KamerplanterError
from app.common.upload_bounds import MULTIPART_ENVELOPE_BYTES
from app.config.settings import Settings
from app.data_access.storage.local_fs_adapter import LocalFsStorageAdapter
from app.domain.models.attachment import Attachment
from app.domain.models.tenant_context import TenantContext
from app.domain.services.attachment_service import AttachmentService

TENANT_SLUG = "anna"


def _make_jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (160, 120), (90, 160, 60)).save(buffer, format="JPEG")
    return buffer.getvalue()


class _FakeRepo:
    def __init__(self) -> None:
        self._store: dict[str, Attachment] = {}
        self._seq = 0

    def create(self, attachment: Attachment) -> Attachment:
        self._seq += 1
        key = f"att{self._seq}"
        stored = attachment.model_copy(update={"key": key})
        self._store[key] = stored
        return stored

    def get(self, key, tenant_key):
        att = self._store.get(key)
        return att if att and att.tenant_key == tenant_key else None

    def take_off_profiles(self, key, *, tenant_key):
        """No plant profiles here."""

    def delete(self, key, tenant_key):
        record = self.get(key, tenant_key)
        if record is not None and record.client_event_id:  # the tombstone the Arango repository leaves (WP 9.3)
            self.tombstones = {*getattr(self, "tombstones", set()), (tenant_key, record.client_event_id)}
        if record:
            del self._store[key]
            return True
        return False

    def find_by_user(self, tenant_key, user_key, categories=None):
        return list(self._store.values())

    def find_by_sha256(self, tenant_key, sha256):
        for a in self._store.values():
            if a.tenant_key == tenant_key and a.sha256 == sha256:
                return a
        return None

    def stamp_client_event(self, key, *, tenant_key, client_event_id, digest):
        record = self._store.get(key)
        if record is None or record.tenant_key != tenant_key or record.client_event_id is not None:
            return False
        self._store[key] = record.model_copy(update={"client_event_id": client_event_id, "client_event_digest": digest})
        return True

    def client_event_tombstones(self, client_event_ids, *, tenant_key):
        return {i for (t, i) in getattr(self, "tombstones", set()) if t == tenant_key and i in client_event_ids}

    def find_by_client_event_id(self, *, tenant_key, client_event_id):
        return next(
            (a for a in self._store.values() if a.tenant_key == tenant_key and a.client_event_id == client_event_id),
            None,
        )

    def find_own_by_sha256(self, *, tenant_key, sha256, created_by, category):
        # As the repository answers it (#1770): the uploader's own record only.
        for a in self._store.values():
            if (a.tenant_key, a.sha256, a.created_by, a.category) == (tenant_key, sha256, created_by, category):
                return a
        return None

    def storage_keys_held_elsewhere(self, *, tenant_key, storage_keys, excluding):
        return {
            a.storage_key
            for a in self._store.values()
            if a.tenant_key == tenant_key and a.storage_key in storage_keys and a.key not in excluding
        }

    def count_by_tenant(self, tenant_key):
        return len(self._store)

    def sum_bytes_by_tenant(self, tenant_key):
        return sum(a.byte_size for a in self._store.values())

    def list_by_tenant(self, tenant_key, category=None, offset=0, limit=50):
        items = [a for a in self._store.values() if a.tenant_key == tenant_key]
        if category is not None:
            items = [a for a in items if a.category == category]
        return items[offset : offset + limit], len(items)


def _ctx(role: TenantRole) -> TenantContext:
    return TenantContext(
        tenant_key="tenant_anna",
        tenant_slug=TENANT_SLUG,
        user_key="user_anna",
        role=role,
    )


def _error_handler(request: Request, exc: KamerplanterError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error_code": exc.error_code, "message": exc.message})


def _build(tmp_path, role: TenantRole = TenantRole.LEAD, settings: Settings | None = None):
    repo = _FakeRepo()
    adapter = LocalFsStorageAdapter(
        root=str(tmp_path),
        public_base_url="http://testserver/api/v1/attachments/token",
        signing_secret="api-test-secret",
        max_object_size_bytes=25 * 1024 * 1024,
    )
    service = AttachmentService(storage=adapter, attachment_repo=repo, settings=settings or Settings())

    app = FastAPI()
    app.include_router(tenant_attachments_router, prefix="/api/v1/t/{tenant_slug}")
    app.include_router(token_router, prefix="/api/v1")
    app.add_exception_handler(KamerplanterError, _error_handler)
    app.dependency_overrides[get_current_tenant] = lambda: _ctx(role)
    app.dependency_overrides[get_attachment_service] = lambda: service
    app.dependency_overrides[get_object_storage] = lambda: adapter

    # Thumbnails dispatch via Celery .delay — patch on the module the service imports.
    import app.tasks.storage_tasks as storage_tasks

    storage_tasks.generate_thumbnails.delay = lambda *a, **k: None  # type: ignore[assignment]
    return app, service, adapter


def _base(path: str = "") -> str:
    return f"/api/v1/t/{TENANT_SLUG}/attachments{path}"


class TestLifecycle:
    def test_upload_list_download_delete(self, tmp_path):
        app, _service, _adapter = _build(tmp_path)
        client = TestClient(app)

        # Upload
        resp = client.post(
            _base(),
            files={"file": ("plant.jpg", _make_jpeg(), "image/jpeg")},
            data={"category": "diary"},
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        attachment_id = body["attachment_id"]
        assert body["uri"] == _base(f"/{attachment_id}")
        assert body["thumbnail_uris"]["small"].endswith("/thumbnails/128")
        # Never leak storage internals (NFR-013 AC-04).
        assert "storage_key" not in body
        assert "bucket" not in resp.text.lower()

        # List
        resp = client.get(_base())
        assert resp.status_code == 200
        listing = resp.json()
        assert listing["total"] == 1
        assert listing["items"][0]["attachment_id"] == attachment_id

        # Download (local-fs → proxy stream with ETag + cache header)
        resp = client.get(_base(f"/{attachment_id}"))
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("image/jpeg")
        assert resp.headers["cache-control"] == "private, no-cache"
        assert resp.headers["etag"]
        assert len(resp.content) > 0

        # Delete
        resp = client.delete(_base(f"/{attachment_id}"))
        assert resp.status_code == 204

        # Gone
        resp = client.get(_base(f"/{attachment_id}"))
        assert resp.status_code == 404


class TestTypeRejection:
    def test_415_on_disallowed_type(self, tmp_path):
        app, _service, _adapter = _build(tmp_path)
        client = TestClient(app)
        resp = client.post(
            _base(),
            files={"file": ("note.txt", b"hello world", "text/plain")},
            data={"category": "diary"},
        )
        assert resp.status_code == 415
        assert resp.json()["error_code"] == "INVALID_FILE_TYPE"

    def test_415_on_magic_byte_mismatch(self, tmp_path):
        app, _service, _adapter = _build(tmp_path)
        client = TestClient(app)
        # PNG bytes declared as JPEG.
        png = io.BytesIO()
        Image.new("RGB", (8, 8)).save(png, format="PNG")
        resp = client.post(
            _base(),
            files={"file": ("fake.jpg", png.getvalue(), "image/jpeg")},
            data={"category": "diary"},
        )
        assert resp.status_code == 415


class TestViewerForbidden:
    def test_viewer_can_read_but_not_upload(self, tmp_path):
        app, _service, _adapter = _build(tmp_path, role=TenantRole.VIEWER)
        client = TestClient(app)

        # Read is allowed.
        resp = client.get(_base())
        assert resp.status_code == 200

        # Upload is forbidden.
        resp = client.post(
            _base(),
            files={"file": ("plant.jpg", _make_jpeg(), "image/jpeg")},
            data={"category": "diary"},
        )
        assert resp.status_code == 403
        assert resp.json()["error_code"] == "FORBIDDEN"

    def test_viewer_cannot_delete(self, tmp_path):
        app, _service, _adapter = _build(tmp_path, role=TenantRole.VIEWER)
        client = TestClient(app)
        resp = client.delete(_base("/whatever"))
        assert resp.status_code == 403


class TestTokenRedemption:
    def test_local_fs_token_download(self, tmp_path):
        app, service, adapter = _build(tmp_path)
        client = TestClient(app)

        # Upload to get a real object.
        resp = client.post(
            _base(),
            files={"file": ("plant.jpg", _make_jpeg(), "image/jpeg")},
            data={"category": "diary"},
        )
        attachment_id = resp.json()["attachment_id"]

        # Explicit presign-download yields a token URL.
        resp = client.get(_base(f"/{attachment_id}/presign-download"))
        assert resp.status_code == 200
        url = resp.json()["download_url"]
        assert "/api/v1/attachments/token/" in url

        # Redeem the token path (strip host).
        token_path = url.split("testserver", 1)[-1] if "testserver" in url else url
        resp = client.get(token_path)
        assert resp.status_code == 200
        assert len(resp.content) > 0

    def test_invalid_token_rejected(self, tmp_path):
        app, _service, _adapter = _build(tmp_path)
        client = TestClient(app)
        resp = client.get("/api/v1/attachments/token/not-a-valid-token")
        assert resp.status_code == 401

    def test_token_for_other_tenant_key_is_rejected(self, tmp_path):
        # SEC-001 — a validly-signed token whose key prefix does not match the
        # bound tenant_key must be rejected (cross-tenant replay).
        app, _service, adapter = _build(tmp_path)
        client = TestClient(app)

        # Forge a properly-signed token (same secret) whose key belongs to a
        # different tenant than the embedded tenant_key claim.
        token = adapter._make_token(
            {
                "op": "download",
                "key": "t/tenant_bob/diary/2026/06/x.jpg",
                "tenant_key": "tenant_anna",
                "exp": 2_000_000_000,
                "disposition": None,
            }
        )
        resp = client.get(f"/api/v1/attachments/token/{token}")
        assert resp.status_code == 401

    def test_token_without_tenant_claim_is_rejected(self, tmp_path):
        # A legacy/unbound token (no tenant_key) is no longer accepted.
        app, _service, adapter = _build(tmp_path)
        client = TestClient(app)
        token = adapter._make_token(
            {"op": "download", "key": "t/tenant_anna/diary/x.jpg", "exp": 2_000_000_000, "disposition": None}
        )
        resp = client.get(f"/api/v1/attachments/token/{token}")
        assert resp.status_code == 401


class TestPresignUploadDisabled:
    def test_presign_upload_returns_409(self, tmp_path):
        # SEC-003 — presigned upload is disabled for ALL backends.
        app, _service, _adapter = _build(tmp_path)
        client = TestClient(app)
        resp = client.post(
            _base("/presign-upload"),
            json={"category": "diary", "mime_type": "image/jpeg"},
        )
        assert resp.status_code == 409
        assert resp.json()["error_code"] == "PRESIGN_UPLOAD_UNSUPPORTED"


def _jpeg_of_exactly(size: int) -> bytes:
    """A decodable JPEG padded after its EOI marker to exactly ``size`` bytes."""
    jpeg = _make_jpeg()
    assert len(jpeg) <= size
    return jpeg + b"\x00" * (size - len(jpeg))


class TestUploadSizeGuard:
    def test_a_file_of_exactly_the_limit_is_accepted(self, tmp_path):
        # #2144 — the Content-Length pre-check compared the WHOLE multipart body
        # (file + boundaries + form fields) with the FILE limit, so a file of
        # exactly the allowed size was refused with 413 before it was read.
        settings = Settings(storage_max_file_size_mb=1)
        app, service, _adapter = _build(tmp_path, settings=settings)
        client = TestClient(app)
        resp = client.post(
            _base(),
            files={"file": ("plant.jpg", _jpeg_of_exactly(service.max_upload_bytes()), "image/jpeg")},
            data={"category": "diary"},
        )
        assert resp.status_code == 201, resp.json()

    def test_a_file_one_byte_over_the_limit_is_refused(self, tmp_path):
        # The file limit itself stays exact: the bounded read counts file bytes.
        settings = Settings(storage_max_file_size_mb=1)
        app, service, _adapter = _build(tmp_path, settings=settings)
        client = TestClient(app)
        resp = client.post(
            _base(),
            files={"file": ("plant.jpg", _jpeg_of_exactly(service.max_upload_bytes() + 1), "image/jpeg")},
            data={"category": "diary"},
        )
        assert resp.status_code == 413
        assert resp.json()["error_code"] == "FILE_TOO_LARGE"

    def test_oversized_content_length_rejected_without_reading(self, tmp_path):
        # SEC-005 — a Content-Length that cannot carry an allowed file (file limit
        # plus the multipart envelope) is rejected with 413 up front.
        app, service, _adapter = _build(tmp_path)
        max_bytes = service.max_upload_bytes()
        client = TestClient(app)
        resp = client.post(
            _base(),
            files={"file": ("plant.jpg", _make_jpeg(), "image/jpeg")},
            data={"category": "diary"},
            headers={"Content-Length": str(max_bytes + MULTIPART_ENVELOPE_BYTES + 1)},
        )
        assert resp.status_code == 413
        assert resp.json()["error_code"] == "FILE_TOO_LARGE"

    def test_oversized_body_rejected_chunked(self, tmp_path):
        # SEC-005 — even with a small/zero size limit the chunked read caps RAM
        # and rejects with 413 (the Content-Length path may not trip for a tiny
        # multipart, so this exercises the streaming guard).
        repo = _FakeRepo()
        adapter = LocalFsStorageAdapter(
            root=str(tmp_path),
            public_base_url="http://testserver/api/v1/attachments/token",
            signing_secret="api-test-secret",
            max_object_size_bytes=25 * 1024 * 1024,
        )
        settings = Settings(storage_max_file_size_mb=0)
        service = AttachmentService(storage=adapter, attachment_repo=repo, settings=settings)

        app = FastAPI()
        app.include_router(tenant_attachments_router, prefix="/api/v1/t/{tenant_slug}")
        app.add_exception_handler(KamerplanterError, _error_handler)
        app.dependency_overrides[get_current_tenant] = lambda: _ctx(TenantRole.LEAD)
        app.dependency_overrides[get_attachment_service] = lambda: service
        client = TestClient(app)

        resp = client.post(
            _base(),
            files={"file": ("plant.jpg", _make_jpeg(), "image/jpeg")},
            data={"category": "diary"},
        )
        assert resp.status_code == 413


class TestDownloadHeaders:
    def test_image_download_has_nosniff(self, tmp_path):
        # SEC-009 — every download carries X-Content-Type-Options: nosniff.
        app, _service, _adapter = _build(tmp_path)
        client = TestClient(app)
        resp = client.post(
            _base(),
            files={"file": ("plant.jpg", _make_jpeg(), "image/jpeg")},
            data={"category": "diary"},
        )
        attachment_id = resp.json()["attachment_id"]
        resp = client.get(_base(f"/{attachment_id}"))
        assert resp.status_code == 200
        assert resp.headers["x-content-type-options"] == "nosniff"
        # image/* may render inline → no forced attachment disposition.
        assert resp.headers.get("content-disposition", "") != "attachment"

    def test_non_image_download_forces_attachment(self, tmp_path):
        # SEC-009 — a non-image MIME type is forced to download. A CSV upload in
        # the ``import`` category goes through the normal proxy pipeline (no
        # manual event-loop juggling), then the download must carry
        # Content-Disposition: attachment.
        app, _service, _adapter = _build(tmp_path)
        client = TestClient(app)

        csv_bytes = b"name,scientific_name\nTomato,Solanum lycopersicum\n"
        resp = client.post(
            _base(),
            files={"file": ("plants.csv", csv_bytes, "text/csv")},
            data={"category": "import"},
        )
        assert resp.status_code == 201, resp.text
        attachment_id = resp.json()["attachment_id"]

        resp = client.get(_base(f"/{attachment_id}"))
        assert resp.status_code == 200
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["content-disposition"] == "attachment"


def _make_png(width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (10, 120, 30)).save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


class TestPixelCeiling:
    """#2108 — an image above the 40 MPx ceiling is refused before it is decoded."""

    def test_a_144_megapixel_png_is_refused_with_413_before_any_decode(self, tmp_path, monkeypatch):
        # 12 000 x 12 000 = 144 MPx: deliberately *below* Pillow's own 178 MPx
        # DecompressionBombError, so Pillow alone lets it through (measured: a
        # DecompressionBombWarning only). The encoded file is ~445 KB.
        app, service, adapter = _build(tmp_path)
        bomb = _make_png(12_000, 12_000)
        assert len(bomb) < service.max_upload_bytes()

        from PIL import ImageFile

        decoded: list[tuple[int, int]] = []
        original_load = ImageFile.ImageFile.load

        def _refuse_decode(image):  # type: ignore[no-untyped-def]
            decoded.append(image.size)
            if image.size[0] * image.size[1] > 40_000_000:
                raise AssertionError(f"decoded a {image.size} image")
            return original_load(image)

        monkeypatch.setattr(ImageFile.ImageFile, "load", _refuse_decode)
        client = TestClient(app)
        resp = client.post(_base(), files={"file": ("bomb.png", bomb, "image/png")}, data={"category": "diary"})

        assert resp.status_code == 413, resp.text
        assert resp.json()["error_code"] == "IMAGE_PIXEL_LIMIT_EXCEEDED"
        assert decoded == []
        assert list(tmp_path.rglob("*.png")) == []

    def test_an_image_within_the_ceiling_still_uploads(self, tmp_path):
        app, _service, _adapter = _build(tmp_path)
        client = TestClient(app)
        resp = client.post(
            _base(), files={"file": ("ok.png", _make_png(640, 480), "image/png")}, data={"category": "diary"}
        )
        assert resp.status_code == 201, resp.text


class TestThumbnailRegeneration:
    """#2108 — a missing rendition dispatches one regeneration, not one per GET."""

    def _upload(self, client: TestClient) -> str:
        resp = client.post(_base(), files={"file": ("p.jpg", _make_jpeg(), "image/jpeg")}, data={"category": "diary"})
        assert resp.status_code == 201, resp.text
        return str(resp.json()["attachment_id"])

    def test_five_gets_on_a_missing_rendition_dispatch_exactly_once(self, tmp_path):
        # A record whose upload-time dispatch lies outside the window (an object
        # stored before, a lost task): the record alone, no rendition.
        app, service, _adapter = _build(tmp_path)
        client = TestClient(app)
        record = service._repo.create(
            Attachment(
                tenant_key="tenant_anna",
                mime_type="image/jpeg",
                byte_size=10,
                sha256="0" * 64,
                original_filename="p.jpg",
                created_by="user_anna",
                category="diary",
                storage_key="t/tenant_anna/diary/2026/10/01JABCDEFGHJKMNPQRSTVWXYZ0.jpg",
            )
        )

        import app.tasks.storage_tasks as storage_tasks

        dispatched: list[tuple[object, ...]] = []
        storage_tasks.generate_thumbnails.delay = lambda *a, **k: dispatched.append(a)  # type: ignore[assignment]

        statuses = [client.get(_base(f"/{record.key}/thumbnails/512")).status_code for _ in range(5)]

        assert statuses == [202] * 5
        assert dispatched == [(record.key, "tenant_anna")]

    def test_the_upload_dispatch_claims_the_window_for_the_gets_after_it(self, tmp_path):
        app, _service, _adapter = _build(tmp_path)
        client = TestClient(app)

        import app.tasks.storage_tasks as storage_tasks

        dispatched: list[tuple[object, ...]] = []
        storage_tasks.generate_thumbnails.delay = lambda *a, **k: dispatched.append(a)  # type: ignore[assignment]
        attachment_id = self._upload(client)

        statuses = [client.get(_base(f"/{attachment_id}/thumbnails/512")).status_code for _ in range(5)]

        assert statuses == [202] * 5
        assert dispatched == [(attachment_id, "tenant_anna")]

    def test_a_rendition_that_failed_for_good_answers_404_and_dispatches_nothing(self, tmp_path):
        app, service, _adapter = _build(tmp_path)
        client = TestClient(app)
        attachment_id = self._upload(client)
        repo = service._repo
        stored = repo.get(attachment_id, "tenant_anna")
        repo._store[attachment_id] = stored.model_copy(update={"renditions_failed": True})

        import app.tasks.storage_tasks as storage_tasks

        dispatched: list[tuple[object, ...]] = []
        storage_tasks.generate_thumbnails.delay = lambda *a, **k: dispatched.append(a)  # type: ignore[assignment]

        resp = client.get(_base(f"/{attachment_id}/thumbnails/128"))

        assert resp.status_code == 404
        assert dispatched == []


def _heic_with_gps() -> bytes:
    """An ISO-BMFF HEIC prefix that carries an EXIF block with a GPS IFD.

    Not decodable by stock Pillow (no HEIF plugin) — exactly the property that
    made the EXIF strip pass it through unchanged before #2139.
    """
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (52.0, 31.0, 12.0), 3: "E", 4: (13.0, 24.0, 36.0)}
    body = b"Exif\x00\x00" + exif.tobytes()
    ftyp = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic"
    return ftyp + len(body).to_bytes(4, "big") + b"meta" + body


class TestHeicIsNotAcceptedUnstripped:
    """#2139 — an image type whose metadata the pipeline cannot remove is refused, not stored with its GPS."""

    def test_a_heic_photo_with_gps_is_refused_and_nothing_is_stored(self, tmp_path):
        app, _service, _adapter = _build(tmp_path)
        client = TestClient(app)
        heic = _heic_with_gps()

        resp = client.post(_base(), files={"file": ("IMG_0001.HEIC", heic, "image/heic")}, data={"category": "diary"})

        assert resp.status_code == 415, resp.text
        assert resp.json()["error_code"] == "INVALID_FILE_TYPE"
        assert [p for p in tmp_path.rglob("*") if p.is_file()] == []

    def test_an_operator_override_cannot_readmit_heic_while_stripping_is_on(self, tmp_path, monkeypatch):
        app, service, _adapter = _build(tmp_path)
        monkeypatch.setattr(service._settings, "storage_allowed_mime_types_diary", "image/heic,image/jpeg")
        client = TestClient(app)

        resp = client.post(
            _base(), files={"file": ("IMG_0001.HEIC", _heic_with_gps(), "image/heic")}, data={"category": "diary"}
        )

        assert resp.status_code == 415, resp.text

    def test_with_stripping_disabled_the_operator_override_is_honoured(self, tmp_path, monkeypatch):
        # EXIF stripping off promises nothing about metadata, so an unstrippable
        # type is no worse than any other there.
        app, service, _adapter = _build(tmp_path)
        monkeypatch.setattr(service._settings, "storage_allowed_mime_types_diary", "image/heic,image/jpeg")
        monkeypatch.setattr(service._settings, "storage_strip_exif", False)
        client = TestClient(app)

        resp = client.post(
            _base(), files={"file": ("IMG_0001.HEIC", _heic_with_gps(), "image/heic")}, data={"category": "diary"}
        )

        assert resp.status_code == 201, resp.text


@pytest.fixture(autouse=True)
def _restore_delay():
    """Restore the real Celery ``.delay`` after each test patched it."""
    import app.tasks.storage_tasks as storage_tasks

    original = storage_tasks.generate_thumbnails.delay
    yield
    storage_tasks.generate_thumbnails.delay = original


class TestClientEventId:
    """REQ-053 WP 9.3: a buffered bed photo (``category=location``) replayed with its ``client_event_id``."""

    _ID = "9e8d7c6b-5a49-4382-a1b0-c9d8e7f6a5b4"

    def test_a_replay_answers_200_with_the_stored_record(self, tmp_path):
        app, service, _adapter = _build(tmp_path)
        client = TestClient(app)
        data = _make_jpeg()

        def post():
            return client.post(
                _base(),
                files={"file": ("bed.jpg", data, "image/jpeg")},
                data={"category": "location", "client_event_id": self._ID},
            )

        first, *replays = [post() for _ in range(3)]

        assert first.status_code == 201, first.text
        assert [r.status_code for r in replays] == [200, 200]
        assert all(r.json() == first.json() for r in replays)
        assert [a.client_event_id for a in service._repo._store.values()] == [self._ID]

    def test_the_same_id_in_another_category_is_409(self, tmp_path):
        app, _service, _adapter = _build(tmp_path)
        client = TestClient(app)
        data = _make_jpeg()
        sent = {"client_event_id": self._ID}
        files = {"file": ("bed.jpg", data, "image/jpeg")}
        assert client.post(_base(), files=files, data={"category": "location", **sent}).status_code == 201

        response = client.post(_base(), files=files, data={"category": "diary", **sent})

        assert response.status_code == 409, response.text
        assert response.json()["error_code"] == "client_event.payload_mismatch"


class TestClientEventReviewFindings:
    """Code review of #2787: the #1770 own-record dedup and the tombstone of a deleted upload."""

    _ID = "2a3b4c5d-6e7f-4801-9a2b-3c4d5e6f7a8b"

    @staticmethod
    def _post(client, data: bytes, client_id: str | None):
        form = {"category": "location", **({"client_event_id": client_id} if client_id else {})}
        return client.post(_base(), files={"file": ("bed.jpg", data, "image/jpeg")}, data=form)

    def test_an_own_record_handed_back_by_the_dedup_is_stamped_with_the_id(self, tmp_path):
        app, service, _adapter = _build(tmp_path)
        client = TestClient(app)
        data = _make_jpeg()
        plain = self._post(client, data, None)

        first = self._post(client, data, self._ID)
        replay = self._post(client, data, self._ID)

        assert (plain.status_code, first.status_code, replay.status_code) == (201, 201, 200)
        assert first.json()["attachment_id"] == plain.json()["attachment_id"] == replay.json()["attachment_id"]
        assert [a.client_event_id for a in service._repo._store.values()] == [self._ID]

    def test_a_twin_answered_by_the_dedup_is_a_replay_not_a_new_record(self, tmp_path):
        # The race the unique index cannot see: the twin's record is not yet visible to the id lookup, but the
        # #1770 dedup hands it back - it carries this very id, so this attempt is a replay (no second feed).
        _app, service, _adapter = _build(tmp_path)
        data = _make_jpeg()
        twin = asyncio.run(
            service.upload_once(
                tenant_key="tenant_anna",
                user_key="user_anna",
                data=data,
                mime_type="image/jpeg",
                original_filename="bed.jpg",
                category=AttachmentCategory.LOCATION,
                client_event_id=uuid.UUID(self._ID),
            )
        )
        service._repo.find_by_client_event_id = lambda **_: None  # the twin's record not yet visible to the lookup

        outcome = asyncio.run(
            service.upload_once(
                tenant_key="tenant_anna",
                user_key="user_anna",
                data=data,
                mime_type="image/jpeg",
                original_filename="bed.jpg",
                category=AttachmentCategory.LOCATION,
                client_event_id=uuid.UUID(self._ID),
            )
        )

        assert (twin.created, twin.replayed) == (True, False)
        assert (outcome.created, outcome.replayed) == (False, True)
        assert outcome.attachment.key == twin.attachment.key
        assert len(service._repo._store) == 1

    def test_a_replay_of_a_deleted_upload_is_404_deleted(self, tmp_path):
        app, service, _adapter = _build(tmp_path)
        client = TestClient(app)
        data = _make_jpeg()
        attachment_id = self._post(client, data, self._ID).json()["attachment_id"]
        assert client.delete(_base(f"/{attachment_id}")).status_code in (200, 204)

        response = self._post(client, data, self._ID)

        assert response.status_code == 404, response.text
        assert response.json()["error_code"] == "client_event.deleted"
        assert service._repo._store == {}
