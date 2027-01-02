"""REQ-055 §17.2, F-41 - public pictures over the real services, a real ArangoDB and real files."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import re
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from arango.exceptions import ServerConnectionError
from httpx import Response
from PIL import Image
from structlog.testing import capture_logs

from app.api.v1.auth.router import limiter
from app.common.enums import AttachmentCategory
from app.data_access.arango import collections as col
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.storage.s3_adapter import S3StorageAdapter
from app.domain.engines.public_media_address_engine import PublicImage
from app.domain.engines.storage import thumbnail_generator
from app.domain.engines.storage.thumbnail_generator import metadata_keys
from app.main import app
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_http import Garden
from tests.support.plant_identity_pictures import Pictures
from tests.support.plant_identity_public import accesses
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
        assert answer.headers["x-robots-tag"] == "noindex"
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


def _plant_left(db, garden) -> None:
    """The plant is removed (``removed_on``): its profile goes to the archive in the same write."""
    ArangoPlantInstanceRepository(db).update_fields("p1", {"removed_on": "2026-11-13"})
    assert profile_of(db, "p1")["status"] == "archived"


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
    "plant left the garden": _plant_left,
    "plant in another garden": lambda db, garden: db.collection(col.PLANT_INSTANCES).update(
        {"_key": "p1", "tenant_key": B}
    ),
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
    if trigger in ("link only", "paused", "archived", "new address", "plant left the garden"):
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


def test_a_gif_is_shown_as_one_still_picture(pictures, garden) -> None:
    avatar = pictures.of_plant(form="GIF")
    path = pictures.storage._path_for(pictures.repo.get(avatar, A).storage_key)
    assert b"SecretPhone X" in path.read_bytes()
    seen = _shared(garden, avatar_attachment_id=avatar)
    answer = pictures.visitor().get(seen["avatar_url"])
    assert (answer.status_code, answer.headers["content-type"]) == (200, "image/webp")
    shown = Image.open(io.BytesIO(answer.content))
    assert (shown.format, getattr(shown, "n_frames", 1)) == ("WEBP", 1)
    assert b"SecretPhone X" not in answer.content


def test_from_an_s3_storage_it_is_the_same_picture_and_no_address_of_the_storage(pictures, garden) -> None:
    """The real adapter over a client that answers ``GetObject`` only. Any other call, a presigned one too, fails."""
    photo = pictures.of_plant()
    seen = _shared(garden, avatar_attachment_id=photo, header_attachment_id=pictures.of_plant(rendered=False))
    asked: list[str] = []
    opened: list[io.BytesIO] = []
    files = pictures.storage

    class NoSuchKey(Exception):  # noqa: N818 - the name of the service
        pass

    class Client:
        exceptions = SimpleNamespace(NoSuchKey=NoSuchKey)

        def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:  # noqa: N803 - the names of the service
            asked.append(Key)
            if not files._path_for(Key).exists():
                raise NoSuchKey
            opened.append(io.BytesIO(files._path_for(Key).read_bytes()))
            return {"Body": opened[-1]}

    adapter = S3StorageAdapter(
        endpoint_url="https://storage.invalid",
        region="eu-central-1",
        bucket="bk",
        access_key_id="x",
        secret_access_key="y",
        use_path_style=True,
    )
    adapter._client = Client()
    visitor = pictures.visitor()
    local = visitor.get(seen["avatar_url"])
    missing = _answer(visitor.get(UNKNOWN))
    pictures.attachments._storage = adapter
    answer = visitor.get(seen["avatar_url"], follow_redirects=False)
    assert (answer.status_code, answer.content) == (200, local.content)
    assert "location" not in answer.headers
    assert [body.closed for body in opened] == [True]
    assert _answer(visitor.get(seen["header_url"])) == missing
    assert len(asked) == 2
    assert all(re.search(r"_t(512|1280)\.webp$", key) for key in asked)


@pytest.mark.parametrize(
    "headers", [{"Range": "bytes=0-9"}, {"If-None-Match": "*"}, {"If-Modified-Since": "Fri, 01 Jan 2100 00:00:00 GMT"}]
)
def test_a_conditional_or_partial_request_gets_the_whole_picture(pictures, garden, headers) -> None:
    """No 206 and no 304: each would be a second way to say that the picture exists."""
    seen = _shared(garden, avatar_attachment_id=pictures.of_plant())
    visitor = pictures.visitor()
    plain = visitor.get(seen["avatar_url"])
    answer = visitor.get(seen["avatar_url"], headers=headers)
    assert (answer.status_code, answer.content) == (200, plain.content)
    assert {"etag", "last-modified", "accept-ranges", "content-range"} & answer.headers.keys() == set()
    assert _answer(visitor.get(UNKNOWN, headers=headers)) == _answer(visitor.get(UNKNOWN))


def test_head_answers_like_get_without_the_picture(pictures, garden) -> None:
    seen = _shared(
        garden, avatar_attachment_id=pictures.of_plant(), header_attachment_id=pictures.of_plant(rendered=False)
    )
    visitor = pictures.visitor()
    pictures.storage.read.clear()

    def asked(method: str, url: str) -> tuple[int, dict[str, str]]:
        answer = visitor.request(method, url)
        assert (answer.content == b"") is (method == "HEAD")
        headers = {name: value for name, value in answer.headers.items() if name not in ("x-request-id", "date")}
        if "content-length" in headers:  # the "no" repeats method and address as they were sent
            headers["content-length"] = str(int(headers["content-length"]) - len(method + url))
        return answer.status_code, headers

    shown = asked("HEAD", seen["avatar_url"])
    assert shown[0] == 200
    assert shown == asked("GET", seen["avatar_url"])
    refused = [asked(method, url) for method in ("GET", "HEAD") for url in (seen["header_url"], UNKNOWN)]
    assert refused[0][0] == 404
    assert refused == [refused[0]] * 4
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


def test_a_photo_that_stays_as_it_is_does_not_stop_another_change(db, pictures, garden) -> None:
    """A form sends every field. The diary let go of the photo; the public does not see it, the night clears it."""
    diary, other = pictures.of_diary(), pictures.of_plant("p2")
    _shared(garden, avatar_attachment_id=diary)
    db.collection(col.PLANT_DIARY_ENTRIES).truncate()
    sent = garden.call("PATCH", "p1", bio="Neu", avatar_attachment_id=diary, header_attachment_id=None)
    assert sent.status_code == 200, sent.text
    assert (sent.json()["bio"], sent.json()["avatar_attachment_id"]) == ("Neu", diary)
    assert _seen(garden)["avatar_url"] is None
    for changed in ({"header_attachment_id": diary}, {"avatar_attachment_id": other}):
        assert garden.call("PATCH", "p1", bio="Nie", **changed).status_code == 404
    assert profile_of(db, "p1")["bio"] == "Neu"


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


def _database_away(*_: Any, **__: Any) -> None:
    raise ServerConnectionError("no answer")


@pytest.mark.parametrize("why", ["database away", "unreadable"])
def test_a_lookup_that_fails_is_logged_without_naming_the_garden(db, pictures, garden, monkeypatch, why) -> None:
    """The visitor hears "no"; the operator has to hear the rest."""
    avatar = pictures.of_plant()
    seen = _shared(garden, avatar_attachment_id=avatar)
    if why == "database away":
        monkeypatch.setattr(ArangoPlantIdentityRepository, "get_in_open_garden", _database_away)
    else:
        _stored(db, visibility="what somebody wrote")
    visitor = pictures.visitor()
    with capture_logs() as logs:
        assert visitor.get(seen["avatar_url"]).status_code == 404
        assert visitor.get(UNKNOWN).status_code == 404
    told = [line for line in logs if line["event"] == "public_media_unreadable"]
    assert [line["log_level"] for line in told] == ["warning"]
    private = (A, avatar, seen["avatar_url"].removeprefix(MEDIA), "what somebody wrote")
    assert not any(word in str(told) for word in private), told


def test_every_no_answers_the_same(db, pictures, garden, monkeypatch) -> None:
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
    with monkeypatch.context() as away:
        away.setattr(ArangoPlantIdentityRepository, "get_in_open_garden", _database_away)
        answers["database down"] = _answer(pictures.visitor().get(shown))
    _stored(db, visibility="nonsense")
    answers["unreadable profile"] = _answer(pictures.visitor().get(shown))
    _stored(db, visibility="public")
    db.collection(col.ATTACHMENTS).update({"_key": avatar, "byte_size": "nonsense"})
    answers["unreadable photo"] = _answer(pictures.visitor().get(shown))
    db.collection(col.ATTACHMENTS).update({"_key": avatar, "byte_size": 1})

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


PLACES = {"avatar": "header", "header": "avatar"}


@pytest.mark.parametrize("place", list(PLACES))
def test_deleting_a_photo_takes_it_off_the_profile(db, pictures, garden, place) -> None:
    other = PLACES[place]
    gone, kept = pictures.of_plant(), pictures.of_plant()
    seen = _shared(garden, **{f"{place}_attachment_id": gone, f"{other}_attachment_id": kept})
    asyncio.run(pictures.gallery.delete_photo("p1", gone, tenant_key=A))
    profile = profile_of(db, "p1")
    assert (profile.get(f"{place}_attachment_id"), profile[f"{other}_attachment_id"]) == (None, kept)
    last = audit(db)[-1]
    assert (last["action"], last["details"]) == ("identity.changed", {"fields": [f"{place}_attachment_id"]})
    assert last["actor"]["kind"] == "system"
    visitor = pictures.visitor()
    assert visitor.get(seen[f"{place}_url"]).status_code == 404
    assert visitor.get(seen[f"{other}_url"]).status_code == 200


@pytest.mark.parametrize("place", list(PLACES))
def test_a_photo_that_the_profile_cannot_let_go_of_is_not_deleted(db, pictures, garden, monkeypatch, place) -> None:
    """Neither its record nor its files: the gallery would name a picture that is gone. Asked again, it is deleted."""
    photo = pictures.of_plant()
    seen = _shared(garden, **{f"{place}_attachment_id": photo})
    original = pictures.storage._path_for(pictures.repo.get(photo, A).storage_key)
    from app.data_access.arango import attachment_repository

    def fails(*_: Any, **__: Any) -> None:
        raise RuntimeError

    with monkeypatch.context() as patched:
        patched.setattr(attachment_repository, "let_go_of_photo", fails)
        with pytest.raises(RuntimeError):
            asyncio.run(pictures.gallery.delete_photo("p1", photo, tenant_key=A))
    assert pictures.repo.get(photo, A) is not None
    assert original.exists()
    assert pictures.visitor().get(seen[f"{place}_url"]).status_code == 200
    asyncio.run(pictures.gallery.delete_photo("p1", photo, tenant_key=A))
    assert pictures.repo.get(photo, A) is None
    assert not original.exists()
    assert f"{place}_attachment_id" not in profile_of(db, "p1")


def test_a_photo_whose_files_cannot_be_deleted_is_off_the_profile_already(db, pictures, garden, monkeypatch) -> None:
    """In doubt the public sees less. The record stays, so that the photo can be deleted again."""
    avatar = pictures.of_plant()
    _shared(garden, avatar_attachment_id=avatar)

    async def fails(key: str) -> None:
        raise ConnectionError

    monkeypatch.setattr(pictures.storage, "delete_object", fails)
    with pytest.raises(ConnectionError):
        asyncio.run(pictures.gallery.delete_photo("p1", avatar, tenant_key=A))
    assert pictures.repo.get(avatar, A) is not None
    assert "avatar_attachment_id" not in profile_of(db, "p1")


@pytest.mark.parametrize("place", list(PLACES))
def test_the_night_takes_off_what_is_no_photo_of_the_plant_any_more(db, pictures, garden, place) -> None:
    """A diary entry that lets go of a photo does not delete it. The public does not wait for the night."""
    other = PLACES[place]
    diary, kept = pictures.of_diary(), pictures.of_plant()
    seen = _shared(garden, **{f"{place}_attachment_id": diary, f"{other}_attachment_id": kept})
    visitor = pictures.visitor()
    assert visitor.get(seen[f"{place}_url"]).status_code == 200
    assert _night(db) == 0
    db.collection(col.PLANT_DIARY_ENTRIES).update({"_key": f"d_{diary}", "photo_refs": []})
    assert visitor.get(seen[f"{place}_url"]).status_code == 404
    assert _night(db) == 1
    profile = profile_of(db, "p1")
    assert (f"{place}_attachment_id" in profile, profile[f"{other}_attachment_id"]) == (False, kept)
    assert _night(db) == 0


def test_the_night_leaves_a_garden_that_is_being_imported_alone(db, pictures, garden) -> None:
    diary = pictures.of_diary()
    _shared(garden, avatar_attachment_id=diary)
    db.collection(col.PLANT_DIARY_ENTRIES).truncate()
    db.collection(col.TENANTS).update({"_key": A, "status": "importing"})
    assert _night(db) == 0
    assert profile_of(db, "p1")["avatar_attachment_id"] == diary


def test_every_no_to_an_address_that_was_made_costs_the_same_reads(db, pictures, garden, monkeypatch) -> None:
    """PS-SEC-010. Somebody kept the address of a picture: the time does not tell what became of its profile."""
    avatar = pictures.of_plant()
    shown = _shared(garden, avatar_attachment_id=avatar)["avatar_url"]
    stored = profile_of(db, "p1")
    image = PublicImage(stored["_key"], stored["publication_epoch"], avatar, 512)
    costs: dict[str, list[tuple[str, ...]]] = {}

    def ask(why: str, url: str = shown, **service: Any) -> None:
        client = pictures.visitor(**service)
        costs[why] = accesses(db, monkeypatch, lambda: _is_a_no(client.get(url)))

    ask("no such profile", f"{MEDIA}{ADDRESSES.address_of(replace(image, identity_key='nobody'))}")
    ask("old epoch", f"{MEDIA}{ADDRESSES.address_of(replace(image, publication_epoch=image.publication_epoch - 1))}")
    ask("never shown", f"{MEDIA}{ADDRESSES.address_of(replace(image, attachment_id=pictures.of_plant()))}")
    ask("turned off here", public=False)
    for why, collection, fields in (
        ("internal", col.PLANT_IDENTITIES, {"_key": stored["_key"], "visibility": "internal"}),
        ("suspended", col.PLANT_IDENTITIES, {"_key": stored["_key"], "status": "suspended"}),
        ("without its plant", col.PLANT_IDENTITIES, {"_key": stored["_key"], "plant_instance_key": "gone"}),
        ("cannabis", col.PLANT_INSTANCES, {"_key": "p1", "species_key": "hemp"}),
        ("garden suspended", col.TENANTS, {"_key": A, "status": "suspended"}),
    ):
        before = db.collection(collection).get(fields["_key"])
        db.collection(collection).update(fields)
        ask(why)
        db.collection(collection).replace(before, check_rev=False)
    assert pictures.visitor().get(shown).status_code == 200
    expected = costs["no such profile"]
    # The profile, and the events that might show the photo (F-44): asked whatever the first one says.
    assert len(expected) == 2 and all(cost[-1] for cost in expected)
    assert {why: cost for why, cost in costs.items() if cost != expected} == {}


def _is_a_no(answer: Response) -> None:
    assert answer.status_code == 404
