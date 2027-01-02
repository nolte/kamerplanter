"""Real photos of the plants of ``plant_identity_world`` and a visitor who is not signed in (REQ-055 F-41)."""

from __future__ import annotations

import asyncio
import io
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from arango.database import StandardDatabase
from fastapi.testclient import TestClient
from PIL import Image

from app.common.dependencies import get_public_media_service
from app.common.enums import AttachmentCategory
from app.config.settings import Settings
from app.data_access.arango import collections as col
from app.data_access.arango.attachment_repository import ArangoAttachmentRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.storage.local_fs_adapter import LocalFsStorageAdapter
from app.domain.services.attachment_service import AttachmentService
from app.domain.services.plant_photo_service import PlantPhotoService
from app.domain.services.public_media_service import PublicMediaService
from app.main import app
from app.tasks import storage_tasks
from tests.support.images_with_capture_data import gps_exif
from tests.support.plant_identity_world import A, events_over, service_over


class SpiedStorage(LocalFsStorageAdapter):
    """The real adapter; ``read`` lists what was asked for, ``fails_with`` is raised instead of an answer."""

    def __init__(self, root: Path) -> None:
        super().__init__(str(root), "https://kamerplanter.example", "signing", max_object_size_bytes=10_000_000)
        self.read: list[str] = []
        self.fails_with: Exception | None = None

    async def get_object(self, key: str) -> AsyncIterator[bytes]:
        self.read.append(key)
        if self.fails_with is not None:
            raise self.fails_with
        return await super().get_object(key)


class Pictures:
    """Uploads with the metadata left in: what is served must be clean without the help of the upload."""

    def __init__(self, db: StandardDatabase, root: Path, monkeypatch) -> None:
        self._db = db
        self._made = 0
        self.storage = SpiedStorage(root)
        self.repo = ArangoAttachmentRepository(db)
        self.queued: list[str] = []
        types = "image/jpeg,image/gif"  # an operator may admit GIF
        settings = Settings(storage_strip_exif=False, storage_allowed_mime_types_plant=types)
        self.attachments = AttachmentService(self.storage, self.repo, settings)
        self.gallery = PlantPhotoService(ArangoPlantInstanceRepository(db), self.repo, self.attachments, settings)
        monkeypatch.setattr(storage_tasks, "get_object_storage", lambda: self.storage)
        monkeypatch.setattr(storage_tasks, "get_attachment_repo", lambda: self.repo)
        monkeypatch.setattr(storage_tasks.generate_thumbnails, "delay", lambda key, tenant: self.queued.append(key))

    def upload(
        self,
        tenant: str = A,
        *,
        category: AttachmentCategory = AttachmentCategory.PLANT,
        rendered: bool = True,
        form: str = "JPEG",
    ) -> str:
        """A photo of no plant yet. Each has other pixels, so that none shares its file with another one."""
        self._made += 1
        data = io.BytesIO()
        picture = Image.new("RGB", (1700, 900 + self._made), (40, 120, 60))
        if form == "GIF":
            second = Image.new("RGB", picture.size, (120, 40, 60))
            picture.save(data, form, save_all=True, append_images=[second], comment=b"SecretPhone X")
        else:
            picture.save(data, form, exif=gps_exif().tobytes())
        photo = asyncio.run(
            self.attachments.upload(
                tenant_key=tenant,
                user_key="me",
                data=data.getvalue(),
                mime_type=f"image/{form.lower()}",
                original_filename="garten-hinterhof.jpg",
                category=category,
            )
        )
        if rendered:
            self.render(photo.key, tenant)
        return photo.key

    def render(self, photo: str, tenant: str = A) -> dict[str, Any]:
        return storage_tasks.generate_thumbnails.run(photo, tenant)

    def of_plant(self, plant: str = "p1", tenant: str = A, **options: Any) -> str:
        photo = self.upload(tenant, **options)
        stored = self._db.collection(col.PLANT_INSTANCES).get(plant)
        refs = [*(stored.get("photo_refs") or []), photo]
        self._db.collection(col.PLANT_INSTANCES).update({"_key": plant, "photo_refs": refs})
        return photo

    def of_diary(self, plant: str = "p1", tenant: str = A) -> str:
        photo = self.upload(tenant, category=AttachmentCategory.DIARY)
        self._db.collection(col.PLANT_DIARY_ENTRIES).insert(
            {"_key": f"d_{photo}", "tenant_key": tenant, "plant_key": plant, "photo_refs": [photo]}
        )
        return photo

    def visitor(self, **service: Any) -> TestClient:
        """Somebody without an account, over the whole application."""
        profiles = service_over(self._db, **{"public": True, **service})
        media = PublicMediaService(events_over(self._db, profiles), self.attachments)
        app.dependency_overrides[get_public_media_service] = lambda: media
        return TestClient(app, raise_server_exceptions=False)
