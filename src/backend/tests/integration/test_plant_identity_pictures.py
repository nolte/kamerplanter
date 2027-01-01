"""REQ-055 §17.2, F-41 - public pictures over the real services, a real ArangoDB and real files."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import re
from datetime import UTC, datetime
from typing import Any

import pytest
from PIL import Image

from app.api.v1.auth.router import limiter
from app.common.enums import AttachmentCategory
from app.data_access.arango import collections as col
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.domain.engines.public_media_address_engine import PublicImage
from app.domain.engines.storage import thumbnail_generator
from app.domain.engines.storage.thumbnail_generator import metadata_keys
from app.main import app
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_http import Garden
from tests.support.plant_identity_pictures import Pictures
from tests.support.plant_identity_world import ADDRESSES, A, B, audit, lay_out, profile_of, put
from tests.support.seed_boot import create_database

pytestmark = pytest.mark.usefixtures("arango_db")

MEDIA = "/api/v1/public/media/"
UNKNOWN = f"{MEDIA}{'A' * 128}"


@pytest.fixture(scope="module")
def database():
    name = run_database_name("plant_identity_pictures")
    system, db = create_database(name)
    yield db
    system.delete_database(name)


@pytest.fixture
def db(database):
    limiter.reset()
    lay_out(database)
    for name in (col.ATTACHMENTS, col.PLANT_DIARY_ENTRIES):
        database.collection(name).truncate()
    put(database, col.USERS, _key="me", email="me@example.org")
    yield database
    app.dependency_overrides.clear()


@pytest.fixture
def pictures(db, tmp_path, monkeypatch) -> Pictures:
    return Pictures(db, tmp_path, monkeypatch)


@pytest.fixture
def garden(db) -> Garden:
    return Garden(db, public=True)


def _shared(garden: Garden, plant: str = "p1", **fields: Any) -> dict[str, Any]:
    """Give the plant a public profile and say what the public sees of it."""
    created = garden.call("POST", plant, **fields)
    assert created.status_code == 201, created.text
    assert garden.call("PUT", plant, "/visibility", visibility="public").status_code == 200
    return _seen(garden, plant)


def _seen(garden: Garden, plant: str = "p1") -> dict[str, Any]:
    return garden.call("GET", plant, "/preview?visibility=public").json()["profile"]


def _stored(db, plant: str = "p1", **fields: Any) -> None:
    db.collection(col.PLANT_IDENTITIES).update({"_key": profile_of(db, plant)["_key"], **fields})


def _answer(response) -> tuple[int, dict[str, Any], dict[str, str]]:
    """Without what differs for two requests of the same address too, and without the address as it was sent."""
    body = {name: value for name, value in response.json().items() if name not in ("error_id", "timestamp", "path")}
    headers = {name: value for name, value in response.headers.items() if name not in ("x-request-id", "date")}
    headers["content-length"] = str(int(headers["content-length"]) - len(response.json()["path"].encode()))
    return response.status_code, body, headers


# ── acceptance-1: an address that says nothing ────────────────────────


def test_a_public_profile_shows_its_two_pictures_to_everybody(pictures, garden) -> None:
    avatar, header = pictures.of_plant(), pictures.of_diary()
    seen = _shared(garden, avatar_attachment_id=avatar, header_attachment_id=header)
    visitor = pictures.visitor()
    for url, edge in ((seen["avatar_url"], 512), (seen["header_url"], 1280)):
        assert url.startswith(MEDIA)
        answer = visitor.get(url)
        assert answer.status_code == 200, answer.text
        assert answer.headers["content-type"] == "image/webp"
        assert answer.headers["cache-control"] == "public, max-age=300"
        assert answer.headers["x-content-type-options"] == "nosniff"
        assert answer.headers["content-disposition"] == "inline"
        assert "set-cookie" not in answer.headers
        assert max(Image.open(io.BytesIO(answer.content)).size) == edge


def test_neither_address_nor_answer_names_anything_internal(db, pictures, garden) -> None:
    """PS-ACC-030. The keys are long ones, so that no chance meeting in the ciphertext makes this red."""
    avatar = pictures.of_plant()
    seen = _shared(garden, avatar_attachment_id=avatar)
    photo = pictures.repo.get(avatar, A)
    answer = pictures.visitor().get(seen["avatar_url"])
    opaque = seen["avatar_url"].removeprefix(MEDIA)
    readable = [
        json.dumps(seen).encode(),
        base64.urlsafe_b64decode(opaque + "=" * (-len(opaque) % 4)),
        json.dumps(dict(answer.headers)).encode(),
        answer.content,
    ]
    secret = [photo.storage_key, photo.storage_key.rsplit("/", 1)[1].split(".")[0], photo.sha256, avatar, A]
    secret += [profile_of(db, "p1")["_key"], "garten-hinterhof", "presign", "/attachments/", "X-Amz-"]
    for text in readable:
        assert [word for word in secret if word.encode() in text] == []


def test_the_garden_gets_its_own_addresses_beside_the_profile_and_never_in_it(pictures, garden) -> None:
    avatar = pictures.of_plant()
    garden.call("POST", "p1", avatar_attachment_id=avatar)
    answer = garden.call("GET", "p1", "/preview?visibility=public").json()
    assert answer["member_avatar_url"] == f"/api/v1/t/{A}/attachments/{avatar}/thumbnails/512"
    assert answer["member_header_url"] is None
    assert avatar not in json.dumps(answer["profile"])
    assert pictures.visitor().get(answer["profile"]["avatar_url"]).status_code == 404  # not shared yet


# ── acceptance-2: no capture data ─────────────────────────────────────


def test_the_bytes_hold_no_capture_data_even_when_the_original_does(pictures, garden) -> None:
    """PS-ACC-033, with ``STORAGE_STRIP_EXIF=false``."""
    avatar = pictures.of_plant()
    seen = _shared(garden, avatar_attachment_id=avatar, header_attachment_id=avatar)
    path = pictures.storage._path_for(pictures.repo.get(avatar, A).storage_key)
    assert b"SecretPhone X" in path.read_bytes()
    visitor = pictures.visitor()
    for url in (seen["avatar_url"], seen["header_url"]):
        data = visitor.get(url).content
        assert metadata_keys(data) == []
        assert not any(mark in data for mark in (b"Exif", b"SecretPhone X", b"TestCam", b"2026:08:04"))
        assert max(Image.open(io.BytesIO(data)).size) <= 1280


# ── acceptance-3: old addresses end at once ───────────────────────────


def _suspend(db, garden) -> None:
    """What the operator's block will do (F-42): status and epoch in one write."""
    _stored(db, status="suspended", status_reason="operator", publication_epoch=99)


TRIGGERS = {
    "withdrawn": lambda db, garden: garden.call("PUT", "p1", "/visibility", visibility="internal"),
    "link only": lambda db, garden: garden.call("PUT", "p1", "/visibility", visibility="unlisted"),
    "paused": lambda db, garden: garden.call("POST", "p1", "/status", status="paused"),
    "archived": lambda db, garden: garden.call("POST", "p1", "/status", status="archived"),
    "suspended": _suspend,
    "new address": lambda db, garden: garden.call("PUT", "p1", "/slug", public_slug="lotte"),
    "deleted": lambda db, garden: garden.call("DELETE", "p1", confirm_slug="mona"),
    "other photo": lambda db, garden: garden.call("PATCH", "p1", avatar_attachment_id=None),
    "plant gone": lambda db, garden: db.collection(col.PLANT_INSTANCES).delete("p1"),
}


@pytest.mark.parametrize("trigger", list(TRIGGERS))
def test_what_ends_a_publication_ends_its_addresses(db, pictures, garden, trigger) -> None:
    """PS-ACC-038."""
    avatar = pictures.of_plant()
    seen = _shared(garden, public_slug="mona", avatar_attachment_id=avatar)
    other = _shared(garden, "p2", avatar_attachment_id=pictures.of_plant("p2"))
    visitor = pictures.visitor()
    assert visitor.get(seen["avatar_url"]).status_code == 200
    done = TRIGGERS[trigger](db, garden)
    assert getattr(done, "status_code", 200) in (200, 204), done.text
    assert visitor.get(seen["avatar_url"]).status_code == 404
    assert visitor.get(other["avatar_url"]).status_code == 200
    if trigger in ("link only", "paused", "archived", "new address"):
        again = _seen(garden)["avatar_url"]
        assert again != seen["avatar_url"]
        assert visitor.get(again).status_code == 200


def test_resuming_does_not_bring_an_old_address_back(pictures, garden) -> None:
    seen = _shared(garden, avatar_attachment_id=pictures.of_plant())
    for status in ("paused", "active"):
        garden.call("POST", "p1", "/status", status=status)
    visitor = pictures.visitor()
    assert visitor.get(seen["avatar_url"]).status_code == 404
    assert visitor.get(_seen(garden)["avatar_url"]).status_code == 200


# ── acceptance-4: only a finished rendition ───────────────────────────


def _only_renditions(pictures: Pictures) -> bool:
    return all(re.search(r"_t(512|1280)\.webp$", key) for key in pictures.storage.read)


def test_without_a_rendition_there_is_no_picture_and_none_is_ordered(pictures, garden) -> None:
    seen = _shared(garden, avatar_attachment_id=pictures.of_plant(rendered=False))
    pictures.storage.read.clear()
    pictures.queued.clear()
    assert pictures.visitor().get(seen["avatar_url"]).status_code == 404
    assert len(pictures.storage.read) == 1
    assert _only_renditions(pictures)
    assert pictures.queued == []


@pytest.mark.parametrize("why", ["above the pixel limit", "no format with renditions"])
def test_a_photo_that_gets_no_rendition_has_no_address(db, pictures, garden, monkeypatch, why) -> None:
    avatar = pictures.of_plant(rendered=False)
    seen = _shared(garden, avatar_attachment_id=avatar)
    if why == "above the pixel limit":
        monkeypatch.setattr(thumbnail_generator.ThumbnailGenerator, "generate", _too_large)
        assert pictures.render(avatar)["reason"] == "renditions_failed"
    else:
        db.collection(col.ATTACHMENTS).update({"_key": avatar, "mime_type": "image/heic"})
    pictures.storage.read.clear()
    assert _seen(garden)["avatar_url"] is None
    assert pictures.visitor().get(seen["avatar_url"]).status_code == 404
    assert pictures.storage.read == []


def _too_large(*_: Any) -> None:
    from app.common.exceptions import ImagePixelLimitError

    raise ImagePixelLimitError(1)


def test_serving_never_reads_an_original(pictures, garden) -> None:
    photo = pictures.of_plant()
    seen = _shared(garden, avatar_attachment_id=photo, header_attachment_id=photo)
    pictures.storage.read.clear()
    visitor = pictures.visitor()
    assert {visitor.get(seen[name]).status_code for name in ("avatar_url", "header_url")} == {200}
    assert len(pictures.storage.read) == 2
    assert _only_renditions(pictures)


# ── acceptance-5: only photos of this plant ───────────────────────────


@pytest.mark.parametrize("field", ["avatar_attachment_id", "header_attachment_id"])
def test_only_a_photo_of_this_plant_in_this_garden_is_taken(db, pictures, garden, field) -> None:
    """Every other one answers exactly like one that does not exist."""
    strangers = {
        "another plant's": pictures.of_plant("p2"),
        "another plant's diary": pictures.of_diary("p2"),
        "another garden's": pictures.of_plant("b1", B),
        "of no plant": pictures.upload(),
        "another category": pictures.of_plant(category=AttachmentCategory.TASK),
        "named by this plant, of another garden": pictures.of_plant("p1", B),
        "missing": "missing",
    }
    db.collection(col.PLANT_DIARY_ENTRIES).insert(
        {"tenant_key": B, "plant_key": "p1", "photo_refs": [strangers["of no plant"]]}
    )
    garden.call("POST", "p1")
    before = profile_of(db, "p1")
    answers = {}
    for name, photo in strangers.items():
        refused = [garden.call("PATCH", "p1", **{field: photo}), garden.call("POST", "p3", **{field: photo})]
        for response in refused:
            assert response.status_code == 404, (name, response.text)
        answers[name] = re.sub(re.escape(photo), "<photo>", json.dumps(_answer(refused[0])[:2]))
    assert len(set(answers.values())) == 1, answers
    assert profile_of(db, "p1") == before
    assert profile_of(db, "p3") is None
    for photo in (pictures.of_plant(), pictures.of_diary(), None):
        taken = garden.call("PATCH", "p1", **{field: photo})
        assert (taken.status_code, taken.json()[field]) == (200, photo)


def test_a_new_profile_starts_with_the_cover_photo_of_the_plant(db, pictures, garden) -> None:
    """§9.2."""
    for plant in ("p1", "p2"):
        cover = pictures.of_plant(plant)
        db.collection(col.PLANT_INSTANCES).update({"_key": plant, "cover_photo_ref": cover})
    created = garden.call("POST", "p1").json()
    assert created["avatar_attachment_id"] == db.collection(col.PLANT_INSTANCES).get("p1")["cover_photo_ref"]
    assert created["header_attachment_id"] is None
    assert garden.call("POST", "p2", avatar_attachment_id=None).json()["avatar_attachment_id"] is None
    db.collection(col.PLANT_INSTANCES).update({"_key": "p3", "cover_photo_ref": "gone"})
    assert garden.call("POST", "p3").json()["avatar_attachment_id"] is None


# ── Every "no" is the same one ────────────────────────────────────────


def test_every_no_answers_the_same(db, pictures, garden) -> None:
    avatar = pictures.of_plant()
    seen = _shared(garden, avatar_attachment_id=avatar, header_attachment_id=pictures.of_plant(rendered=False))
    key = profile_of(db, "p1")["_key"]
    epoch = profile_of(db, "p1")["publication_epoch"]
    made = {
        "never shown": PublicImage(key, epoch, pictures.of_plant(), 512),
        "avatar in the other size": PublicImage(key, epoch, avatar, 1280),
        "avatar in a size without a place": PublicImage(key, epoch, avatar, 128),
        "old epoch": PublicImage(key, epoch - 1, avatar, 512),
        "no such profile": PublicImage("nobody", epoch, avatar, 512),
        "a path as a key": PublicImage("tenants/ten_a", epoch, avatar, 512),
    }
    asked = {name: f"{MEDIA}{ADDRESSES.address_of(image)}" for name, image in made.items()}
    asked |= {"made up": UNKNOWN, "far too long": f"{MEDIA}{'A' * 5000}", "no base64": f"{MEDIA}%C3%A4"}
    asked["no rendition yet"] = seen["header_url"]
    visitor = pictures.visitor()
    answers = {name: _answer(visitor.get(url)) for name, url in asked.items()}
    shown = seen["avatar_url"]
    answers["turned off here"] = _answer(pictures.visitor(public=False).get(shown))
    for name, fields in {
        "internal": {"visibility": "internal"},
        "suspended": {"status": "suspended", "status_reason": "operator"},
    }.items():
        before = {field: profile_of(db, "p1").get(field) for field in ("visibility", "status", "status_reason")}
        _stored(db, **fields)
        answers[name] = _answer(pictures.visitor().get(shown))
        _stored(db, **before)
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": "hemp"})
    answers["regulated species"] = _answer(pictures.visitor().get(shown))
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": "monstera"})
    for status in ("suspended", "pending_deletion"):
        db.collection(col.TENANTS).update({"_key": A, "status": status})
        answers[f"garden {status}"] = _answer(pictures.visitor().get(shown))
    db.collection(col.TENANTS).update({"_key": A, "status": "active"})
    pictures.storage.fails_with = ConnectionError("storage of ten_a is down")
    answers["storage down"] = _answer(pictures.visitor().get(shown))
    pictures.storage.fails_with = None

    expected = answers["made up"]
    assert (expected[0], expected[1]["error_code"], expected[2]["cache-control"]) == (
        404,
        "public_media.not_found",
        "no-store",
    )
    assert {name: answer for name, answer in answers.items() if answer != expected} == {}
    assert pictures.visitor().get(shown).status_code == 200  # all of it was undone: nothing else kept it away


def test_without_a_secret_of_its_own_an_installation_has_no_public_pictures(db, pictures) -> None:
    """A key everybody knows would let everybody make addresses."""
    garden = Garden(db, public=True, addresses=None)
    seen = _shared(garden, avatar_attachment_id=pictures.of_plant())
    assert seen["avatar_url"] is None
    image = PublicImage(profile_of(db, "p1")["_key"], 1, "x", 512)
    assert pictures.visitor(addresses=None).get(f"{MEDIA}{ADDRESSES.address_of(image)}").status_code == 404


# ── A photo that is a photo of the plant no longer ────────────────────


def _night(db) -> int:
    return ArangoPlantIdentityRepository(db).settle_leftovers(now=datetime.now(UTC))


def test_deleting_a_photo_takes_it_off_the_profile(db, pictures, garden) -> None:
    avatar, header = pictures.of_plant(), pictures.of_plant()
    seen = _shared(garden, avatar_attachment_id=avatar, header_attachment_id=header)
    asyncio.run(pictures.gallery.delete_photo("p1", avatar, tenant_key=A))
    profile = profile_of(db, "p1")
    assert (profile.get("avatar_attachment_id"), profile["header_attachment_id"]) == (None, header)
    last = audit(db)[-1]
    assert (last["action"], last["details"]) == ("identity.changed", {"fields": ["avatar_attachment_id"]})
    assert last["actor"]["kind"] == "system"
    visitor = pictures.visitor()
    assert visitor.get(seen["avatar_url"]).status_code == 404
    assert visitor.get(seen["header_url"]).status_code == 200


def test_a_photo_that_the_profile_cannot_let_go_of_is_not_deleted(db, pictures, garden, monkeypatch) -> None:
    """The gallery would name a record that is gone; asked again, it is deleted."""
    avatar = pictures.of_plant()
    _shared(garden, avatar_attachment_id=avatar)
    from app.data_access.arango import attachment_repository

    def fails(*_: Any, **__: Any) -> None:
        raise RuntimeError

    with monkeypatch.context() as patched:
        patched.setattr(attachment_repository, "let_go_of_photo", fails)
        with pytest.raises(RuntimeError):
            asyncio.run(pictures.gallery.delete_photo("p1", avatar, tenant_key=A))
    assert pictures.repo.get(avatar, A) is not None
    asyncio.run(pictures.gallery.delete_photo("p1", avatar, tenant_key=A))
    assert pictures.repo.get(avatar, A) is None
    assert "avatar_attachment_id" not in profile_of(db, "p1")


def test_the_night_takes_off_what_is_no_photo_of_the_plant_any_more(db, pictures, garden) -> None:
    """A diary entry that lets go of a photo does not delete it. The public does not wait for the night."""
    diary, kept = pictures.of_diary(), pictures.of_plant()
    seen = _shared(garden, avatar_attachment_id=diary, header_attachment_id=kept)
    visitor = pictures.visitor()
    assert visitor.get(seen["avatar_url"]).status_code == 200
    assert _night(db) == 0
    db.collection(col.PLANT_DIARY_ENTRIES).update({"_key": f"d_{diary}", "photo_refs": []})
    assert visitor.get(seen["avatar_url"]).status_code == 404
    assert _night(db) == 1
    profile = profile_of(db, "p1")
    assert ("avatar_attachment_id" in profile, profile["header_attachment_id"]) == (False, kept)
    assert _night(db) == 0


def test_the_night_leaves_a_garden_that_is_being_imported_alone(db, pictures, garden) -> None:
    diary = pictures.of_diary()
    _shared(garden, avatar_attachment_id=diary)
    db.collection(col.PLANT_DIARY_ENTRIES).truncate()
    db.collection(col.TENANTS).update({"_key": A, "status": "importing"})
    assert _night(db) == 0
    assert profile_of(db, "p1")["avatar_attachment_id"] == diary
