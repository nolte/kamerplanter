"""NFR-013 §2.1 / §4.2 — local-filesystem object-storage adapter.

Backend key: ``local-fs``. Stores objects as files under
``STORAGE_LOCAL_FS_ROOT``. This is the default backend so that the system
runs out-of-the-box without an external S3 service.

The local filesystem has no native pre-signed URLs and no native
server-side copy, so:

- ``capabilities.supports_presigned_*`` and ``supports_server_side_copy``
  report ``False`` — the service layer must proxy uploads/downloads through
  the backend.
- ``presign_download_url`` / ``presign_upload_url`` still return a usable URL:
  a backend-internal **signed token URL** (HMAC over key + expiry +
  constraints). The API layer (Lauf 2) redeems the token via
  :func:`verify_token` before streaming/accepting bytes.

All blocking filesystem work runs in ``asyncio.to_thread`` so the adapter
satisfies the async ``IObjectStorageAdapter`` contract without blocking the
event loop.
"""

from __future__ import annotations

import asyncio
import base64
import functools
import hashlib
import hmac
import json
import os
import re
import shutil
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path, PurePosixPath
from typing import Any

import structlog

from app.common.exceptions import NotFoundError
from app.common.log_privacy import log_tenant
from app.domain.engines.storage.exif_stripper import (
    is_unsupported_photo_format,
    strip_exif_of_stored_object,
)
from app.domain.engines.storage.export_bundle_key import loggable_storage_key
from app.domain.engines.storage.thumbnail_generator import rendition_keys
from app.domain.interfaces.object_storage_adapter import IObjectStorageAdapter
from app.domain.models.storage import (
    ObjectMetadata,
    ObjectRef,
    StorageCapabilities,
    StorageErasureResult,
    local_fs_capabilities,
)

logger = structlog.get_logger()

BACKEND_KEY = "local-fs"

# Stream chunk size for get_object (256 KiB).
_CHUNK_SIZE = 256 * 1024

# Keys per ``list_objects`` page — the S3 default, so both adapters page alike.
LIST_PAGE_SIZE = 1000


def _require_tenant_scoped_prefix(prefix: str) -> str:
    """SEC-004 — reject an over-broad delete prefix.

    ``delete_prefix`` is used by the tenant-purge path with ``t/{tenant_key}/``.
    An empty ``tenant_key`` collapses to ``t//`` (local-fs) or ``t/`` (S3),
    which would match *every* tenant's objects. This guard requires the prefix
    to carry **at least two** non-empty path segments (``<tenant>/<sub>``), so a
    bare root (``""``, ``t``, ``t/``, ``t//``) can never widen into a mass
    cross-tenant deletion. Shared by both storage adapters.

    Returns the normalised (separator-cleaned) prefix on success.

    Raises:
        ValueError: when the prefix is empty or resolves to a single root
            segment with no scoping sub-segment.
    """
    if not prefix or not prefix.strip():
        raise ValueError("Delete prefix must be a non-empty string.")
    normalized = prefix.replace("\\", "/").strip("/")
    segments = [seg for seg in normalized.split("/") if seg]
    if len(segments) < 2:
        raise ValueError(
            f"Refusing to delete an over-broad prefix {prefix!r}: a tenant-scoped "
            "prefix must carry a non-empty key segment (e.g. 't/<key>/')."
        )
    return "/".join(segments)


def _sanitize_key(key: str) -> PurePosixPath:
    """Normalize and validate an object key into a safe relative POSIX path.

    Rejects absolute keys and any traversal (``..``) so a key can never
    resolve outside the storage root.

    Raises:
        ValueError: when the key is empty, absolute, or escapes the root.
    """
    if not key or not key.strip():
        raise ValueError("Object key must be a non-empty string.")
    # Normalize separators; treat the key as POSIX-style regardless of OS.
    normalized = key.replace("\\", "/").strip("/")
    if not normalized:
        raise ValueError("Object key must not be empty after normalization.")
    pure = PurePosixPath(normalized)
    if pure.is_absolute():
        raise ValueError(f"Object key must be relative, got absolute: {key!r}")
    parts = pure.parts
    if any(part == ".." for part in parts):
        raise ValueError(f"Object key must not contain '..' traversal: {key!r}")
    return pure


def _lies_on_a_mount(path: Path, mountinfo: Path = Path("/proc/self/mountinfo")) -> bool:
    """Whether *path* is on something mounted into the container, not in the container's own layer.

    Read from the kernel's list: ``os.path.ismount`` misses a volume on the same filesystem as the container. Where
    there is no such list the answer is yes, so that nothing is refused on a guess.
    """
    try:
        listing: str = mountinfo.read_text(encoding="utf-8")
    except OSError:
        return True
    # The fifth field is the place; the kernel writes a space in it as \040.
    mounted = [re.sub(r"\\040", " ", place) for place in re.findall(r"^(?:\S+ ){4}(\S+)", listing, re.MULTILINE)]
    return any(str(place) in mounted for place in (path, *path.parents) if place != place.parent)


def _refuse_a_place_that_is_lost(root: Path, require_mount: bool) -> None:
    """Without a volume a photo would be saved, and be gone with the next container (#3522)."""
    if require_mount and not _lies_on_a_mount(root):
        raise PermissionError(
            f"No volume is mounted at {root}: what is saved there is lost with the container. "
            "Use the Compose file of this release, or mount a volume."
        )


class LocalFsStorageAdapter(IObjectStorageAdapter):
    """Filesystem-backed object storage (NFR-013 §4.2)."""

    def __init__(
        self,
        root: str,
        public_base_url: str,
        signing_secret: str,
        *,
        max_object_size_bytes: int,
        attachment_repo: Any = None,
        require_mount: bool = False,
    ) -> None:
        self._root = Path(root).resolve()
        self._require_mount = require_mount
        self._public_base_url = public_base_url.rstrip("/")
        if not signing_secret:
            raise ValueError(
                "local-fs storage requires a non-empty signing secret "
                "(STORAGE_LOCALFS_SIGNING_SECRET, jwt_secret_key or fernet_key)."
            )
        self._signing_secret = signing_secret.encode("utf-8")
        self._max_object_size_bytes = max_object_size_bytes
        self._attachment_repo = attachment_repo

    @property
    def capabilities(self) -> StorageCapabilities:
        return local_fs_capabilities(self._max_object_size_bytes)

    # --- Path helpers ------------------------------------------------

    def _path_for(self, key: str) -> Path:
        rel = _sanitize_key(key)
        candidate = (self._root / rel).resolve()
        # Defense in depth: ensure the resolved path stays under root.
        if self._root != candidate and self._root not in candidate.parents:
            raise ValueError(f"Resolved path escapes storage root: {key!r}")
        return candidate

    def _meta_path_for(self, path: Path) -> Path:
        return path.with_name(path.name + ".meta.json")

    # --- Sync filesystem primitives (run via to_thread) --------------

    def _write_sync(self, path: Path, data: bytes, mime_type: str, metadata: dict[str, str]) -> ObjectRef:
        _refuse_a_place_that_is_lost(self._root, self._require_mount)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        etag = hashlib.md5(data, usedforsecurity=False).hexdigest()  # noqa: S324 — etag, not security
        meta = {
            "content_type": mime_type,
            "etag": etag,
            "user_metadata": metadata,
        }
        self._meta_path_for(path).write_text(json.dumps(meta), encoding="utf-8")
        return ObjectRef(key=None, etag=etag, size_bytes=len(data))  # type: ignore[arg-type]

    def _read_sync(self, path: Path) -> bytes:
        return path.read_bytes()

    def _read_meta_sync(self, path: Path) -> dict[str, Any]:
        meta_path = self._meta_path_for(path)
        if not meta_path.exists():
            return {}
        try:
            return json.loads(meta_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):  # fmt: skip
            return {}

    def _delete_sync(self, path: Path) -> bool:
        existed = path.exists()
        path.unlink(missing_ok=True)
        self._meta_path_for(path).unlink(missing_ok=True)
        return existed

    def _delete_prefix_sync(self, prefix_path: Path, prefix_rel: PurePosixPath) -> int:
        if not prefix_path.exists():
            # Prefix may also be a virtual key-prefix (not a directory).
            return self._delete_glob_prefix_sync(prefix_rel)
        if prefix_path.is_dir():
            count = sum(1 for p in prefix_path.rglob("*") if p.is_file() and not p.name.endswith(".meta.json"))
            shutil.rmtree(prefix_path, ignore_errors=True)
            return count
        # A file exactly matching the prefix.
        self._delete_sync(prefix_path)
        return 1

    def _delete_glob_prefix_sync(self, prefix_rel: PurePosixPath) -> int:
        """Delete keys that start with ``prefix_rel`` but are not a directory."""
        parent = (self._root / prefix_rel.parent).resolve()
        if not parent.exists() or not parent.is_dir():
            return 0
        stem = prefix_rel.name
        count = 0
        for p in parent.iterdir():
            if p.is_file() and not p.name.endswith(".meta.json") and p.name.startswith(stem):
                self._delete_sync(p)
                count += 1
        return count

    def _iter_keys_sorted(self, directory: Path, rel: str, prefix_rel: str, after: str | None) -> Iterator[str]:
        """Yield the keys under *directory* in lexicographic key order, lazily.

        Entries are ordered by ``name`` (``name/`` for a directory) so the merged
        stream is the same order a bucket listing has — a plain per-directory sort
        would put ``a0`` after ``a/b``. Subtrees that cannot contain a key past
        *after* or under *prefix_rel* are not entered, so resuming a listing does
        not re-walk what it already returned.
        """
        try:
            entries = [(e.name + "/" if e.is_dir(follow_symlinks=False) else e.name, e) for e in os.scandir(directory)]
        except OSError:
            return
        entries.sort(key=lambda pair: pair[0])
        for ordered_name, entry in entries:
            key = f"{rel}{ordered_name}"
            if ordered_name.endswith("/"):
                if after is not None and key < after and not after.startswith(key):
                    continue  # every key in here sorts before the resume point
                if prefix_rel and not key.startswith(prefix_rel) and not prefix_rel.startswith(key):
                    continue
                yield from self._iter_keys_sorted(Path(entry.path), key, prefix_rel, after)
            elif (
                not entry.is_symlink()  # a link would be unlinked *through*, deleting its target
                and not entry.name.endswith(".meta.json")
                and (not prefix_rel or key.startswith(prefix_rel))
                and (after is None or key > after)
            ):
                yield key

    def _list_page_sync(self, prefix: str, page_token: str | None, limit: int) -> dict[str, Any]:
        prefix_rel = prefix.replace("\\", "/").strip("/")
        keys: list[str] = []
        if not self._root.exists():
            return {"keys": keys, "next_page_token": None}
        for key in self._iter_keys_sorted(self._root, "", prefix_rel, page_token):
            if len(keys) == limit:
                return {"keys": keys, "next_page_token": keys[-1]}
            keys.append(key)
        return {"keys": keys, "next_page_token": None}

    def _copy_sync(self, src: Path, dst: Path) -> None:
        if not src.exists():
            raise NotFoundError("storage object", str(src))
        _refuse_a_place_that_is_lost(self._root, self._require_mount)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        src_meta = self._meta_path_for(src)
        if src_meta.exists():
            shutil.copyfile(src_meta, self._meta_path_for(dst))

    # --- IObjectStorageAdapter contract ------------------------------

    async def put_object(
        self,
        key: str,
        stream: AsyncIterator[bytes],
        mime_type: str,
        metadata: dict[str, str] | None = None,
    ) -> ObjectRef:
        path = self._path_for(key)
        chunks: list[bytes] = []
        async for chunk in stream:
            chunks.append(chunk)
        data = b"".join(chunks)
        ref = await asyncio.to_thread(self._write_sync, path, data, mime_type, metadata or {})
        logger.info("storage_put_object", backend=BACKEND_KEY, key=loggable_storage_key(key), size_bytes=ref.size_bytes)
        return ObjectRef(key=key, etag=ref.etag, size_bytes=ref.size_bytes)

    async def get_object(self, key: str) -> AsyncIterator[bytes]:
        """Stream the object from disk, ``_CHUNK_SIZE`` bytes per read (#1666).

        The file is opened before returning, so a missing object raises
        ``NotFoundError`` here rather than mid-stream; each chunk is then read
        only when the consumer asks for it. The previous version read the whole
        file and sliced the in-memory copy — an iterator in the signature, a
        full buffer underneath.
        """
        path = self._path_for(key)
        try:
            handle = await asyncio.to_thread(path.open, "rb")
        except FileNotFoundError as exc:
            raise NotFoundError("storage object", key) from exc

        async def _iter() -> AsyncIterator[bytes]:
            try:
                while chunk := await asyncio.to_thread(handle.read, _CHUNK_SIZE):
                    yield chunk
            finally:
                handle.close()

        return _iter()

    async def delete_object(self, key: str) -> None:
        path = self._path_for(key)
        await asyncio.to_thread(self._delete_sync, path)
        logger.info("storage_delete_object", backend=BACKEND_KEY, key=loggable_storage_key(key))

    async def delete_prefix(self, prefix: str) -> int:
        # SEC-004 — block over-broad prefixes (empty key ⇒ ``t//`` ⇒ all tenants)
        # before sanitisation collapses the path.
        _require_tenant_scoped_prefix(prefix)
        prefix_rel = _sanitize_key(prefix)
        prefix_path = (self._root / prefix_rel).resolve()
        if self._root != prefix_path and self._root not in prefix_path.parents:
            raise ValueError(f"Resolved prefix escapes storage root: {prefix!r}")
        count = await asyncio.to_thread(self._delete_prefix_sync, prefix_path, prefix_rel)
        logger.info("storage_delete_prefix", backend=BACKEND_KEY, prefix=loggable_storage_key(prefix), deleted=count)
        return count

    async def list_objects(self, prefix: str, page_token: str | None = None) -> dict[str, Any]:
        # Paged like a bucket listing (#1834): the token is the last key returned, a
        # page holds at most ``LIST_PAGE_SIZE`` keys, and nothing here materialises
        # the whole tree — a reconciliation walks every object of every tenant.
        return await asyncio.to_thread(self._list_page_sync, prefix, page_token, LIST_PAGE_SIZE)

    async def head_object(self, key: str) -> ObjectMetadata:
        path = self._path_for(key)
        if not await asyncio.to_thread(path.exists):
            raise NotFoundError("storage object", key)
        stat = await asyncio.to_thread(path.stat)
        meta = await asyncio.to_thread(self._read_meta_sync, path)
        return ObjectMetadata(
            key=key,
            size_bytes=stat.st_size,
            content_type=meta.get("content_type"),
            etag=meta.get("etag", ""),
            last_modified=str(stat.st_mtime),
            user_metadata=meta.get("user_metadata", {}),
        )

    def presign_download_url(
        self,
        key: str,
        ttl_seconds: int = 900,
        response_disposition: str | None = None,
        *,
        tenant_key: str | None = None,
        attachment_id: str | None = None,
    ) -> str:
        # Validate the key so we never sign an unsafe path.
        _sanitize_key(key)
        payload: dict[str, Any] = {
            "op": "download",
            "key": key,
            "exp": int(time.time()) + ttl_seconds,
            "disposition": response_disposition,
        }
        # Bind the token to its tenant + attachment so a self-contained token URL
        # cannot be replayed against another tenant's object (SEC-001). The
        # redemption endpoint cross-checks the key prefix against this claim.
        if tenant_key is not None:
            payload["tenant_key"] = tenant_key
        if attachment_id is not None:
            payload["aid"] = attachment_id
        token = self._make_token(payload)
        return f"{self._public_base_url}/{token}"

    def presign_upload_url(self, key: str, mime_type: str, ttl_seconds: int = 900) -> str:
        _sanitize_key(key)
        token = self._make_token(
            {
                "op": "upload",
                "key": key,
                "mime_type": mime_type,
                "max_size": self._max_object_size_bytes,
                "exp": int(time.time()) + ttl_seconds,
            }
        )
        return f"{self._public_base_url}/{token}"

    async def copy_object(self, src_key: str, dst_key: str) -> None:
        src = self._path_for(src_key)
        dst = self._path_for(dst_key)
        await asyncio.to_thread(self._copy_sync, src, dst)
        logger.info(
            "storage_copy_object",
            backend=BACKEND_KEY,
            src=loggable_storage_key(src_key),
            dst=loggable_storage_key(dst_key),
        )

    async def health_check(self) -> dict[str, Any]:
        def _probe() -> tuple[bool, str | None]:
            try:
                _refuse_a_place_that_is_lost(self._root, self._require_mount)
                self._root.mkdir(parents=True, exist_ok=True)
                probe = self._root / ".health_check"
                probe.write_text("ok", encoding="utf-8")
                probe.unlink(missing_ok=True)
                return True, None
            except OSError as exc:
                return False, str(exc)

        ready, reason = await asyncio.to_thread(_probe)
        result: dict[str, Any] = {
            "backend": BACKEND_KEY,
            "root": str(self._root),
            "ready": ready,
        }
        if reason is not None:
            result["reason"] = reason
        return result

    async def delete_for_user(self, tenant_key: str, user_key: str, scope: str) -> StorageErasureResult:
        """REQ-025 erasure hook — delete the objects of a user's records.

        Each object goes together with its WebP renditions (#1760), unless another
        record still holds it (#1770, :func:`erase_user_objects`). Without a wired
        attachment repository nothing is reached (Lauf 2 wires it through the DI
        provider).
        """
        result = await erase_user_objects(self, self._attachment_repo, tenant_key, user_key, scope)
        logger.info(
            "storage_delete_for_user",
            backend=BACKEND_KEY,
            tenant=log_tenant(tenant_key),
            scope=scope,
            deleted=result.removed,
            retained_shared=result.retained_shared,
        )
        return result

    async def strip_exif_for_user(self, tenant_key: str, user_key: str, scope: str) -> int:
        """REQ-025 erasure hook — strip EXIF from a user's images.

        Walks the attachments catalog and rewrites each image with metadata
        removed. HEIC/HEIF cannot be re-encoded without ``pillow-heif`` (SEC-005):
        such images are **not** stripped, counted as ``skipped_unsupported`` and
        logged per object (``exif_strip_unsupported_format``, mime type only — no
        image content) so the erasure audit surfaces the residual GPS/EXIF risk
        instead of silently leaving it. Returns the number of images stripped.
        """
        if self._attachment_repo is None:
            return 0
        categories = _scope_to_categories(scope)
        if categories is not None and not categories:
            return 0
        attachments = await asyncio.to_thread(self._attachment_repo.find_by_user, tenant_key, user_key, categories)
        rewritten = 0
        skipped_unsupported = 0
        skipped_over_limit = 0
        for att in attachments:
            if not (att.mime_type or "").startswith("image/"):
                continue
            if is_unsupported_photo_format(att.mime_type):
                skipped_unsupported += 1
                logger.warning(
                    "exif_strip_unsupported_format",
                    backend=BACKEND_KEY,
                    tenant=log_tenant(tenant_key),
                    mime_type=att.mime_type,
                )
                continue
            path = self._path_for(att.storage_key)
            if not await asyncio.to_thread(path.exists):
                continue
            data = await asyncio.to_thread(self._read_sync, path)
            stripped = await asyncio.to_thread(strip_exif_of_stored_object, data, att.mime_type)
            if stripped is None:
                # #2108 — above the stored-object pixel ceiling: left as it is,
                # counted and logged so the audit shows the residual metadata.
                skipped_over_limit += 1
                logger.warning(
                    "exif_strip_over_pixel_limit",
                    backend=BACKEND_KEY,
                    tenant=log_tenant(tenant_key),
                    mime_type=att.mime_type,
                )
                continue
            await asyncio.to_thread(self._write_sync, path, stripped, att.mime_type, {})
            rewritten += 1
        logger.info(
            "storage_strip_exif_for_user",
            backend=BACKEND_KEY,
            tenant=log_tenant(tenant_key),
            scope=scope,
            rewritten=rewritten,
            skipped_unsupported=skipped_unsupported,
            skipped_over_limit=skipped_over_limit,
        )
        return rewritten

    # --- Token signing / verification --------------------------------

    def _make_token(self, payload: dict[str, Any]) -> str:
        body = base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode("utf-8")).rstrip(b"=")
        sig = hmac.new(self._signing_secret, body, hashlib.sha256).digest()
        sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=")
        return f"{body.decode('ascii')}.{sig_b64.decode('ascii')}"

    def verify_token(self, token: str) -> dict[str, Any] | None:
        """Verify an HMAC token and return its payload, or ``None`` if invalid/expired.

        Used by the API layer (Lauf 2) to redeem a ``presign_*`` URL. Checks
        the signature in constant time and enforces the embedded expiry.
        """
        return verify_token(token, self._signing_secret)


async def erase_user_objects(
    adapter: IObjectStorageAdapter, attachment_repo: Any, tenant_key: str, user_key: str, scope: str
) -> StorageErasureResult:
    """The hard-delete half of an erasure scope, shared by both adapters (#1770).

    Deduplicated uploads give every uploader a record of their own over one
    stored object. The subject's records in *scope* are the ones this erasure
    removes (the ArangoDB plan deletes them afterwards); an object any **other**
    record of the tenant still points at stays — another member's upload of the
    same bytes, or the subject's own record in a category the erasure retains.
    Everything else goes with its renditions (#1760).

    One lookup decides for the whole set, excluding every record being removed,
    so two of the subject's own records over one object do not keep each other's
    bytes alive.
    """
    if attachment_repo is None:
        return StorageErasureResult()
    categories = _scope_to_categories(scope)
    if categories is not None and not categories:
        # Empty category set ⇒ scope matches no category (e.g. user_personal
        # before profile/user_notes categories exist). Touch nothing.
        return StorageErasureResult()
    attachments = await asyncio.to_thread(attachment_repo.find_by_user, tenant_key, user_key, categories)
    if not attachments:
        return StorageErasureResult()
    held_elsewhere = await asyncio.to_thread(
        functools.partial(
            attachment_repo.storage_keys_held_elsewhere,
            tenant_key=tenant_key,
            storage_keys=sorted({att.storage_key for att in attachments}),
            excluding=[att.key for att in attachments if att.key is not None],
        )
    )
    removed = 0
    retained = 0
    deleted_objects: set[str] = set()
    for att in attachments:
        if att.storage_key in held_elsewhere:
            retained += 1
            continue
        if att.storage_key not in deleted_objects:
            await adapter.delete_object(att.storage_key)
            # #1760 — the renditions go with the original; once the ArangoDB
            # plan removes the attachment record nothing points at them.
            for rendition in rendition_keys(att.storage_key, att.mime_type):
                await adapter.delete_object(rendition)
            deleted_objects.add(att.storage_key)
        removed += 1
    return StorageErasureResult(removed=removed, retained_shared=retained)


def _erasure_scope_categories():  # type: ignore[no-untyped-def]
    """Return the REQ-025 §3.1 erasure-scope → category-set mapping.

    Built lazily so importing this module does not pull the enum eagerly
    (avoids any import-order coupling). The single source of truth for which
    attachment categories each erasure scope covers — extend here, never in the
    adapters or the erasure task.
    """
    from app.common.enums import AttachmentCategory

    return {
        # Hard-delete scope. No personal categories exist in the enum yet, so
        # this is intentionally empty (touch nothing) rather than ``None``
        # (touch everything) — a non-empty mapping would silently hard-delete
        # the user's documentation photos.
        "user_personal": (),
        # Anonymise scope: every documentation category that belongs to the
        # tenant record. ``plant`` = REQ-034 gallery (REQ-034 §5).
        "user_diary_attachments": (
            AttachmentCategory.DIARY,
            AttachmentCategory.IPM,
            AttachmentCategory.HARVEST,
            AttachmentCategory.POST_HARVEST,
            AttachmentCategory.TASK,
            AttachmentCategory.PLANT,
            AttachmentCategory.GARDEN_PLAN_UNDERLAY,
            # REQ-053 GP-FR-051 (WP 8.18): the photos of a bed belong to the garden like the plan's underlay.
            AttachmentCategory.LOCATION,
        ),
        # Hard-delete scope: REQ-010 user-contributed pest reference images.
        # No retention obligation, so the binary objects are removed outright
        # (the link documents go via the ArangoDB DELETE_ORDER pass).
        "user_pest_reference_images": (AttachmentCategory.PEST_REFERENCE,),
    }


def _scope_to_categories(scope: str):  # type: ignore[no-untyped-def]
    """Map a REQ-025 erasure scope string to attachment categories.

    Return-value contract (consumed by ``delete_for_user`` /
    ``strip_exif_for_user``):

    - ``None`` means *every* category — used by the ``"all"`` legacy scope.
    - An empty list ``[]`` means *no category matches* — the caller MUST treat
      this as "touch nothing", never as "touch everything". This is the safe
      default for the ``user_personal`` hard-delete scope as long as no
      personal categories (``profile`` / ``user_notes``) exist in the
      ``AttachmentCategory`` enum.
    - A non-empty list restricts the lookup to those categories.

    Recognised REQ-025 §3.1 erasure scopes (``STORAGE_CLEANUP_RULES``):

    - ``user_personal`` → personal attachments that are hard-deleted. The
      ``AttachmentCategory`` enum currently has no ``profile`` / ``user_notes``
      members, so this resolves to ``[]`` (nothing). The mapping below is the
      single place to extend once those categories ship — no adapter change.
    - ``user_diary_attachments`` → documentation photos that stay attached to
      the tenant record and are only anonymised (``diary``, ``ipm``,
      ``harvest``, ``post_harvest``, ``task``, ``plant`` — ``plant`` is the
      REQ-034 plant-photo gallery, classified under this scope per REQ-034 §5; ``garden_plan_underlay`` is the
      plan's background picture, GP-FR-033; ``location`` the photos of a bed, GP-FR-051).
    - ``user_pest_reference_images`` → REQ-010 user-contributed pest reference
      images (``pest_reference``). Hard-deleted (no retention obligation).

    For backward compatibility the legacy ``"all"`` scope and a comma-separated
    list of raw ``AttachmentCategory`` values are still accepted; unknown
    values are ignored.
    """
    from app.common.enums import AttachmentCategory

    if not scope or scope == "all":
        return None

    erasure_scopes = _erasure_scope_categories()
    if scope in erasure_scopes:
        # Known REQ-025 scope — resolve to its concrete category set (possibly
        # empty for ``user_personal`` until personal categories exist).
        return list(erasure_scopes[scope])

    # Legacy / explicit comma-separated category list.
    categories = []
    for raw in scope.split(","):
        value = raw.strip()
        try:
            categories.append(AttachmentCategory(value))
        except ValueError:
            continue
    return categories or None


def verify_token(token: str, signing_secret: bytes | str) -> dict[str, Any] | None:
    """Stateless verification of a local-fs signed token (module-level helper).

    Returns the decoded payload dict when the signature is valid and the token
    has not expired; otherwise ``None``. Exposed at module level so Lauf 2 / the
    API layer can verify without instantiating the adapter.
    """
    secret = signing_secret.encode("utf-8") if isinstance(signing_secret, str) else signing_secret
    try:
        body_str, sig_str = token.split(".", 1)
    except ValueError:
        return None
    body = body_str.encode("ascii")
    expected = hmac.new(secret, body, hashlib.sha256).digest()
    try:
        provided = base64.urlsafe_b64decode(sig_str + "=" * (-len(sig_str) % 4))
    except (ValueError, TypeError):  # fmt: skip
        return None
    if not hmac.compare_digest(expected, provided):
        return None
    try:
        payload_bytes = base64.urlsafe_b64decode(body_str + "=" * (-len(body_str) % 4))
        payload = json.loads(payload_bytes.decode("utf-8"))
    except (ValueError, TypeError, json.JSONDecodeError):  # fmt: skip
        return None
    exp = payload.get("exp")
    if not isinstance(exp, int) or exp < int(time.time()):
        return None
    return payload
