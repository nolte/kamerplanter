"""REQ-055 F-44 — what of the events of a plant appears on its profile, over the real services and the real recorder."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from threading import Barrier, Thread
from typing import Any

import pytest

from app.api.v1.auth.router import limiter
from app.common.dependencies import bind_plant_event_recorder
from app.common.enums import PlantEventType, TenantRole
from app.common.request_context import bind_actor, clear_request, start_request
from app.common.source_changes import source_changes_suspended
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango import plant_event_repository, plant_identity_lifecycle
from app.data_access.arango.plant_diary_repository import ArangoPlantDiaryRepository
from app.data_access.arango.plant_event_repository import ArangoPlantEventRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.public_profile_switch_repository import SWITCH_KEY
from app.data_access.arango.transactions import TransactionCollection
from app.data_access.arango.watering_log_repository import ArangoWateringLogRepository
from app.domain.engines.plant_identity_engine import PlantIdentityEngine
from app.domain.engines.public_media_address_engine import PublicImage, PublicMediaAddressEngine
from app.domain.models.plant_diary_entry import PlantDiaryEntry
from app.domain.models.watering_log import WateringLog
from app.domain.services import plant_profile_event_service
from app.main import app
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_http import Garden
from tests.support.plant_identity_pictures import Pictures
from tests.support.plant_identity_public import DATA, accesses, visitor, whole
from tests.support.plant_identity_world import ADDRESSES, PERIOD, A, audit, lay_out, profile_of, put, service_over
from tests.support.seed_boot import create_database

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture(scope="module")
def database():
    name = run_database_name("plant_profile_events")
    system, db = create_database(name)
    bind_plant_event_recorder(db)
    yield db
    system.delete_database(name)


@pytest.fixture
def db(database, monkeypatch):
    limiter.reset()
    monkeypatch.setattr(limiter, "enabled", False)
    with source_changes_suspended():
        lay_out(database)
        for name in (col.ATTACHMENTS, col.PLANT_DIARY_ENTRIES, col.SITES, col.LOCATIONS, col.SLOTS):
            database.collection(name).truncate()
    for key, name in (("me", "Lena"), ("other", "Malte")):
        put(database, col.USERS, _key=key, display_name=name, email=f"{key}@example.org", is_active=True)
        put(database, col.MEMBERSHIPS, _key=f"m_{key}", tenant_key=A, user_key=key, role="grower", is_active=True)
    # The recorder of the application asks the switch of the installation, which here is in the period of the tests.
    database.collection(col.SYSTEM_META).insert({"_key": SWITCH_KEY, "period": PERIOD}, overwrite=True)
    yield database
    clear_request()
    app.dependency_overrides.clear()


@pytest.fixture
def garden(db) -> Garden:
    return Garden(db, public=True)


@pytest.fixture
def pictures(db, tmp_path, monkeypatch) -> Pictures:
    return Pictures(db, tmp_path, monkeypatch)


@contextmanager
def signed_in(user: str = "me", *, is_signed_in: bool = True) -> Iterator[None]:
    """Everything recorded inside is done in one request of this account."""
    start_request("5f0c2e8a-1d4b-4c55-9a39-2b8e7f1c0d42")
    bind_actor(user, is_signed_in=is_signed_in)
    try:
        yield
    finally:
        clear_request()


def _share(garden: Garden, plant: str = "p1", level: str = "public", slug: str = "mona", **fields: Any) -> None:
    created = garden.call("POST", plant, public_slug=slug, display_name="Mona", **fields)
    assert created.status_code == 201, created.text
    _level(garden, plant, level)


def _level(garden: Garden, plant: str, level: str) -> None:
    changed = garden.call("PUT", plant, "/visibility", visibility=level)
    assert changed.status_code == 200, changed.text


def _told(garden: Garden, plant: str = "p1", *, own: bool = True, **rules: Any) -> None:
    body = {kind: {"mode": rule} if isinstance(rule, str) else rule for kind, rule in rules.items()}
    read = garden.call("GET", plant, "/policy").json()["revision"]
    changed = garden.call("PUT", plant, "/policy", rules=body, show_own_actions_immediately=own, base_revision=read)
    assert changed.status_code == 200, changed.text


def _event(db, key: str, kind: str = "watered", at: str = "2026-05-04T09:30:00Z", **fields: Any) -> str:
    event = {
        "_key": key,
        "tenant_key": A,
        "plant_instance_key": "p1",
        "event_type": kind,
        "occurred_at": at,
        "recorded_at": at,
        "origin": "user",
        "actor": {"kind": "user", "user_key": "me"},
        "source_ref": {"collection": col.WATERING_LOGS, "key": key, "changed_at": None},
        "visibility": "internal",
        "payload": {},
        "attachment_ids": [],
        **fields,
    }
    put(db, col.PLANT_EVENTS, **event)
    return key


def _milestone(db, by: str = "me", plant: str = "p1", **fields: Any) -> str:
    """A milestone as the diary stores it; the recorder makes the event."""
    entry = PlantDiaryEntry(
        **{
            "tenant_key": A,
            "plant_key": plant,
            "entry_type": "milestone",
            "milestone_kind": "new_leaf",
            "text": "Ein Blatt!",
            "created_by": by,
            "created_at": datetime.now(UTC),
            **fields,
        }
    )
    return ArangoPlantDiaryRepository(db).create(entry).key or ""


def _of_source(db, key: str) -> dict[str, Any]:
    (found,) = (row for row in db.collection(col.PLANT_EVENTS).all() if row["source_ref"]["key"] == key)
    return found


def _listed(db, address: str = "mona", query: str = "", **service: Any) -> list[dict[str, Any]]:
    shown = visitor(db, **service).get(f"{DATA}{address}/events{query}")
    assert shown.status_code == 200, shown.text
    return shown.json()["items"]


def _photo(pictures: Pictures, by: str = "me", plant: str = "p1", caption: str | None = None) -> str:
    """Uploaded by ``by`` and put into the gallery, by whoever the request belongs to."""
    photo = pictures.upload()
    pictures._db.collection(col.ATTACHMENTS).update({"_key": photo, "created_by": by, "caption": caption})
    pictures.gallery.link_photo(plant, photo, tenant_key=A)
    return photo


# ── acceptance-5: one event, by its plant ─────────────────────────────


@pytest.mark.parametrize("method", ["GET", "PATCH"])
def test_an_event_is_found_only_through_its_own_plant_and_garden(db, garden, method) -> None:
    """PS-ACC-066. The answer does not say whether somebody else has it."""
    _share(garden)
    _event(db, "mine")
    _event(db, "of_p2", plant_instance_key="p2")
    _event(db, "of_b", plant_instance_key="b1", tenant_key="ten_b")
    _event(db, "misfiled", tenant_key="ten_b")
    _event(db, "gone", source_deleted_at="2026-05-05T00:00:00Z")
    body = {"visibility": "public"} if method == "PATCH" else {}
    assert garden.event(method, "p1", "mine", **body).status_code == 200
    answers = {
        (plant, event): garden.event(method, plant, event, **body)
        for plant, event in (
            ("p1", "of_p2"),
            ("p2", "mine"),
            ("p1", "of_b"),
            ("b1", "of_b"),
            ("p1", "misfiled"),
            ("p1", "gone"),
            ("p1", "nothing"),
            ("nowhere", "mine"),
        )
    }
    assert {answer.status_code for answer in answers.values()} == {404}
    assert {answer.json()["error_code"] for answer in answers.values()} == {"event.not_found"}
    assert len({answer.json()["message"] for answer in answers.values()}) == 1
    for key in ("of_p2", "of_b", "misfiled", "gone"):
        assert "visibility_set_by_hand" not in db.collection(col.PLANT_EVENTS).get(key)


@pytest.mark.parametrize(("role", "status"), [("viewer", 403), ("grower", 200), ("lead", 200)])
def test_who_may_choose(db, role, status) -> None:
    member = Garden(db, role=TenantRole(role), public=True)
    _event(db, "e1")
    _share(Garden(db, public=True))
    assert member.event("GET", "p1", "e1").status_code == 200
    assert member.call("GET", "p1", "/policy").status_code == 200
    assert member.call("GET", "p1", "/preview/events").status_code == 200
    assert member.event("PATCH", "p1", "e1", visibility="public").status_code == status
    assert (
        member.call(
            "PUT",
            "p1",
            "/policy",
            rules={},
            show_own_actions_immediately=True,
            base_revision=member.call("GET", "p1", "/policy").json()["revision"],
        ).status_code
        == status
    )
    revision = member.call("GET", "p1", "/policy").json()["revision"]
    assert member.call("POST", "p1", "/policy/reset", base_revision=revision).status_code == status


@pytest.mark.parametrize("body", [{}, {"visibility": "everybody"}, {"visibility": "public", "payload": {}}])
def test_nothing_else_of_an_event_can_be_sent(db, garden, body) -> None:
    _event(db, "e1")
    assert garden.event("PATCH", "p1", "e1", **body).status_code == 422


# ── acceptance-1: the level of one event ──────────────────────────────


@pytest.mark.parametrize("profile", ["internal", "unlisted", "public"])
@pytest.mark.parametrize("chosen", ["internal", "followers", "public"])
def test_every_level_is_stored_and_the_profile_limits_what_applies(db, garden, profile, chosen) -> None:
    """PS-PRI-001, PS-ACC-016: no level is an error."""
    _share(garden, level=profile)
    _event(db, "e1")
    answer = garden.event("PATCH", "p1", "e1", visibility=chosen)
    assert answer.status_code == 200, answer.text
    shown = chosen == "public" and profile != "internal"
    expected = {
        "visibility": chosen,
        "visibility_set_by_hand": True,
        "effective_visibility": "public" if shown else "internal",
        "hidden_because": "profile" if chosen == "public" and not shown else None,
    }
    assert {name: answer.json()[name] for name in expected} == expected
    (row,) = garden.timeline("p1").json()["items"]
    assert {name: row[name] for name in expected} == expected
    _level(garden, "p1", "public")  # the chosen level waited
    assert bool(_listed(db)) is (chosen == "public")


@pytest.mark.parametrize("chosen", ["followers", "public"])
def test_without_a_profile_nothing_can_be_released(db, garden, chosen) -> None:
    """PS-PI-019: it would wait for a profile nobody has thought of yet."""
    _event(db, "e1")
    refused = garden.event("PATCH", "p1", "e1", visibility=chosen)
    assert refused.status_code == 409, refused.text
    assert refused.json()["error_code"] != "identity.text_hints"
    for kept in ("internal", None):
        assert garden.event("PATCH", "p1", "e1", visibility=kept).status_code == 200
    _share(garden)
    assert _listed(db) == []


@pytest.mark.parametrize(("rule", "chosen"), [("auto", "internal"), ("auto", "followers"), ("none", "public")])
def test_a_level_chosen_by_hand_wins_over_the_rule(db, garden, rule, chosen) -> None:
    _share(garden)
    _event(db, "by_hand")
    _event(db, "by_rule")
    garden.event("PATCH", "p1", "by_hand", visibility=chosen)
    _told(garden, watered=rule)
    by_rule = garden.event("GET", "p1", "by_rule").json()
    assert (by_rule["visibility"], by_rule["visibility_set_by_hand"]) == (
        "public" if rule == "auto" else "internal",
        False,
    )
    by_hand = garden.event("GET", "p1", "by_hand").json()
    assert (by_hand["visibility"], by_hand["visibility_set_by_hand"]) == (chosen, True)
    assert len(_listed(db)) == 1
    back = garden.event("PATCH", "p1", "by_hand", visibility=None).json()
    assert (back["visibility"], back["visibility_set_by_hand"]) == (by_rule["visibility"], False)
    assert len(_listed(db)) == (2 if rule == "auto" else 0)


@pytest.mark.parametrize("told", [{"origin": "backfill"}, {"origin": "import"}, {"recovered_by_reconcile": True}])
def test_what_was_told_after_the_fact_appears_only_by_hand(db, garden, told) -> None:
    """PS-EVT-006, operator decision 2026-12-26: no rule and no mode ever raises it."""
    _share(garden)
    _event(db, "old", "new_leaf", released_by_own_action=True, **told)
    _told(garden, **{kind: "auto" for kind in PlantEventType})
    assert _listed(db) == []
    assert garden.event("GET", "p1", "old").json()["visibility"] == "internal"
    garden.event("PATCH", "p1", "old", visibility="public")
    assert [item["event_type"] for item in _listed(db)] == ["new_leaf"]


def test_an_edit_of_the_source_keeps_the_chosen_level(db, garden) -> None:
    _share(garden)
    entry = _milestone(db, by="other")
    garden.event("PATCH", "p1", _of_source(db, entry)["_key"], visibility="public")
    diary = ArangoPlantDiaryRepository(db)
    stored = diary.get_by_key(entry)
    diary.update(entry, stored.model_copy(update={"text": "Noch ein Blatt", "measurements": {"leaf_count": 4}}))
    event = _of_source(db, entry)
    assert event["payload"]["leaf_count"] == 4
    assert (event["visibility"], event["visibility_set_by_hand"]) == ("public", True)


# ── acceptance-3: the rules ───────────────────────────────────────────


def test_a_profile_nobody_set_rules_for_has_the_default(db, garden) -> None:
    """Also one from before there were rules: nothing is stored, nothing is lost."""
    _share(garden)
    assert profile_of(db, "p1").get("policy") is None
    policy = garden.call("GET", "p1", "/policy").json()
    assert policy["is_default"] and policy["show_own_actions_immediately"]
    review = {"planted", "phase_changed", "repotted", "pruned", "new_leaf", "flower", "fruit", "recovered", "milestone"}
    review |= {"photo_added", "harvested", "propagated", "removed"}
    assert policy["rules"] == {
        kind: {"mode": "review" if kind in review else "none", "disclose": []} for kind in PlantEventType
    }
    assert policy["defaults"] == {kind: rule["mode"] for kind, rule in policy["rules"].items()}
    assert policy["disclosable"]["fertilized"] == []
    assert policy["disclosable"]["new_leaf"] == sorted(
        ["caption", "count", "height_cm", "leaf_count", "leaf_length_cm", "stem_diameter_mm", "title"]
    )
    assert garden.call("GET", "p2", "/policy").json()["error_code"] == "identity.not_found"


def test_rules_are_stored_whole_and_can_be_sent_back_and_reset(db, garden) -> None:
    _share(garden)
    _told(garden, new_leaf={"mode": "auto", "disclose": ["title", "leaf_count"]}, own=False)
    policy = garden.call("GET", "p1", "/policy").json()
    assert policy["rules"]["new_leaf"] == {"mode": "auto", "disclose": ["leaf_count", "title"]}
    assert policy["rules"]["flower"]["mode"] == "none", "what was left out tells nothing"
    assert not policy["is_default"] and not policy["show_own_actions_immediately"]
    written = len(audit(db))
    _told(garden, own=False, **policy["rules"])
    assert len(audit(db)) == written, "nothing changed"
    reset = garden.call("POST", "p1", "/policy/reset", base_revision=policy["revision"]).json()
    assert reset["is_default"] and reset["rules"]["new_leaf"] == {"mode": "review", "disclose": []}
    rows = [row for row in audit(db) if row["action"] == "policy.changed"]
    assert len(rows) == 2
    assert {"new_leaf", "flower", "show_own_actions_immediately"} <= set(rows[0]["details"]["fields"])
    assert "fertilized" not in rows[0]["details"]["fields"]


@pytest.mark.parametrize(
    ("rules", "code"),
    [
        ({"fertilized": {"mode": "auto", "disclose": ["product_key"]}}, "policy.field_not_disclosable"),
        ({"fertilized": {"mode": "auto", "disclose": ["fertilizer_keys"]}}, "policy.field_not_disclosable"),
        ({"phase_changed": {"mode": "auto", "disclose": ["to_phase_label"]}}, "policy.field_not_disclosable"),
        ({"milestone": {"mode": "auto", "disclose": ["text"]}}, "policy.field_not_disclosable"),
        ({"watered": {"mode": "auto", "disclose": ["title"]}}, "policy.field_not_disclosable"),
        ({"gossip": {"mode": "auto"}}, "policy.unknown_event_type"),
        ({"digest": {"mode": "auto"}}, "policy.unknown_event_type"),
        ({"watered": {"mode": "digest"}}, None),
        ({"watered": {"mode": "auto", "set_by": "me"}}, None),
    ],
    ids=["product", "never", "always shown", "body", "no title", "unknown", "not yet", "once a week", "who"],
)
def test_a_rule_that_cannot_be_is_refused(db, garden, rules, code) -> None:
    """PS-ACC-026, first half."""
    _share(garden)
    answer = _rules(garden, rules=rules, show_own_actions_immediately=True, base_revision=_revision(garden))
    assert answer.status_code == 422
    if code:
        assert answer.json()["error_code"] == code
    assert garden.call("GET", "p1", "/policy").json()["is_default"]


def _rules(garden: Garden, **body: Any) -> Any:
    return garden.call("PUT", "p1", "/policy", **body)


def test_rules_read_before_somebody_changed_them_are_refused(db, garden) -> None:
    """A tab opened before "own photos at once" was switched off must not switch it on again with another change."""
    _share(garden)
    one, other = (garden.call("GET", "p1", "/policy").json() for _ in range(2))
    assert one["show_own_actions_immediately"] and one["revision"] == other["revision"]
    off = _rules(garden, rules=one["rules"], show_own_actions_immediately=False, base_revision=one["revision"])
    assert off.status_code == 200
    stored, written = profile_of(db, "p1"), len(audit(db))
    stale = {**other["rules"], "watered": {"mode": "auto"}}
    late = _rules(garden, rules=stale, show_own_actions_immediately=True, base_revision=other["revision"])
    reset = garden.call("POST", "p1", "/policy/reset", base_revision=other["revision"])
    for answer in (late, reset):
        assert (answer.status_code, answer.json()["error_code"]) == (409, "WRITE_CONFLICT")
    assert profile_of(db, "p1") == stored and len(audit(db)) == written
    with signed_in():
        _milestone(db)
    assert _listed(db) == []
    again = _rules(garden, rules=stale, show_own_actions_immediately=False, base_revision=_revision(garden))
    assert again.status_code == 200 and again.json()["revision"] == off.json()["revision"] + 1


def _revision(garden: Garden) -> int:
    return garden.call("GET", "p1", "/policy").json()["revision"]


def test_of_two_saves_at_once_one_is_refused(db, garden) -> None:
    _share(garden)
    read = _revision(garden)
    start = Barrier(2)

    def save(kind: str) -> int:
        start.wait(timeout=10)
        return _rules(
            garden, rules={kind: {"mode": "auto"}}, show_own_actions_immediately=True, base_revision=read
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(save, ["new_leaf", "flower"])) == [200, 409]
    assert _revision(garden) == read + 1
    rules = garden.call("GET", "p1", "/policy").json()["rules"]
    assert [rules[kind]["mode"] for kind in ("new_leaf", "flower")].count("auto") == 1


@pytest.mark.parametrize(("method", "path"), [("PUT", "/policy"), ("POST", "/policy/reset")], ids=["save", "reset"])
def test_rules_cannot_be_written_without_saying_what_was_read(db, garden, method, path) -> None:
    _share(garden)
    body = {"rules": {}, "show_own_actions_immediately": False} if method == "PUT" else {}
    answer = garden.call(method, "p1", path, **body)
    assert answer.status_code == 422
    assert garden.call("GET", "p1", "/policy").json()["is_default"]


def test_rules_say_whether_own_photos_appear_at_once(db, garden) -> None:
    """Left out it would have to mean something, and "yes" would switch it on again."""
    _share(garden)
    assert _rules(garden, rules={}, base_revision=_revision(garden)).status_code == 422
    assert garden.call("GET", "p1", "/policy").json()["is_default"]


def test_a_page_opened_for_a_deleted_profile_cannot_change_the_next_one(db, garden) -> None:
    _share(garden)
    read = _revision(garden)
    _delete(garden)
    _share(garden, slug="lisa")
    late = _rules(garden, rules={"watered": {"mode": "auto"}}, show_own_actions_immediately=True, base_revision=read)
    assert (late.status_code, late.json()["error_code"]) == (409, "WRITE_CONFLICT")
    assert garden.call("GET", "p1", "/policy").json()["is_default"]


# ── acceptance-4: my own photo appears at once ────────────────────────


@pytest.mark.parametrize("level", ["unlisted", "public"])
def test_my_own_photo_and_milestone_appear_at_once_and_a_watering_does_not(db, garden, pictures, level) -> None:
    """PS-ACC-079, with the default rules and without anybody releasing anything."""
    _share(garden, level=level)
    with signed_in():
        _photo(pictures, caption="Malte gießt")
        _milestone(db)
        ArangoWateringLogRepository(db).create(
            WateringLog(
                tenant_key=A,
                logged_at=datetime.now(UTC),
                volume_liters=1,
                plant_keys=["p1"],
                performed_by_user_key="me",
            )
        )
    token = profile_of(db, "p1").get("unlisted_access_token")
    items = _listed(db, f"mona~{token}" if token else "mona")
    assert {item["event_type"] for item in items} == {"photo_added", "new_leaf"}
    (photo,) = (item for item in items if item["event_type"] == "photo_added")
    assert photo["photos"][0]["alt_text"] == "Foto von Mona, Fensterblatt"
    assert "Malte" not in str(items)
    assert garden.timeline("p1", event_types="watered").json()["items"][0]["visibility"] == "internal"


def test_a_photo_entry_of_the_diary_is_a_photo_and_one_beside_a_note_is_not(db, garden, pictures) -> None:
    _share(garden)
    with signed_in():
        for kind in ("photo", "note", "problem"):
            _milestone(db, entry_type=kind, milestone_kind=None, photo_refs=[pictures.of_diary()])
    (item,) = _listed(db)
    assert item["event_type"] == "journal_entry"
    assert len(item["photos"]) == 1


@pytest.mark.parametrize("who", ["somebody else's photo", "an API key", "nobody signed in"])
@pytest.mark.parametrize("mode", ["auto", "review", "none"])
def test_every_other_photo_follows_the_mode(db, garden, pictures, mode, who) -> None:
    """acceptance-4: ``auto`` appears, ``review`` and ``none`` not until that one event is released."""
    _share(garden)
    _told(garden, photo_added=mode)
    if who == "nobody signed in":
        photo = _photo(pictures)
    else:
        with signed_in(is_signed_in=who != "an API key"):
            photo = _photo(pictures, by="other" if who.startswith("somebody") else "me")
    assert len(_listed(db)) == (1 if mode == "auto" else 0)
    garden.event("PATCH", "p1", _of_source(db, photo)["_key"], visibility="public")
    assert len(_listed(db)) == 1


def test_what_was_recorded_before_the_profile_was_shared_stays_inside(db, garden, pictures) -> None:
    """Whoever took a photo for the garden alone did not mean it for everybody."""
    with signed_in():
        _photo(pictures)
        _share(garden, level="internal")
        _milestone(db)
    _level(garden, "p1", "public")
    assert _listed(db) == []
    with signed_in():
        _milestone(db)
    assert len(_listed(db)) == 1


def test_the_rule_for_own_actions_can_be_turned_off(db, garden) -> None:
    _share(garden)
    with signed_in():
        _milestone(db)
    assert len(_listed(db)) == 1
    _told(garden, own=False, new_leaf="review")
    assert _listed(db) == []


@pytest.mark.parametrize(("editor", "stays"), [("me", True), ("other", False)])
def test_a_photo_somebody_else_adds_to_my_milestone_is_not_mine(db, garden, pictures, editor, stays) -> None:
    _share(garden)
    with signed_in():
        entry = _milestone(db)
    diary = ArangoPlantDiaryRepository(db)
    with signed_in(editor):
        diary.update(entry, diary.get_by_key(entry).model_copy(update={"text": "korrigiert", "title": "Blatt"}))
    assert len(_listed(db)) == 1, "a corrected word takes nothing back"
    with signed_in(editor):
        diary.update(entry, diary.get_by_key(entry).model_copy(update={"photo_refs": [pictures.upload()]}))
    assert bool(_listed(db)) is stays


def test_an_erased_account_consents_to_nothing(db, garden) -> None:
    _share(garden)
    with signed_in():
        event = _of_source(db, _milestone(db))
    assert len(_listed(db)) == 1
    db.collection(col.PLANT_EVENTS).update({"_key": event["_key"], "actor": {"user_key": "_anonymized"}})
    assert _listed(db) == []
    assert "me" not in str({name: event[name] for name in ("released_by_own_action", "checked_texts", "visibility")})


# ── acceptance-2: the public list ─────────────────────────────────────


def test_the_public_list_says_this_and_nothing_else(db, garden) -> None:
    _share(garden)
    _event(db, "e1", "new_leaf", payload={"leaf_length_cm": 24.0, "leaf_count": 7.0})
    _told(garden, new_leaf={"mode": "auto", "disclose": ["leaf_length_cm"]})
    shown = visitor(db).get(f"{DATA}mona/events")
    (item,) = shown.json()["items"]
    empty = dict.fromkeys(("title", "caption"))
    details = {name: value for name, value in item.pop("details").items() if value is not None}
    assert details == {"leaf_length_cm": 24.0}
    assert len(item.pop("id")) == 24
    assert item == {
        "event_type": "new_leaf",
        "occurred_on": "2026-05-04",
        "is_automatic": False,
        "text": "🍃 Ein neues Blatt.",
        "photos": [],
        **empty,
    }
    assert {name: value for name, value in shown.json().items() if name != "items"} == {
        "slug": "mona",
        "language": "de",
        "next_cursor": None,
    }
    for secret in ("09:30", "e1", "ten_a", "p1", "me"):
        assert f'"{secret}"' not in shown.text
    assert "09:30" not in shown.text


@pytest.mark.parametrize("origin", ["sensor", "home_assistant", "automation", "ai", "user", "system", "unknown"])
def test_what_a_machine_did_is_called_automatic(db, garden, origin) -> None:
    """PS-PRI-031."""
    _share(garden)
    _event(db, "e1", origin=origin)
    _told(garden, watered="auto")
    (item,) = _listed(db)
    assert item["is_automatic"] is (origin in ("sensor", "home_assistant", "automation", "ai"))


def test_the_texts_come_in_the_language_of_the_profile_or_the_one_asked_for(db, garden) -> None:
    _share(garden, language="en")
    _event(db, "e1")
    _told(garden, watered="auto")
    assert _listed(db)[0]["text"] == "💧 Watered."
    assert _listed(db, query="?lang=de")[0]["text"] == "💧 Gegossen."
    assert visitor(db).get(f"{DATA}mona/events?lang=fr").status_code == 422


def test_the_day_is_that_of_the_garden(db, garden) -> None:
    put(db, col.SITES, _key="s", tenant_key=A, name="Balkon", timezone="Asia/Tokyo")
    put(db, col.LOCATIONS, _key="l", site_key="s", name="Kasten")
    _share(garden)
    _event(db, "late", at="2026-05-04T20:00:00Z")
    _told(garden, watered="auto")
    assert _listed(db)[0]["occurred_on"] == "2026-05-04"
    with source_changes_suspended():
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "location_key": "l"})
    assert _listed(db)[0]["occurred_on"] == "2026-05-05"


def test_order_pages_and_cursor_follow_the_shown_day_and_never_the_time(db, garden) -> None:
    """PS-PRI-003: the beginning of the plant is shown as a year, and its place in the list says no more than that."""
    _share(garden, since_precision="year")
    _told(garden, watered="auto", planted="auto")
    minutes = [f"2026-05-04T{hour:02}:{minute:02}:00Z" for hour in (8, 9, 10) for minute in (5, 25, 45)]
    for number, at in enumerate(minutes):
        _event(db, f"01KQR{number}", at=at)
    _event(db, "early", at="2026-01-02T08:00:00Z")
    _event(db, "begin", "planted", at="2026-03-14T00:00:00Z")
    days = [(item["occurred_on"], item["id"]) for item in _listed(db, query="?limit=50")]
    assert [day for day, _ in days] == ["2026-05-04"] * 9 + ["2026-01-02", "2026"], "the year comes after its days"
    assert days == sorted(days, reverse=True)

    def kept_apart(order: list[str]) -> list[str]:
        """The same events at other times of the same day."""
        for number, at in enumerate(order):
            db.collection(col.PLANT_EVENTS).update({"_key": f"01KQR{number}", "occurred_at": at})
        return [item["id"] for item in _listed(db, query="?limit=50")]

    assert kept_apart(minutes) == kept_apart(minutes[::-1]), "the time moves nothing"

    client, seen, cursor = visitor(db), [], None
    while True:
        page = client.get(f"{DATA}mona/events", params={"limit": 4, **({"cursor": cursor} if cursor else {})}).json()
        seen += [(item["occurred_on"], item["id"]) for item in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
        assert cursor == ".".join(seen[-1]), "a cursor holds what the page shows"
        assert len(page["items"]) == 4
    assert seen == days


def test_a_rounded_day_moves_with_its_month_only(db, garden) -> None:
    """The place of the beginning is the same for every real day in it."""
    _share(garden, since_precision="month")
    _told(garden, watered="auto", planted="auto")
    for day in (5, 15, 25):
        _event(db, f"w{day}", at=f"2026-03-{day:02}T09:00:00Z")
    _event(db, "begin", "planted", at="2026-03-01T00:00:00Z")
    found = []
    for day in (1, 10, 20, 31):
        db.collection(col.PLANT_EVENTS).update({"_key": "begin", "occurred_at": f"2026-03-{day:02}T00:00:00Z"})
        found.append(_listed(db))
    assert found[0] == found[1] == found[2] == found[3]


@pytest.mark.parametrize("fields", [{"age_display": False}, {"show_lifespan": False}])
def test_an_event_whose_day_the_profile_keeps_says_so_to_the_garden(db, garden, fields) -> None:
    _share(garden, **fields)
    kind = "planted" if "age_display" in fields else "removed"
    _event(db, "e1", kind)
    answer = garden.event("PATCH", "p1", "e1", visibility="public").json()
    assert (answer["effective_visibility"], answer["hidden_because"]) == ("internal", "date")
    assert _listed(db) == []


def test_only_the_latest_events_are_gone_through(db, garden, monkeypatch) -> None:
    monkeypatch.setattr(plant_profile_event_service, "MAX_PROFILE_EVENTS", 3)
    _share(garden)
    _told(garden, watered="auto")
    for day in range(1, 6):
        _event(db, f"w{day}", at=f"2026-04-{day:02}T09:00:00Z")
    for number in range(3):  # later ones that never appear take no place
        _event(db, f"old{number}", at="2026-05-01T09:00:00Z", origin="backfill")
        _event(db, f"note{number}", "journal_entry", at="2026-05-01T09:00:00Z", payload={"entry_type": "note"})
    assert [item["occurred_on"][-2:] for item in _listed(db)] == ["05", "04", "03"]


@pytest.mark.parametrize("query", ["cursor=1", "cursor=2026-05-04.zz", "limit=0", "limit=51"])
def test_a_wrong_parameter_is_refused_alike_for_every_address(db, garden, query) -> None:
    _share(garden)
    client = visitor(db)
    assert {client.get(f"{DATA}{slug}/events?{query}").status_code for slug in ("mona", "nobody")} == {422}


def test_an_unreadable_event_is_left_out(db, garden) -> None:
    _share(garden)
    _told(garden, watered="auto")
    _event(db, "fine")
    _event(db, "odd", payload={"of_an_older_model": 1})
    assert len(_listed(db)) == 1
    assert len(garden.timeline("p1").json()["items"]) == 2


# ── PS-SEC-010: one answer for every "no" ─────────────────────────────


def test_every_no_is_the_answer_of_the_profile_and_costs_the_same(db, garden, monkeypatch) -> None:
    _share(garden)
    _share(garden, "p2", "unlisted", "lisa")
    _share(garden, "p3", "internal", "only-here")
    for plant in ("p1", "p2", "p3"):
        _event(db, f"e_{plant}", plant_instance_key=plant)
        _told(garden, plant, watered="auto")
    secret = profile_of(db, "p2")["unlisted_access_token"]
    answers: dict[str, Any] = {}
    costs: dict[str, Any] = {}

    def ask(why: str, address: str, method: str = "GET", **service: Any) -> None:
        client = visitor(db, **service)
        costs[why] = accesses(
            db,
            monkeypatch,
            lambda: answers.setdefault(why, whole(client.request(method, f"{DATA}{address}/events"))),
        )

    for address in ("nobody", "lisa", "lisa~wrong", "only-here", f"only-here~{secret}"):
        ask(address, address)
    ask("switched off", "mona", public=False)
    with source_changes_suspended():
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": "hemp"})
        ask("cannabis", "mona")
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": "monstera"})
    for why, fields in {
        "blocked": {"status": "suspended", "status_reason": "operator"},
        "another period": {"level_chosen_in": "an-earlier-one"},
        "unreadable": {"visibility": "nonsense"},
        "unreadable rules": {"policy": {"rules": {"gossip": {}}}},
    }.items():
        before = profile_of(db, "p1")
        db.collection(col.PLANT_IDENTITIES).update({"_key": before["_key"], **fields})
        ask(why, "mona")
        db.collection(col.PLANT_IDENTITIES).replace(before, check_rev=False)
    with monkeypatch.context() as broken:
        broken.setattr(ArangoPlantEventRepository, "list_for_profile", _away)
        ask("the events fail", "mona")
        costs.pop("the events fail")  # a failure costs what it costs
    expected = whole(visitor(db).get(f"{DATA}nobody"))
    assert expected[0] == 404
    assert {why: answer for why, answer in answers.items() if answer != expected} == {}
    assert {why: cost for why, cost in costs.items() if cost != costs["nobody"]} == {}
    head = whole(visitor(db).request("HEAD", f"{DATA}nobody/events"))
    assert head == (*expected[:2], b"")
    assert len(_listed(db)) == 1 and len(_listed(db, f"lisa~{secret}")) == 1, "nothing else kept them away"


def _away(*_: Any, **__: Any) -> None:
    raise ConnectionError("the database is away")


def test_the_headers_are_those_of_the_profile(db, garden) -> None:
    _share(garden)
    _share(garden, "p2", "unlisted", "lisa")
    client = visitor(db)
    secret = profile_of(db, "p2")["unlisted_access_token"]
    for address in ("mona", f"lisa~{secret}"):
        profile, events = client.get(f"{DATA}{address}"), client.get(f"{DATA}{address}/events")
        for name in ("cache-control", "referrer-policy", "x-robots-tag", "content-type"):
            assert events.headers[name] == profile.headers[name]
        again = client.get(f"{DATA}{address}/events", headers={"If-None-Match": events.headers["etag"]})
        assert (again.status_code, again.content) == (304, b"")
    assert client.get(f"{DATA}lisa/events?t={secret}").status_code == 200
    assert client.get(f"{DATA}mona/events/").status_code == 404


def test_an_earlier_address_leads_on_to_the_events(db, garden) -> None:
    _share(garden)
    garden.call("PUT", "p1", "/slug", public_slug="lisa")
    moved = visitor(db).get(f"{DATA}mona/events?lang=en&limit=5&t=x")
    assert moved.status_code == 301
    assert moved.headers["location"] == "/api/v1/public/plants/lisa/events?lang=en&limit=5"


# ── Photos of events ──────────────────────────────────────────────────


def test_a_photo_is_reachable_exactly_while_its_event_is_shown(db, garden, pictures) -> None:
    """acceptance-2, PS-PRI-014: by hand, by rule, by the level of the profile, by its source."""
    _share(garden, avatar_attachment_id=None)
    event = _of_source(db, _photo(pictures))["_key"]
    _told(garden, photo_added="auto")
    (item,) = _listed(db)
    urls = [item["photos"][0]["url"], item["photos"][0]["thumbnail_url"]]
    visitor_of_pictures = pictures.visitor()

    def reachable() -> set[int]:
        return {visitor_of_pictures.get(url).status_code for url in urls}

    assert reachable() == {200}
    _told(garden, photo_added="review")
    assert reachable() == {404}
    garden.event("PATCH", "p1", event, visibility="public")
    assert reachable() == {200}
    for level in ("internal", "followers"):
        garden.event("PATCH", "p1", event, visibility=level)
        assert reachable() == {404}, level
    garden.event("PATCH", "p1", event, visibility="public")
    db.collection(col.PLANT_EVENTS).update({"_key": event, "source_deleted_at": "2026-05-05T00:00:00Z"})
    assert reachable() == {404}
    db.collection(col.PLANT_EVENTS).update({"_key": event, "source_deleted_at": None})
    assert reachable() == {200}
    _level(garden, "p1", "internal")
    assert reachable() == {404}
    _level(garden, "p1", "public")
    assert reachable() == {404}, "a new publication has new addresses"
    assert visitor_of_pictures.get(_listed(db)[0]["photos"][0]["url"]).status_code == 200


def test_a_photo_that_left_the_gallery_is_in_no_event_any_more(db, garden, pictures) -> None:
    _share(garden, avatar_attachment_id=None)
    _told(garden, photo_added="auto")
    photo = _photo(pictures)
    url = _listed(db)[0]["photos"][0]["url"]
    with source_changes_suspended():  # the recorder missed it
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "photo_refs": []})
    assert _listed(db)[0]["photos"] == []
    assert pictures.visitor().get(url).status_code == 404
    assert photo not in str(_listed(db))


def test_the_photo_of_another_plant_named_by_an_event_is_not_shown(db, garden, pictures) -> None:
    _share(garden)
    foreign = pictures.of_plant("p2")
    _event(db, "e1", attachment_ids=[foreign])
    _told(garden, watered="auto")
    assert _listed(db)[0]["photos"] == []


# ── Texts that are released ───────────────────────────────────────────


def test_a_title_stays_inside_until_it_is_released_and_checked(db, garden) -> None:
    """PS-ACC-067, PS-SOC-072: a rule leaves the text out, a person is asked."""
    _share(garden)
    entry = _milestone(db, by="other", title="Ostweg 3 – Besuch Malte")
    event = _of_source(db, entry)["_key"]
    _told(garden, new_leaf="auto")
    assert _listed(db)[0]["title"] is None, "not released"
    _told(garden, new_leaf={"mode": "auto", "disclose": ["title"]})
    (item,) = _listed(db)
    assert (item["title"], item["text"]) == (None, "🍃 Ein neues Blatt."), "released, and not checked"
    assert garden.event("GET", "p1", event).json()["withheld_texts"] == ["title"]
    asked = garden.event("PATCH", "p1", event, visibility="public")
    assert asked.status_code == 409
    assert asked.json()["error_code"] == "identity.text_hints"
    assert {row["field"] for row in asked.json()["details"]} == {"title"}
    assert "Malte" not in asked.text
    hints = [{name: row[name] for name in ("field", "hint", "digest")} for row in asked.json()["details"]]
    answered = garden.event("PATCH", "p1", event, visibility="public", confirm_hints=hints)
    assert answered.status_code == 200, answered.text
    assert answered.json()["withheld_texts"] == []
    assert _listed(db)[0]["title"] == "Ostweg 3 – Besuch Malte"
    diary = ArangoPlantDiaryRepository(db)
    diary.update(entry, diary.get_by_key(entry).model_copy(update={"title": "Ostweg 3 – Besuch Lena"}))
    assert _listed(db)[0]["title"] is None, "nobody answered for the new one"


def test_a_harmless_title_and_caption_are_shown_once_released(db, garden, pictures) -> None:
    _share(garden)
    _milestone(db, by="other", title="Das fünfte Blatt")
    _photo(pictures, by="other", caption="Ganz neu")
    _told(
        garden, new_leaf={"mode": "auto", "disclose": ["title"]}, photo_added={"mode": "auto", "disclose": ["caption"]}
    )
    assert {(item["title"], item["caption"]) for item in _listed(db)} == {
        ("Das fünfte Blatt", None),
        (None, "Ganz neu"),
    }


@pytest.mark.parametrize(
    ("kind", "payload", "field"),
    [
        ("care_done", {"care_category": "Bei Malte, Ostweg 3"}, "care_category"),
        ("harvested", {"quantity": 3.0, "unit": "Ostweg 3"}, "unit"),
        ("pest_detected", {"pest_name": "Maltes Laus, Ostweg 3"}, "pest_name"),
        ("disease_detected", {"label": "wie bei Malte"}, "label"),
    ],
)
def test_free_text_from_an_archive_does_not_go_out_as_a_detail(db, garden, kind, payload, field) -> None:
    _share(garden)
    _event(db, "odd", kind, payload=payload)
    known = {"care_category": "watering", "unit": "g", "pest_name": "Blattlaus", "label": "Echter Mehltau"}
    _event(db, "fine", kind, payload={**payload, field: known[field]})
    _told(garden, **{kind: {"mode": "auto", "disclose": sorted(payload)}})
    shown = sorted(str((item["details"] or {}).get(field)) for item in _listed(db))
    assert shown == sorted(["None", known[field]])
    assert "Ostweg" not in str(_listed(db)) and "Malte" not in str(_listed(db))


# ── The preview is the public answer ──────────────────────────────────


def test_the_preview_shows_event_by_event_what_the_public_gets(db, garden, pictures) -> None:
    _share(garden, avatar_attachment_id=None)
    entry = _milestone(db, by="other", title="Besuch bei Malte", photo_refs=[pictures.of_diary()])
    _photo(pictures, by="other", caption="Neu")
    _event(db, "w1")
    _event(db, "begin", "planted", at="2026-03-14T00:00:00Z")
    release = {"mode": "auto", "disclose": ["title", "caption", "leaf_count"]}
    _told(garden, new_leaf=release, photo_added={"mode": "auto", "disclose": ["caption"]}, planted="auto")
    preview = garden.call("GET", "p1", "/preview/events?visibility=public").json()
    assert preview["is_preview"] and len(preview["items"]) == 3
    assert [item["event"] for item in preview["items"]] == _listed(db)
    by_key = {item["event_key"]: item for item in preview["items"]}
    of_entry = by_key[_of_source(db, entry)["_key"]]
    assert len(of_entry["member_photo_urls"]) == len(of_entry["event"]["photos"]) == 1
    assert of_entry["member_photo_urls"][0].startswith("/api/v1/t/ten_a/attachments/")
    first = garden.call("GET", "p1", "/preview/events?visibility=public&limit=2").json()
    rest = garden.call("GET", "p1", f"/preview/events?visibility=public&limit=2&cursor={first['next_cursor']}").json()
    assert [*first["items"], *rest["items"]] == preview["items"]


def test_the_preview_needs_no_shared_profile_and_an_internal_one_shows_nothing(db, garden) -> None:
    _share(garden, level="internal")
    _event(db, "w1")
    _told(garden, watered="auto")
    assert len(garden.call("GET", "p1", "/preview/events").json()["items"]) == 1
    assert garden.call("GET", "p1", "/preview/events?visibility=internal").json()["items"] == []
    _event(db, "w2", plant_instance_key="p2")
    assert garden.call("GET", "p2", "/preview/events").json()["error_code"] == "identity.not_found"


# ── A deleted profile takes its releases along (PS-PI-019) ────────────


def _delete(garden: Garden, slug: str = "mona") -> None:
    deleted = garden.call("DELETE", "p1", confirm_slug=slug)
    assert deleted.status_code == 204, deleted.text


def _released_in_every_way(db, garden: Garden, pictures: Pictures) -> str:
    """Three events a shared profile shows, one a person keeps inside; the address of a photo."""
    with signed_in():
        _photo(pictures)
        titled = _of_source(db, _milestone(db, title="Besuch bei Malte"))["_key"]
    _event(db, "by_hand")
    _event(db, "old", origin="backfill")
    _event(db, "kept", visibility="internal", visibility_set_by_hand=True)
    _told(garden, new_leaf={"mode": "review", "disclose": ["title"]})
    hints = garden.event("PATCH", "p1", titled, visibility="public").json()["details"]
    confirmed = [{name: row[name] for name in ("field", "hint", "digest")} for row in hints]
    assert garden.event("PATCH", "p1", titled, visibility="public", confirm_hints=confirmed).status_code == 200
    for event in ("by_hand", "old"):
        garden.event("PATCH", "p1", event, visibility="public")
    shown = _listed(db)
    assert len(shown) == 4
    assert "Besuch bei Malte" in str(shown)
    return next(item["photos"][0]["url"] for item in shown if item["photos"])


@pytest.mark.parametrize("before", ["shared", "paused", "internal", "blocked"])
def test_a_new_profile_of_the_plant_starts_with_nothing_of_the_deleted_one(db, garden, pictures, before) -> None:
    _share(garden, avatar_attachment_id=None)
    url = _released_in_every_way(db, garden, pictures)
    if before == "paused":
        garden.call("POST", "p1", "/status", status="paused")
    elif before == "internal":
        _level(garden, "p1", "internal")
    elif before == "blocked":
        _stored(db, "p1", status="suspended", status_reason="operator")
    _delete(garden)
    _share_again(db, garden, was_blocked=before == "blocked")
    assert _listed(db, "lisa") == []
    assert pictures.visitor().get(url).status_code == 404
    rows = {row["key"]: row for row in garden.timeline("p1").json()["items"]}
    assert {row["visibility"] for row in rows.values()} == {"internal"}
    assert [key for key, row in rows.items() if row["visibility_set_by_hand"]] == ["kept"]
    stored = list(db.collection(col.PLANT_EVENTS).all())
    assert not any(row.get("released_by_own_action") or row.get("checked_texts") for row in stored)
    with signed_in():
        _milestone(db)
    assert len(_listed(db, "lisa")) == 1, "what is new appears"
    garden.event("PATCH", "p1", "old", visibility="public")
    assert len(_listed(db, "lisa")) == 2, "and what is released again"


def _share_again(db, garden: Garden, *, was_blocked: bool) -> None:
    created = garden.call("POST", "p1", public_slug="lisa", display_name="Mona", avatar_attachment_id=None)
    assert created.status_code == 201, created.text
    if was_blocked:  # the block outlives the profile (PS-PI-017); here the operator lifts it
        assert created.json()["status"] == "suspended"
        _stored(db, "p1", status="active", status_reason=None)
    _level(garden, "p1", "public")


def _stored(db, plant: str, **fields: Any) -> None:
    db.collection(col.PLANT_IDENTITIES).update({"_key": profile_of(db, plant)["_key"], **fields}, keep_none=False)


def test_a_level_kept_inside_by_hand_stays_inside_on_the_new_profile(db, garden) -> None:
    _share(garden)
    with signed_in():
        mine = _of_source(db, _milestone(db))["_key"]  # also released by my own action: that ends, the level stays
    _event(db, "kept")
    _event(db, "other", "new_leaf")
    for event in (mine, "kept"):
        garden.event("PATCH", "p1", event, visibility="internal")
    _delete(garden)
    _share_again(db, garden, was_blocked=False)
    _told(garden, watered="auto", new_leaf="auto")
    assert len(_listed(db, "lisa")) == 1
    for event in (mine, "kept"):
        row = garden.event("GET", "p1", event).json()
        assert (row["visibility"], row["visibility_set_by_hand"]) == ("internal", True)


def test_the_events_of_other_plants_keep_their_releases(db, garden) -> None:
    _share(garden)
    _share(garden, "p2", slug="lisa")
    _event(db, "mine")
    _event(db, "theirs", plant_instance_key="p2")
    for plant, event in (("p1", "mine"), ("p2", "theirs")):
        garden.event("PATCH", plant, event, visibility="public")
    _delete(garden)
    assert len(_listed(db, "lisa")) == 1


@pytest.mark.parametrize("way", ["hidden", "paused", "archived"])
def test_a_profile_that_is_only_put_away_keeps_its_releases(db, garden, pictures, way) -> None:
    _share(garden, avatar_attachment_id=None)
    _released_in_every_way(db, garden, pictures)
    if way == "hidden":
        _level(garden, "p1", "internal")
    else:
        garden.call("POST", "p1", "/status", status=way)
        garden.call("POST", "p1", "/status", status="active")
    _level(garden, "p1", "public")
    assert len(_listed(db)) == 4


@pytest.mark.parametrize("fails", ["the events", "the profile", "the log"])
def test_a_deletion_that_fails_changes_neither_the_profile_nor_the_releases(
    db, garden, pictures, monkeypatch, fails
) -> None:
    _share(garden, avatar_attachment_id=None)
    _released_in_every_way(db, garden, pictures)
    before = {name: sorted(map(str, db.collection(name).all())) for name in (col.PLANT_IDENTITIES, col.PLANT_EVENTS)}
    with monkeypatch.context() as broken:
        if fails == "the events":
            broken.setattr(plant_identity_lifecycle, "_TAKE_BACK_RELEASES", "FOR e IN @@events UPDATE nonsense")
        elif fails == "the profile":
            broken.setattr(TransactionCollection, "replace", _away)
        else:
            broken.setattr(plant_identity_lifecycle, "write_audit", _away)
        with pytest.raises(Exception):  # noqa: B017, PT011 - whatever it was: nothing may have changed
            service_over(db, public=True)._repo.change(
                "p1",
                lambda row: PlantIdentityEngine.tombstone(row.identity, now=datetime.now(UTC)),
                tenant_key=A,
                actor_key="me",
            )
    assert {name: sorted(map(str, db.collection(name).all())) for name in before} == before
    assert len(_listed(db)) == 4


def test_a_photo_recorded_while_the_profile_is_deleted_is_not_for_the_next_one(db, garden, monkeypatch) -> None:
    """The recorder asked whether the profile is shared, the profile went, then the recorder wrote."""
    _share(garden)
    asks = ArangoPlantEventRepository._release_own_actions

    def asks_and_then_it_is_gone(self, *args: Any) -> None:
        asks(self, *args)
        _delete(garden)

    with monkeypatch.context() as late, signed_in():
        late.setattr(ArangoPlantEventRepository, "_release_own_actions", asks_and_then_it_is_gone)
        entry = _milestone(db)
    assert _of_source(db, entry)["released_by_own_action"], "the case the time of the record is for"
    _share_again(db, garden, was_blocked=False)
    assert _listed(db, "lisa") == []


def test_with_the_plant_its_events_go_too(db, garden) -> None:
    """Nothing is left that a profile could show."""
    _share(garden)
    _event(db, "e1")
    garden.event("PATCH", "p1", "e1", visibility="public")
    assert ArangoPlantInstanceRepository(db).delete("p1")
    assert db.collection(col.PLANT_EVENTS).count() == 0


# ── An own action is meant for a profile somebody sees (PS-SOC-004a) ──


def _nobody_sees_it(db, why: str):
    """Keeps the profile of ``p1`` from everybody, whatever its level says; the answer undoes it."""
    with source_changes_suspended():
        if why == "blocked":
            _stored(db, "p1", status="suspended", status_reason="operator")
            return lambda: _stored(db, "p1", status="active", status_reason=None)
        if why == "an older period":
            _stored(db, "p1", level_chosen_in="an-earlier-one")
            return lambda: _stored(db, "p1", level_chosen_in=PERIOD)
        if why == "switched off":
            db.collection(col.SYSTEM_META).update({"_key": SWITCH_KEY, "period": None})
            return lambda: db.collection(col.SYSTEM_META).update({"_key": SWITCH_KEY, "period": PERIOD})
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": "hemp"})
        return lambda: db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": "monstera"})


NOT_SEEN = ["blocked", "an older period", "switched off", "a restricted species"]


@pytest.mark.parametrize("why", NOT_SEEN)
def test_what_is_recorded_while_nobody_sees_the_profile_does_not_come_out_later(db, garden, pictures, why) -> None:
    _share(garden, avatar_attachment_id=None)
    undo = _nobody_sees_it(db, why)
    with signed_in():
        _photo(pictures)
        _milestone(db)
    with source_changes_suspended():
        undo()
    assert _listed(db) == []
    with signed_in():
        _milestone(db)
    assert len(_listed(db)) == 1, "what is recorded now appears"


def test_a_photo_added_while_nobody_sees_the_profile_takes_the_entry_back(db, garden, pictures) -> None:
    _share(garden, avatar_attachment_id=None)
    diary = ArangoPlantDiaryRepository(db)
    with signed_in():
        entry = _milestone(db)
        assert len(_listed(db)) == 1
        undo = _nobody_sees_it(db, "blocked")
        diary.update(entry, diary.get_by_key(entry).model_copy(update={"photo_refs": [pictures.upload()]}))
    with source_changes_suspended():
        undo()
    assert _listed(db) == []


@pytest.mark.parametrize("when", ["recorded", "edited"])
@pytest.mark.parametrize(("by", "appears"), [("me", True), ("other", False)])
def test_an_own_entry_with_a_photo_of_somebody_else_waits_for_its_release(
    db, garden, pictures, when, by, appears
) -> None:
    """The lead may put the photo of another member into an entry: that is no release by its owner."""
    _share(garden, avatar_attachment_id=None)
    photo = pictures.upload()
    db.collection(col.ATTACHMENTS).update({"_key": photo, "created_by": by})
    diary = ArangoPlantDiaryRepository(db)
    with signed_in():
        entry = _milestone(db, photo_refs=[photo] if when == "recorded" else [])
        if when == "edited":
            diary.update(entry, diary.get_by_key(entry).model_copy(update={"photo_refs": [photo]}))
    assert _of_source(db, entry)["attachment_ids"] == [photo]
    assert bool(_listed(db)) is appears


# ── A hint is answered for, not a text (PS-SOC-072) ───────────────────


def test_a_text_nobody_was_asked_about_gets_its_hint_later(db, garden) -> None:
    _share(garden)
    entry = _milestone(db, by="other", title="Das Blatt von Ostrid")
    event = _of_source(db, entry)["_key"]
    _told(garden, new_leaf={"mode": "review", "disclose": ["title"]})
    assert garden.event("PATCH", "p1", event, visibility="public").status_code == 200
    assert _listed(db)[0]["title"] == "Das Blatt von Ostrid"
    _joins(db, "Ostrid")
    assert _listed(db)[0]["title"] is None
    assert garden.event("GET", "p1", event).json()["withheld_texts"] == ["title"]


def test_an_answer_for_one_hint_is_none_for_another(db, garden) -> None:
    _share(garden)
    event = _of_source(db, _milestone(db, by="other", title="Ostweg 3 mit Ostrid"))["_key"]
    _told(garden, new_leaf={"mode": "review", "disclose": ["title"]})

    def asked() -> list[dict[str, str]]:
        answer = garden.event("PATCH", "p1", event, visibility="public")
        assert answer.status_code == 409, answer.text
        return [{name: row[name] for name in ("field", "hint", "digest")} for row in answer.json()["details"]]

    first = asked()
    assert [row["hint"] for row in first] == ["address"]
    assert garden.event("PATCH", "p1", event, visibility="public", confirm_hints=first).status_code == 200
    assert _listed(db)[0]["title"] == "Ostweg 3 mit Ostrid"
    _joins(db, "Ostrid")
    assert _listed(db)[0]["title"] is None
    second = asked()
    assert [row["hint"] for row in second] == ["person_name"], "the first one is answered"
    assert garden.event("PATCH", "p1", event, visibility="public", confirm_hints=second).status_code == 200
    assert _listed(db)[0]["title"] == "Ostweg 3 mit Ostrid"


def _joins(db, name: str) -> None:
    put(db, col.USERS, _key="new", display_name=name, email="new@example.org", is_active=True)
    put(db, col.MEMBERSHIPS, _key="m_new", tenant_key=A, user_key="new", role="viewer", is_active=True)


# ── More about pictures ───────────────────────────────────────────────


def _urls(db, address: str = "mona") -> list[str]:
    return [url for item in _listed(db, address) for photo in item["photos"] for url in photo.values() if "/" in url]


def test_a_photo_in_two_events_is_reachable_while_one_of_them_is_shown(db, garden, pictures) -> None:
    _share(garden, avatar_attachment_id=None)
    photo = _photo(pictures, by="other")
    for event in ("shown", "hidden"):
        _event(db, event, attachment_ids=[photo])
    garden.event("PATCH", "p1", "shown", visibility="public")
    garden.event("PATCH", "p1", "hidden", visibility="internal")
    (url, _) = _urls(db)
    assert pictures.visitor().get(url).status_code == 200
    garden.event("PATCH", "p1", "shown", visibility="internal")
    assert pictures.visitor().get(url).status_code == 404


@pytest.mark.parametrize("why", [why for why in NOT_SEEN if why != "switched off"])
def test_a_picture_goes_with_the_profile(db, garden, pictures, why) -> None:
    _share(garden, avatar_attachment_id=None)
    _event(db, "e1", attachment_ids=[_photo(pictures, by="other")])
    garden.event("PATCH", "p1", "e1", visibility="public")
    urls = _urls(db)
    assert {pictures.visitor().get(url).status_code for url in urls} == {200}
    undo = _nobody_sees_it(db, why)
    assert {pictures.visitor().get(url).status_code for url in urls} == {404}
    with source_changes_suspended():
        undo()
    assert {pictures.visitor().get(url).status_code for url in urls} == {200}


@pytest.mark.parametrize("named_by_an_event", [True, False])
def test_an_address_made_for_the_photo_of_another_plant_shows_nothing(db, garden, pictures, named_by_an_event) -> None:
    """Even signed with the key of the installation."""
    _share(garden, avatar_attachment_id=None)
    own, foreign = _photo(pictures, by="other"), pictures.of_plant("p2")
    _event(db, "e1", attachment_ids=[own, foreign] if named_by_an_event else [own])
    garden.event("PATCH", "p1", "e1", visibility="public")
    (url, _) = _urls(db)
    place, _, address = url.rpartition("/")
    image = ADDRESSES.image_at(address)
    assert isinstance(image, PublicImage) and image.attachment_id == own
    made = ADDRESSES.address_of(replace(image, attachment_id=foreign))
    assert pictures.visitor().get(f"{place}/{address}").status_code == 200
    assert pictures.visitor().get(f"{place}/{made}").status_code == 404


def test_a_picture_is_reachable_exactly_as_far_back_as_the_list_goes(db, garden, pictures, monkeypatch) -> None:
    _share(garden, avatar_attachment_id=None)
    _event(db, "old", at="2026-04-01T09:00:00Z", attachment_ids=[_photo(pictures, by="other")])
    garden.event("PATCH", "p1", "old", visibility="public")
    (url, _) = _urls(db)
    _told(garden, watered="auto")
    for day in (2, 3):
        _event(db, f"w{day}", at=f"2026-04-0{day}T09:00:00Z")
    assert pictures.visitor().get(url).status_code == 200
    monkeypatch.setattr(plant_profile_event_service, "MAX_PROFILE_EVENTS", 2)
    assert _urls(db) == []
    assert pictures.visitor().get(url).status_code == 404


def test_no_address_is_made_for_a_picture_that_is_not_shown(db, garden, pictures, monkeypatch) -> None:
    _share(garden, avatar_attachment_id=None)
    _event(db, "e1", attachment_ids=[_photo(pictures, by="other"), pictures.of_plant("p2")])
    garden.event("PATCH", "p1", "e1", visibility="public")
    made: list[PublicImage] = []
    address = PublicMediaAddressEngine.address_of
    monkeypatch.setattr(
        PublicMediaAddressEngine, "address_of", lambda self, image: made.append(image) or address(self, image)
    )
    assert len(_urls(db)) == len(made) == 2


def test_events_and_pictures_have_a_budget_each(db, garden, pictures, monkeypatch) -> None:
    """One list asks for more pictures than a visitor may open pages."""
    _share(garden, avatar_attachment_id=None)
    _event(db, "e1", attachment_ids=[_photo(pictures, by="other")])
    garden.event("PATCH", "p1", "e1", visibility="public")
    (url, _) = _urls(db)
    monkeypatch.setattr(settings, "social_public_rate_limit", "2/minute")
    monkeypatch.setattr(settings, "social_public_media_rate_limit", "3/minute")
    monkeypatch.setattr(limiter, "enabled", True)
    limiter.reset()
    visitor(db)
    client = pictures.visitor()
    assert [client.get(url).status_code for _ in range(4)] == [200, 200, 200, 429]
    assert [client.get(f"{DATA}{slug}/events").status_code for slug in ("mona", "nobody", "mona")] == [200, 404, 429]


# ── A release and a deletion at once (PS-PI-019) ──────────────────────


def test_a_release_for_a_profile_that_was_deleted_meanwhile_is_refused(db, garden, monkeypatch) -> None:
    _share(garden)
    _event(db, "e1")
    stores = ArangoPlantEventRepository.set_level

    def deleted_first(self, *args: Any, **kwargs: Any) -> bool:
        _delete(garden)
        return stores(self, *args, **kwargs)

    with monkeypatch.context() as late:
        late.setattr(ArangoPlantEventRepository, "set_level", deleted_first)
        refused = garden.event("PATCH", "p1", "e1", visibility="public")
    assert refused.status_code == 409, refused.text
    _share_again(db, garden, was_blocked=False)
    assert _listed(db, "lisa") == []
    assert garden.event("PATCH", "p1", "e1", visibility="public").status_code == 200


def test_a_deletion_that_starts_during_a_release_waits_and_takes_it_back(db, garden, monkeypatch) -> None:
    """It would otherwise not see the release: nothing of this event was released when it began."""
    _share(garden)
    _event(db, "e1")
    deletion = Thread(target=_delete, args=(garden,))
    reads = plant_event_repository.get_document

    def read_and_then_it_begins(*args: Any) -> Any:
        found = reads(*args)
        if deletion.ident is None:
            deletion.start()
            deletion.join(timeout=2.0)
        return found

    with monkeypatch.context() as during:
        during.setattr(plant_event_repository, "get_document", read_and_then_it_begins)
        assert garden.event("PATCH", "p1", "e1", visibility="public").status_code == 200
    deletion.join(timeout=20.0)
    assert profile_of(db, "p1") is None
    event = db.collection(col.PLANT_EVENTS).get("e1")
    assert (event["visibility"], event["visibility_set_by_hand"]) == ("internal", False)


@pytest.mark.parametrize("chosen", ["internal", None])
def test_keeping_an_event_inside_needs_no_profile(db, garden, monkeypatch, chosen) -> None:
    """And it brings back nothing the deletion took: neither the level nor what was answered for."""
    _share(garden)
    _told(garden, new_leaf={"mode": "review", "disclose": ["title"]})
    event = _of_source(db, _milestone(db, by="other", title="Besuch bei Malte"))["_key"]
    hints = garden.event("PATCH", "p1", event, visibility="public").json()["details"]
    confirmed = [{name: row[name] for name in ("field", "hint", "digest")} for row in hints]
    assert garden.event("PATCH", "p1", event, visibility="public", confirm_hints=confirmed).status_code == 200
    assert db.collection(col.PLANT_EVENTS).get(event)["checked_texts"]
    stores = ArangoPlantEventRepository.set_level

    def deleted_first(self, *args: Any, **kwargs: Any) -> bool:
        _delete(garden)
        return stores(self, *args, **kwargs)

    with monkeypatch.context() as late:
        late.setattr(ArangoPlantEventRepository, "set_level", deleted_first)
        assert garden.event("PATCH", "p1", event, visibility=chosen).status_code == 200
    stored = db.collection(col.PLANT_EVENTS).get(event)
    assert {name: stored[name] for name in ("visibility", "visibility_set_by_hand", "checked_texts")} == {
        "visibility": "internal",
        "visibility_set_by_hand": chosen is not None,
        "checked_texts": [],
    }


# ── A level chosen by hand covers the photos it was chosen for (PS-SOC-004a) ──


def _edited(db, entry: str, **fields: Any) -> None:
    diary = ArangoPlantDiaryRepository(db)
    diary.update(entry, diary.get_by_key(entry).model_copy(update=fields))


@pytest.mark.parametrize("level", ["public", "followers"])
@pytest.mark.parametrize("edit", ["adds", "swaps"])
def test_a_photo_that_comes_later_takes_the_chosen_level_back(db, garden, pictures, edit, level) -> None:
    _share(garden, avatar_attachment_id=None)
    first, later = pictures.upload(), pictures.upload()
    entry = _milestone(db, by="other", photo_refs=[first])
    event = _of_source(db, entry)["_key"]
    garden.event("PATCH", "p1", event, visibility=level)
    _edited(db, entry, photo_refs=[first, later] if edit == "adds" else [later])
    stored = _of_source(db, entry)
    assert later in stored["attachment_ids"]
    assert (stored["visibility"], stored["visibility_set_by_hand"]) == ("internal", False)
    assert _listed(db) == []
    garden.event("PATCH", "p1", event, visibility="public")
    assert len(_listed(db)) == 1


def test_an_edit_without_a_new_photo_keeps_the_chosen_level(db, garden, pictures) -> None:
    _share(garden, avatar_attachment_id=None)
    first, second = pictures.upload(), pictures.upload()
    entry = _milestone(db, by="other", photo_refs=[first, second])
    event = _of_source(db, entry)["_key"]
    garden.event("PATCH", "p1", event, visibility="public")
    for fields in ({"text": "Anders"}, {"photo_refs": [second, first]}, {"photo_refs": [second]}, {"photo_refs": []}):
        _edited(db, entry, **fields)
        stored = _of_source(db, entry)
        assert (stored["visibility"], stored["visibility_set_by_hand"]) == ("public", True), fields


def test_a_later_photo_leaves_an_event_kept_inside_where_it_is(db, garden, pictures) -> None:
    _share(garden, avatar_attachment_id=None)
    _told(garden, new_leaf="auto")
    entry = _milestone(db, by="other")
    garden.event("PATCH", "p1", _of_source(db, entry)["_key"], visibility="internal")
    _edited(db, entry, photo_refs=[pictures.upload()])
    assert _of_source(db, entry)["visibility_set_by_hand"] is True
    assert _listed(db) == []


def test_a_photo_that_comes_while_somebody_releases_is_not_released_with_it(db, garden, pictures, monkeypatch) -> None:
    _share(garden, avatar_attachment_id=None)
    entry = _milestone(db, by="other")
    event = _of_source(db, entry)["_key"]
    stores = ArangoPlantEventRepository.set_level

    def edited_first(self, *args: Any, **kwargs: Any) -> bool:
        _edited(db, entry, photo_refs=[pictures.upload()])
        return stores(self, *args, **kwargs)

    with monkeypatch.context() as late:
        late.setattr(ArangoPlantEventRepository, "set_level", edited_first)
        assert garden.event("PATCH", "p1", event, visibility="public").status_code == 409
    assert _listed(db) == []


# ── An answer is for the people it was given for (PS-SOC-005a) ────────


def test_a_second_person_in_a_confirmed_text_asks_again_and_one_who_leaves_does_not(db, garden) -> None:
    _share(garden)
    _joins(db, "Ostrid Berg")
    db.collection(col.MEMBERSHIPS).update({"_key": "m_new", "is_active": False})
    event = _of_source(db, _milestone(db, by="other", title="Malte mit Ostrid"))["_key"]
    _told(garden, new_leaf={"mode": "review", "disclose": ["title"]})

    def confirm() -> None:
        asked = garden.event("PATCH", "p1", event, visibility="public")
        assert asked.status_code == 409, asked.text
        hints = [{name: row[name] for name in ("field", "hint", "digest")} for row in asked.json()["details"]]
        assert garden.event("PATCH", "p1", event, visibility="public", confirm_hints=hints).status_code == 200

    def shown() -> str | None:
        return _listed(db)[0]["title"]

    confirm()
    assert shown() == "Malte mit Ostrid"
    db.collection(col.MEMBERSHIPS).update({"_key": "m_new", "is_active": True})
    assert shown() is None, "nobody was asked about Ostrid"
    confirm()
    assert shown() == "Malte mit Ostrid"
    stored = str(db.collection(col.PLANT_EVENTS).get(event)["checked_texts"]).lower()
    assert stored.count("person_name") == 2
    for plain in ("malte", "ostrid", "berg", "other", "'new'"):
        assert plain not in stored
    db.collection(col.MEMBERSHIPS).update({"_key": "m_new", "is_active": False})
    assert shown() == "Malte mit Ostrid", "one who leaves asks nothing"


# ── Other ways an event could come out ────────────────────────────────


def test_a_plant_that_is_in_another_garden_shows_nothing_there_or_here(db, garden) -> None:
    """The application moves no plant between gardens; were one moved, its events and its profile stay behind."""
    _share(garden)
    _event(db, "e1")
    garden.event("PATCH", "p1", "e1", visibility="public")
    with source_changes_suspended():
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "tenant_key": "ten_b"})
    assert visitor(db).get(f"{DATA}mona/events").status_code == 404
    there = Garden(db, tenant="ten_b", public=True)
    created = there.call("POST", "p1", public_slug="lisa", display_name="Mona")
    if created.status_code == 201:
        _level(there, "p1", "public")
        assert _listed(db, "lisa") == []


def test_a_member_who_leaves_brings_out_no_event(db, garden) -> None:
    _share(garden)
    _milestone(db, by="other")
    _event(db, "e1", actor={"kind": "user", "user_key": "other"})
    db.collection(col.MEMBERSHIPS).delete("m_other")
    assert _listed(db) == []


# ── A profile that rests tells nothing new (PS-SOC-004a, §9.5) ────────


def _rests(garden: Garden, db, how: str) -> None:
    if how == "blocked":
        _stored(db, "p1", status="suspended", status_reason="operator")
    else:
        assert garden.call("POST", "p1", "/status", status=how).status_code == 200


def _wakes(garden: Garden, db, how: str) -> None:
    if how == "blocked":
        _stored(db, "p1", status="active", status_reason=None)
    else:
        assert garden.call("POST", "p1", "/status", status="active").status_code == 200


@pytest.mark.parametrize("by", ["me", "other"])
@pytest.mark.parametrize("how", ["paused", "archived", "blocked"])
def test_what_is_recorded_while_the_profile_rests_waits_also_afterwards(db, garden, how, by) -> None:
    """By rule and by own action alike; what was seen before stays, and what comes later follows the rules again."""
    _share(garden)
    _told(garden, new_leaf="auto")
    with signed_in():
        before = _of_source(db, _milestone(db, by="other"))["_key"]
        assert len(_listed(db)) == 1
        _rests(garden, db, how)
        entry = _milestone(db, by=by)
        waiting = _of_source(db, entry)["_key"]
        if how != "blocked":
            assert len(_listed(db)) == 1, "the page stays as it was"
            row = garden.event("GET", "p1", waiting).json()
            assert (row["visibility"], row["hidden_because"]) == ("internal", "waiting")
        _wakes(garden, db, how)
        assert len(_listed(db)) == 1, "nothing comes out by itself"
        _edited(db, entry, text="Anders", measurements={"leaf_count": 4})
        assert len(_listed(db)) == 1, "nor by an edit"
        _milestone(db, by="other")
        assert len(_listed(db)) == 2
    assert garden.event("GET", "p1", before).json()["effective_visibility"] == "public"
    assert garden.event("PATCH", "p1", waiting, visibility="public").json()["hidden_because"] is None
    assert len(_listed(db)) == 3
    assert garden.event("PATCH", "p1", waiting, visibility=None).json()["hidden_because"] == "waiting"
    assert len(_listed(db)) == 2, "left to the rules it waits again"


def test_a_level_chosen_by_hand_wins_while_the_profile_rests(db, garden) -> None:
    _share(garden)
    _rests(garden, db, "paused")
    event = _of_source(db, _milestone(db, by="other"))["_key"]
    assert garden.event("GET", "p1", event).json()["hidden_because"] is None, "no rule would show it anyway"
    assert garden.event("PATCH", "p1", event, visibility="public").json()["effective_visibility"] == "public"
    assert len(_listed(db)) == 1


def test_an_edit_while_the_profile_rests_keeps_what_was_seen_but_shows_no_new_photo(db, garden, pictures) -> None:
    _share(garden, avatar_attachment_id=None)
    _told(garden, new_leaf="auto")
    entry = _milestone(db, by="other")
    _rests(garden, db, "paused")
    _edited(db, entry, text="Anders")
    assert len(_listed(db)) == 1
    _edited(db, entry, photo_refs=[pictures.upload()])
    assert _listed(db) == []
    _wakes(garden, db, "paused")
    assert _listed(db) == []


def test_an_entry_that_becomes_a_milestone_while_the_profile_rests_waits(db, garden) -> None:
    _share(garden)
    _told(garden, milestone="auto")
    entry = _milestone(db, by="other", entry_type="observation", milestone_kind=None)
    _rests(garden, db, "paused")
    _edited(db, entry, entry_type="milestone")
    assert _of_source(db, entry)["event_type"] == "milestone"
    assert _listed(db) == []
    _wakes(garden, db, "paused")
    assert _listed(db) == []


def test_the_event_of_the_plant_leaving_waits(db, garden) -> None:
    """The profile goes to the archive in the same transaction; the event is told after that."""
    _share(garden, show_lifespan=True)
    _told(garden, removed="auto", new_leaf="auto")
    _milestone(db, by="other")
    plants = ArangoPlantInstanceRepository(db)
    plants.update("p1", plants.get_by_key("p1").model_copy(update={"removed_on": datetime.now(UTC).date()}))
    assert profile_of(db, "p1")["status"] == "archived"
    (gone,) = (row for row in db.collection(col.PLANT_EVENTS).all() if row["event_type"] == "removed")
    assert [item["event_type"] for item in _listed(db)] == ["new_leaf"]
    assert garden.event("GET", "p1", gone["_key"]).json()["hidden_because"] == "waiting"
    garden.event("PATCH", "p1", gone["_key"], visibility="public")
    assert {item["event_type"] for item in _listed(db)} == {"new_leaf", "removed"}


def test_the_profile_of_another_plant_does_not_make_this_one_wait(db, garden) -> None:
    _share(garden)
    _share(garden, "p2", slug="lisa")
    _told(garden, new_leaf="auto")
    assert garden.call("POST", "p2", "/status", status="paused").status_code == 200
    _milestone(db, by="other")
    assert len(_listed(db)) == 1


@pytest.mark.parametrize("rests", [True, False])
def test_a_watering_that_names_the_bed_again_waits_only_if_the_profile_rests(db, garden, rests) -> None:
    """Its event went with the bed and comes back with it: new to the profile, whenever it was recorded."""
    _share(garden)
    _told(garden, watered="auto")
    for slot in ("slot_1", "slot_2"):
        db.collection(col.SLOTS).insert({"_key": slot, "location_key": "bed", "slot_id": slot}, overwrite=True)
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "slot_key": "slot_1"})
    logs = ArangoWateringLogRepository(db)
    log = logs.create(WateringLog(tenant_key=A, logged_at=datetime.now(UTC), volume_liters=1, slot_keys=["slot_1"]))
    assert len(_listed(db)) == 1

    def places(*slots: str) -> None:
        logs.update(log.key, logs.get_by_key(log.key).model_copy(update={"slot_keys": list(slots)}))

    places("slot_2")
    assert _listed(db) == []
    if rests:
        _rests(garden, db, "paused")
    places("slot_1")
    assert _of_source(db, log.key)["source_deleted_at"] is None
    assert len(_listed(db)) == (0 if rests else 1)
