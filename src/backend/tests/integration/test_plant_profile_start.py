"""REQ-055 §25.3, PS-UX-004, PS-UX-014 (F-43) — before a plant has a profile, over the real service and ArangoDB."""

from __future__ import annotations

from typing import Any

import pytest

from app.api.v1.auth.router import limiter
from app.common.dependencies import get_plant_event_backfill_service, get_plant_profile_nudge_service
from app.common.enums import PlantEventType, TenantRole
from app.common.exceptions import TimelineBackfillUnavailableError
from app.data_access.arango import collections as col
from app.data_access.arango.plant_event_repository import ArangoPlantEventRepository
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.domain.services.plant_profile_nudge_service import PlantProfileNudgeService
from app.domain.services.user_preference_service import UserPreferenceService
from app.main import app
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_http import PERSON, Garden
from tests.support.plant_identity_pictures import Pictures
from tests.support.plant_identity_world import A, B, lay_out, put, service_over
from tests.support.seed_boot import create_database

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture(scope="module")
def database():
    name = run_database_name("plant_profile_start")
    system, db = create_database(name)
    yield db
    system.delete_database(name)


@pytest.fixture
def db(database):
    limiter.reset()
    lay_out(database)
    for name in (col.ATTACHMENTS, col.PLANT_DIARY_ENTRIES, col.USER_PREFERENCES):
        database.collection(name).truncate()
    yield database
    limiter.reset()
    app.dependency_overrides.clear()


class Counted:
    """Stands for the timeline: what it knows is the subject of ``test_plant_event_backfill.py``."""

    def __init__(self, known: dict[PlantEventType, int] | None) -> None:
        self._known = known

    def count_known(self, plant_key: str, *, tenant_key: str) -> dict[PlantEventType, int]:
        if self._known is None:
            raise TimelineBackfillUnavailableError
        return self._known

    def on_timeline_opened(self, plant_key: str, *, tenant_key: str) -> None:
        pass


def _member(
    db,
    tenant: str = A,
    *,
    known: dict[PlantEventType, int] | None = None,
    user=PERSON,
    role: TenantRole = TenantRole.LEAD,
    **service: Any,
) -> Garden:
    garden = Garden(db, tenant, role, user, **service)
    routes = garden.overrides
    routes[get_plant_event_backfill_service] = lambda: Counted(known)
    routes[get_plant_profile_nudge_service] = lambda: PlantProfileNudgeService(
        ArangoPlantIdentityRepository(db),
        ArangoPlantInstanceRepository(db),
        ArangoPlantEventRepository(db),
        UserPreferenceService(db),
        service_over(db, **service),
    )
    return garden


def _start(garden: Garden, plant: str = "p1") -> dict[str, Any]:
    response = garden.call("GET", plant, "/start")
    assert response.status_code == 200, response.text
    return response.json()


# ── What the empty tab says ───────────────────────────────────────────


def test_the_start_has_the_name_a_profile_gets_and_what_is_known(db) -> None:
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "plant_name": " Mona "})
    viewer = _member(
        db,
        known={PlantEventType.PHOTO_ADDED: 3, PlantEventType.WATERED: 12, PlantEventType.PLANTED: 1},
        role=TenantRole.VIEWER,
        public=True,
    )
    assert _start(viewer) == {
        "display_name": "Mona",
        "since": "2026-03-01",
        "photo_count": 3,
        "watering_count": 12,
        "visibility_restriction": None,
    }
    assert viewer.call("GET", "p1").status_code == 404, "nothing was stored"
    created = _member(db).call("POST", "p1").json()
    assert created["display_name"] == "Mona"


def test_without_the_numbers_the_start_still_answers(db) -> None:
    start = _start(_member(db, known=None))
    assert (start["photo_count"], start["watering_count"]) == (None, None)
    assert start["display_name"] == "Fensterblatt"
    empty = _start(_member(db, known={}))
    assert (empty["photo_count"], empty["watering_count"]) == (0, 0)


@pytest.mark.parametrize(
    ("plant", "public", "restriction"),
    [
        ("p1", True, None),
        ("p1", False, "public_profiles_disabled"),
        ("c1", True, "regulated_species"),
        ("c1", False, "regulated_species"),
    ],
)
def test_the_start_says_what_a_profile_will_say(db, plant, public, restriction) -> None:
    garden = _member(db, known={}, public=public)
    assert _start(garden, plant)["visibility_restriction"] == restriction
    assert garden.call("POST", plant).json()["visibility_restriction"] == restriction


def _leave_a_block(db, garden: Garden, plant: str = "p1") -> None:
    """The operator blocked the profile, and the garden deleted it."""
    slug = garden.call("POST", plant).json()["public_slug"]
    db.collection(col.PLANT_IDENTITIES).update_match(
        {"plant_instance_key": plant}, {"status": "suspended", "status_reason": "operator"}
    )
    assert garden.call("DELETE", plant, confirm_slug=slug).status_code == 204


def test_a_block_left_by_a_deleted_profile_is_said_before_there_is_a_new_one(db) -> None:
    garden = _member(db, known={}, public=True)
    _leave_a_block(db, garden)
    for _ in range(2):  # asking lifts nothing
        assert _start(garden)["visibility_restriction"] == "operator_blocked"
        preview = _preview(garden, "visibility=unlisted&display_name=Mona").json()
        assert (preview["profile"], preview["hidden_because"]) == (None, "suspended")
    assert _start(garden, "p2")["visibility_restriction"] is None
    created = garden.call("POST", "p1").json()
    assert (created["status"], created["visibility_restriction"]) == ("suspended", None)


def test_a_synonym_restricts_before_the_profile_exists_too(db) -> None:
    db.collection(col.SPECIES).update({"_key": "monstera", "synonyms": ["Cannabis monstera"]})
    assert _start(_member(db, known={}, public=True))["visibility_restriction"] == "regulated_species"


# ── The preview before saving (PS-UX-004) ─────────────────────────────


def _preview(garden: Garden, query: str, plant: str = "p1"):
    return garden.call("GET", plant, f"/preview?{query}")


def test_the_preview_before_saving_is_the_one_after_it(db, tmp_path, monkeypatch) -> None:
    photo = Pictures(db, tmp_path, monkeypatch).of_plant()
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "cover_photo_ref": photo})
    garden = _member(db, public=True)
    before = _preview(garden, "visibility=unlisted&display_name=Mona").json()
    assert db.collection(col.PLANT_IDENTITIES).count() == db.collection(col.SOCIAL_AUDIT_EVENTS).count() == 0
    assert before["member_avatar_url"].endswith(f"/attachments/{photo}/thumbnails/512")
    assert garden.call("POST", "p1", display_name="Mona").status_code == 201
    after = _preview(garden, "visibility=unlisted").json()
    assert before["profile"]["avatar_url"] and after["profile"]["avatar_url"]
    for answer in (before, after):
        answer["profile"].pop("avatar_url")  # belongs to one profile each
    assert before == after
    assert after["profile"]["display_name"] == "Mona"


def test_the_preview_before_saving_answers_like_the_others_for_plants_it_may_not_show(db) -> None:
    garden = _member(db, public=True)
    assert _preview(garden, "display_name=Greta", "c1").json()["hidden_because"] == "regulated_species"
    assert _preview(garden, "display_name=Mona", "b1").status_code == 404
    assert _preview(garden, "display_name=%20").status_code == 422
    assert _preview(garden, "display_name=" + "x" * 61).status_code == 422
    missing = _preview(garden, "visibility=unlisted")
    assert (missing.status_code, missing.json()["error_code"]) == (404, "identity.not_found")


# ── The one hint (PS-UX-014) ──────────────────────────────────────────


def _event(db, plant: str, kind: str, tenant: str = A) -> None:
    put(
        db,
        col.PLANT_EVENTS,
        tenant_key=tenant,
        plant_instance_key=plant,
        event_type=kind,
        occurred_at="2026-04-01T10:00:00+00:00",
        recorded_at="2026-04-01T10:00:00+00:00",
        origin="user",
        actor={"kind": "user", "user_key": "me", "label": ""},
        visibility="internal",
        source_ref={"collection": "watering_logs", "key": f"{plant}-{kind}"},
        payload={},
    )


def _due(garden: Garden, plant: str = "p1") -> bool:
    response = garden.call("GET", plant, "/nudge")
    assert response.status_code == 200, response.text
    return response.json()["is_due"]


def _with_photo(db, plant: str = "p1") -> None:
    db.collection(col.PLANT_INSTANCES).update({"_key": plant, "photo_refs": ["a1"]})


def _with_watering(db, plant: str = "p1") -> None:
    _event(db, plant, "watered")


@pytest.mark.parametrize("happened", [_with_photo, _with_watering], ids=["photo", "watering"])
def test_the_first_photo_or_watering_brings_the_hint_until_there_is_a_profile(db, happened) -> None:
    garden = _member(db, public=True)
    _event(db, "p1", "pruned")
    assert not _due(garden)
    happened(db)
    assert _due(garden)
    assert garden.call("POST", "p1").status_code == 201
    assert not _due(garden)


@pytest.mark.parametrize("plant", ["p1", "c1"])
def test_no_hint_while_nobody_else_could_see_the_profile(db, plant) -> None:
    """ "... and share it with friends" would promise what the next step refuses."""
    _with_photo(db, plant)
    assert not _due(_member(db, public=False), plant)
    assert _due(_member(db, public=True), plant) == (plant == "p1")


def test_no_hint_for_a_plant_the_operator_blocks(db) -> None:
    garden = _member(db, public=True)
    _with_photo(db)
    _leave_a_block(db, garden)
    assert not _due(garden)


def test_with_the_plant_goes_what_was_said_about_its_hint(db) -> None:
    for user in (PERSON, PERSON.model_copy(update={"key": "other"})):
        garden = _member(db, user=user)
        for plant in ("p1", "p2"):
            assert garden.call("POST", plant, "/nudge/dismiss").status_code == 204
    UserPreferenceService(db).update_preferences("bystander", {"high_contrast": True})
    assert ArangoPlantInstanceRepository(db).delete("p1")
    kept = {row["user_key"]: row.get("profile_nudges_dismissed", {}) for row in db.collection(col.USER_PREFERENCES)}
    assert {user: list(plants) for user, plants in kept.items()} == {"me": ["p2"], "other": ["p2"], "bystander": []}


def test_a_dismissed_hint_is_gone_for_this_person_and_this_plant_only(db) -> None:
    for plant in ("p1", "p2", "p3"):
        _with_photo(db, plant)
    me, other = _member(db, public=True), _member(db, public=True, user=PERSON.model_copy(update={"key": "other"}))
    assert me.call("POST", "p1", "/nudge/dismiss").status_code == 204
    assert me.call("POST", "p2", "/nudge/dismiss").status_code == 204
    again = _member(db, public=True)  # another device: nothing but the account is the same
    assert [_due(again, plant) for plant in ("p1", "p2", "p3")] == [False, False, True]
    assert [_due(other, plant) for plant in ("p1", "p2", "p3")] == [True, True, True]


def test_dismissing_keeps_the_other_settings(db) -> None:
    preferences = UserPreferenceService(db)
    preferences.update_preferences("me", {"experience_level": "expert"})
    _member(db, public=True).call("POST", "p1", "/nudge/dismiss")
    preferences.update_preferences("me", {"high_contrast": True})
    kept = preferences.get_preferences("me")
    assert (kept.experience_level, kept.high_contrast, list(kept.profile_nudges_dismissed)) == ("expert", True, ["p1"])


def test_no_hint_for_a_plant_that_left_or_of_another_garden(db) -> None:
    _with_photo(db)
    garden, stranger = _member(db, public=True), _member(db, B, public=True)
    assert stranger.call("GET", "p1", "/nudge").status_code == 404
    assert stranger.call("POST", "p1", "/nudge/dismiss").status_code == 404
    assert db.collection(col.USER_PREFERENCES).count() == 0
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "removed_on": "2026-11-01"})
    assert not _due(garden)


def test_only_who_may_create_a_profile_dismisses_the_hint(db) -> None:
    for role, answer in ((TenantRole.VIEWER, 403), (TenantRole.GROWER, 204)):
        assert _member(db, role=role).call("POST", "p1", "/nudge/dismiss").status_code == answer


def test_a_key_of_one_garden_changes_nothing_at_the_account(db) -> None:
    scoped = _member(db, public=True, user=PERSON.with_api_key_tenant_scope(A))
    assert scoped.call("POST", "p1", "/nudge/dismiss").status_code == 403
    assert db.collection(col.USER_PREFERENCES).count() == 0


# ── The tone (PS-AI-001) ──────────────────────────────────────────────


def test_the_tone_is_kept_and_has_a_default(db) -> None:
    garden = _member(db)
    assert garden.call("POST", "p1").json()["personality_preset"] == "friendly"
    assert garden.call("PATCH", "p1", personality_preset="minimalist").status_code == 200
    assert garden.call("GET", "p1").json()["personality_preset"] == "minimalist"
    assert garden.call("PATCH", "p1", personality_preset=None).status_code == 422
    assert garden.call("PATCH", "p1", personality_preset="humorous").status_code == 422
    db.collection(col.PLANT_IDENTITIES).update_match({}, {"personality_preset": None}, keep_none=False)
    assert garden.call("GET", "p1").json()["personality_preset"] == "friendly", "a profile from before"
