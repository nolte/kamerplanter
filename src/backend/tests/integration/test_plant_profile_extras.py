"""REQ-055 F-45 — looks at a profile, a year in numbers, then and now, and a photo that goes to the profile."""

from __future__ import annotations

import io
import json
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import anyio
import httpx
import pytest
from PIL import Image
from structlog.testing import capture_logs

from app.api.v1.auth.router import limiter
from app.api.v1.plant_instances.photo_router import router as photo_router
from app.common.dependencies import (
    bind_plant_event_recorder,
    get_attachment_service,
    get_plant_photo_service,
)
from app.common.enums import TenantRole
from app.common.request_context import bind_actor, clear_request, start_request
from app.common.source_changes import source_changes_suspended
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.public_profile_switch_repository import SWITCH_KEY
from app.domain.engines.tenant_export_engine import TenantExportEngine
from app.domain.services.plant_profile_event_service import PlantProfileEventService
from app.main import app
from app.observability.metrics import REGISTRY
from app.tasks import retention_tasks
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_http import Garden
from tests.support.plant_identity_pictures import Pictures
from tests.support.plant_identity_public import DATA, PAGE, visitor
from tests.support.plant_identity_world import PERIOD, A, B, lay_out, profile_of, put
from tests.support.seed_boot import create_database

pytestmark = pytest.mark.usefixtures("arango_db")

TODAY = datetime.now(UTC).date()
LAST_YEAR = TODAY.year - 1


@pytest.fixture(scope="module")
def database():
    name = run_database_name("plant_profile_extras")
    system, db = create_database(name)
    bind_plant_event_recorder(db)
    yield db
    system.delete_database(name)


@pytest.fixture
def db(database, monkeypatch) -> Iterator[Any]:
    limiter.reset()
    monkeypatch.setattr(limiter, "enabled", False)
    with source_changes_suspended():
        lay_out(database)
        for name in (col.ATTACHMENTS, col.PLANT_DIARY_ENTRIES, col.SITES, col.LOCATIONS, col.SLOTS):
            database.collection(name).truncate()
    put(database, col.USERS, _key="me", display_name="Lena", email="me@example.org", is_active=True)
    put(database, col.MEMBERSHIPS, _key="m_me", tenant_key=A, user_key="me", role="grower", is_active=True)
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


def _share(garden: Garden, plant: str = "p1", level: str = "public", slug: str = "mona", **fields: Any) -> None:
    created = garden.call("POST", plant, public_slug=slug, display_name="Mona", **fields)
    assert created.status_code == 201, created.text
    changed = garden.call("PUT", plant, "/visibility", visibility=level)
    assert changed.status_code == 200, changed.text


def _stored(db, plant: str = "p1", **fields: Any) -> None:
    db.collection(col.PLANT_IDENTITIES).update(
        {"_key": profile_of(db, plant)["_key"], **fields}, keep_none=False, merge=False
    )


def _event(db, key: str, kind: str = "watered", at: str = f"{LAST_YEAR}-05-04T09:30:00Z", **fields: Any) -> str:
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


def _shown_photo(db, pictures: Pictures, day: str, *, shown: bool = True) -> str:
    """A photo of the plant with its event, released by hand or not."""
    with source_changes_suspended():
        photo = pictures.of_plant()
    _event(
        db,
        f"e_{photo}",
        "photo_added",
        f"{day}T10:00:00Z",
        source_ref={"collection": col.ATTACHMENTS, "key": photo, "changed_at": None},
        attachment_ids=[photo],
        visibility="public" if shown else "internal",
        visibility_set_by_hand=True,
    )
    return photo


def _views(garden: Garden, plant: str = "p1") -> dict[str, Any]:
    answer = garden.call("GET", plant, "/views")
    assert answer.status_code == 200, answer.text
    return answer.json()


# ── acceptance-2: how often it was seen ───────────────────────────────


@pytest.mark.parametrize("level", ["public", "unlisted"])
def test_each_look_at_the_profile_is_counted_on_its_day(db, garden, level) -> None:
    _share(garden, level=level)
    assert _views(garden) == {"total": 0, "days": []}
    secret = f"~{profile_of(db, 'p1')['unlisted_access_token']}" if level == "unlisted" else ""
    client = visitor(db)
    first = client.get(f"{DATA}mona{secret}")
    assert client.get(f"{DATA}mona{secret}").status_code == 200
    again = client.get(f"{DATA}mona{secret}", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304  # somebody looked again and had the page already
    assert _views(garden) == {"total": 3, "days": [{"day": TODAY.isoformat(), "count": 3}]}


def test_what_is_no_look_at_the_profile_is_not_counted(db, garden) -> None:
    _share(garden)
    _share(garden, "p2", "internal", "inside")
    _share(garden, "p3", "unlisted", "secret")
    assert garden.call("PUT", "p1", "/slug", public_slug="mona-neu", old_slug_mode="redirect").status_code == 200
    client = visitor(db)
    assert client.head(f"{DATA}mona-neu").status_code == 200
    assert client.get(f"{PAGE}mona-neu").status_code == 200
    assert client.get(f"{DATA}mona-neu/events").status_code == 200
    assert client.get(f"{DATA}mona").status_code == 301
    assert client.get("/api/v1/public/media/nonsense").status_code == 404
    for address in ("inside", "secret", "secret~wrong", "nobody"):
        assert client.get(f"{DATA}{address}").status_code == 404
    assert [_views(garden, plant)["total"] for plant in ("p1", "p2", "p3")] == [0, 0, 0]


@pytest.mark.parametrize("status", ["paused", "archived"])
def test_a_profile_that_rests_is_shown_and_not_counted(db, garden, status) -> None:
    _share(garden)
    visitor(db).get(f"{DATA}mona")
    assert garden.call("POST", "p1", "/status", status=status).status_code == 200
    assert visitor(db).get(f"{DATA}mona").status_code == 200
    assert _views(garden)["total"] == 1


def test_a_look_that_ends_after_the_profile_was_paused_is_not_counted(db, garden) -> None:
    _share(garden)
    key = profile_of(db, "p1")["_key"]
    garden.call("POST", "p1", "/status", status="paused")
    ArangoPlantIdentityRepository(db).count_view(key, tenant_key=A, day=TODAY)
    assert _views(garden)["total"] == 0


def test_looks_at_the_same_moment_are_all_counted_and_change_nothing_else(db, garden) -> None:
    """Also while somebody changes the profile: nobody gets a conflict because it is being looked at."""
    _share(garden)
    repo, key = ArangoPlantIdentityRepository(db), profile_of(db, "p1")["_key"]
    before = {name: value for name, value in profile_of(db, "p1").items() if name not in ("_rev", "view_counter")}

    def look(_: int) -> None:
        repo.count_view(key, tenant_key=A, day=TODAY)

    def rename(number: int) -> int:
        return garden.call("PATCH", "p1", bio=f"Nummer {number}").status_code

    with ThreadPoolExecutor(8) as pool:
        looks = [pool.submit(look, number) for number in range(40)]
        answers = [pool.submit(rename, number) for number in range(8)]
        for done in looks:
            done.result()
        assert {answer.result() for answer in answers} == {200}
    assert _views(garden)["total"] == 40
    after = profile_of(db, "p1")
    changed = {name for name, value in before.items() if after[name] != value}
    assert changed <= {"bio", "updated_at"}


def test_a_plant_leaves_the_garden_while_its_profile_is_being_looked_at(db, garden) -> None:
    """The write that archives the profile belongs to another action, which must not fail for a look."""
    _share(garden)
    repo, key = ArangoPlantIdentityRepository(db), profile_of(db, "p1")["_key"]
    plants = ArangoPlantInstanceRepository(db)
    with ThreadPoolExecutor(6) as pool:
        looks = [pool.submit(repo.count_view, key, tenant_key=A, day=TODAY) for _ in range(30)]
        plant = plants.get_or_raise("p1")
        plants.update("p1", plant.model_copy(update={"removed_on": TODAY}))
        for done in looks:
            done.result()
    assert profile_of(db, "p1")["status"] == "archived"


def test_a_count_that_fails_costs_the_visitor_nothing(db, garden, monkeypatch) -> None:
    _share(garden)

    def refused(*_: Any, **__: Any) -> None:
        raise ConnectionError("the database is gone: 10.0.0.1")

    monkeypatch.setattr(ArangoPlantIdentityRepository, "count_view", refused)
    uncounted = REGISTRY.get_sample_value("kp_social_views_uncounted_total") or 0
    with capture_logs() as lines:
        assert visitor(db).get(f"{DATA}mona").status_code == 200
    assert lines == []
    assert REGISTRY.get_sample_value("kp_social_views_uncounted_total") == uncounted + 1
    assert _views(garden)["total"] == 0


def test_looks_that_wait_for_their_turn_hold_up_no_other_request(db, garden, monkeypatch) -> None:
    """Counting waits for a lock; the threads that answer requests are not what it waits on."""
    _share(garden)
    client, turn = visitor(db), threading.Event()
    monkeypatch.setattr(ArangoPlantIdentityRepository, "count_view", lambda *_, **__: turn.wait(60))

    answered = 0

    async def counting(scope: Any, receive: Any, send: Any) -> None:
        async def sent(message: Any) -> None:
            nonlocal answered
            await send(message)
            answered += message["type"] == "http.response.start"

        await client.app(scope, receive, sent)

    async def ask() -> int:
        transport = httpx.ASGITransport(app=counting)
        async with (
            httpx.AsyncClient(transport=transport, base_url="http://testserver") as visitors,
            anyio.create_task_group() as looks,
        ):
            try:
                threads = int(anyio.to_thread.current_default_thread_limiter().total_tokens)
                for _ in range(threads):
                    looks.start_soon(visitors.get, f"{DATA}mona")
                with anyio.fail_after(30):
                    while answered < threads:
                        await anyio.sleep(0.05)
                await anyio.sleep(0.5)  # every look is answered and waits to be counted
                with anyio.fail_after(10):
                    return (await visitors.get(f"{DATA}mona/events")).status_code
            finally:
                turn.set()

    assert anyio.run(ask) == 200


def test_nothing_about_the_sender_is_stored_or_logged(db, garden) -> None:
    _share(garden)
    sender = {"User-Agent": "Secret-Browser/1", "X-Forwarded-For": "203.0.113.9", "Cookie": "who=me"}
    before = {row["name"]: row for row in db.collections() if not row["system"]}
    sizes = {name: db.collection(name).count() for name in before}
    with capture_logs() as lines:
        answer = visitor(db).get(f"{DATA}mona", headers={**sender, "Referer": "https://where.example/"})
    assert answer.status_code == 200
    assert "set-cookie" not in answer.headers
    assert lines == []
    assert {name: db.collection(name).count() for name in before} == sizes
    stored = profile_of(db, "p1")
    assert stored["view_counter"] == {"before": 0, "days": {TODAY.isoformat(): 1}}
    for trace in ("Secret-Browser", "203.0.113", "who=me", "where.example"):
        assert trace not in json.dumps(stored)


@pytest.mark.parametrize(("role", "status"), [("viewer", 403), ("grower", 200), ("lead", 200)])
def test_only_who_may_change_the_profile_reads_the_number(db, garden, role, status) -> None:
    _share(garden)
    member = Garden(db, role=TenantRole(role), public=True)
    assert member.call("GET", "p1", "/views").status_code == status


def test_the_number_of_another_garden_or_of_no_profile_is_not_there(db, garden) -> None:
    _share(garden)
    assert garden.call("GET", "p2", "/views").json()["error_code"] == "identity.not_found"
    assert Garden(db, B, public=True).call("GET", "p1", "/views").status_code == 404


def test_the_number_is_in_no_other_answer(db, garden) -> None:
    _share(garden)
    visitor(db).get(f"{DATA}mona")
    _stored(db, view_counter={"before": 4711, "days": {TODAY.isoformat(): 815}})
    visitor_answers = [visitor(db).get(url).text for url in (f"{DATA}mona", f"{DATA}mona/events", f"{PAGE}mona")]
    member = Garden(db, role=TenantRole("viewer"), public=True)
    answers = [
        member.call("GET", "p1", part).text for part in ("", "/preview?visibility=public", "/policy", "/year-review")
    ]
    for answer in [*visitor_answers, *answers, member.list().text]:
        for told in ("view_counter", "view_count", "4711", "815", "5526"):
            assert told not in answer
    assert "view_counter" in TenantExportEngine.REDACTED_FIELDS["plant_identities"]


def test_old_days_become_one_sum(db, garden, monkeypatch) -> None:
    _share(garden)
    _share(garden, "p2", slug="other")
    monkeypatch.setattr(settings, "retention_profile_view_days", 30)
    monkeypatch.setattr("app.common.dependencies.get_db", lambda: db)
    days = {(TODAY - timedelta(days=age)).isoformat(): age + 1 for age in (0, 29, 30, 31, 400)}
    _stored(db, view_counter={"before": 5, "days": days})
    _stored(db, "p2", view_counter={"before": 1, "days": {TODAY.isoformat(): 2}})
    before = profile_of(db, "p1")
    assert retention_tasks.fold_profile_views.run() == 1
    kept = {day: count for day, count in days.items() if count in (1, 30)}
    after = profile_of(db, "p1")
    assert after["view_counter"] == {"before": 5 + 31 + 32 + 401, "days": kept}
    assert after["updated_at"] == before["updated_at"]
    assert _views(garden)["total"] == 5 + sum(days.values())
    assert [entry["day"] for entry in _views(garden)["days"]] == sorted(kept)
    assert profile_of(db, "p2")["view_counter"] == {"before": 1, "days": {TODAY.isoformat(): 2}}
    assert retention_tasks.fold_profile_views.run() == 0


def test_the_number_goes_with_the_profile(db, garden) -> None:
    _share(garden)
    visitor(db).get(f"{DATA}mona")
    key = profile_of(db, "p1")["_key"]
    assert garden.call("PATCH", "p1", bio="Neu").status_code == 200
    assert _views(garden)["total"] == 1  # a change of the profile keeps it
    assert garden.call("DELETE", "p1", confirm_slug="mona").status_code == 204
    assert "view_counter" not in db.collection(col.PLANT_IDENTITIES).get(key)
    _share(garden, slug="mona-zwei")
    assert _views(garden)["total"] == 0


# ── acceptance-3: a year in numbers ───────────────────────────────────


def _a_year(db, year: int = LAST_YEAR) -> None:
    for number in range(3):
        _event(db, f"w{year}{number}", at=f"{year}-0{number + 1}-04T09:30:00Z")
    _event(db, f"l{year}", "new_leaf", f"{year}-06-01T00:00:00Z", payload={"leaf_count": 9})
    _event(db, f"p{year}", "photo_added", f"{year}-06-01T10:00:00Z")
    _event(db, f"x{year}", "problem_noted", f"{year}-06-01T10:00:00Z")
    _event(db, f"d{year}", at=f"{year}-06-02T10:00:00Z", source_deleted_at=f"{year}-06-03T00:00:00Z")


COUNTED = {"year": LAST_YEAR, "watering_count": 3, "new_leaf_count": 1, "photo_count": 1}


def test_a_year_is_told_in_three_numbers(db, garden) -> None:
    _a_year(db)
    _event(db, "foreign", tenant_key=B)
    _event(db, "of_p2", plant_instance_key="p2")
    _share(garden, level="internal")
    viewer = Garden(db, role=TenantRole("viewer"), public=True)
    answer = viewer.call("GET", "p1", f"/year-review?year={LAST_YEAR}")
    assert answer.status_code == 200, answer.text
    assert answer.json() == {"year": LAST_YEAR, "is_running": False, "public_year": LAST_YEAR, "review": COUNTED}


def test_a_watering_a_weekly_review_has_retold_still_counts(db, garden) -> None:
    """REQ-055 §12.5: the single events keep their kind, and the review is a ``digest``, which no year is told by."""
    _share(garden)
    _event(db, "single", aggregated_into="week")
    _event(db, "week", "digest", payload={"counts": {"watered": 1}})
    review = garden.call("GET", "p1", f"/year-review?year={LAST_YEAR}").json()["review"]
    assert review == {"year": LAST_YEAR, "watering_count": 1, "new_leaf_count": 0, "photo_count": 0}


def test_a_year_without_events_has_no_card(db, garden) -> None:
    _a_year(db)
    _share(garden, show_year_review=True)
    _event(db, "trouble", "problem_noted", f"{LAST_YEAR - 1}-06-01T10:00:00Z")
    assert garden.call("GET", "p1", "/year-review").json() == {
        "year": TODAY.year,
        "is_running": True,
        "public_year": LAST_YEAR,
        "review": None,
    }
    assert garden.call("GET", "p1", f"/year-review?year={LAST_YEAR - 1}").json()["review"] is None
    for name in ("p1", "p2"):
        assert garden.call("GET", "b1", "/year-review").status_code == 404, name
    assert garden.call("GET", "p2", "/year-review").json()["error_code"] == "identity.not_found"
    assert garden.call("GET", "p1", "/year-review?year=12").status_code == 422


def test_the_public_page_has_the_last_whole_year_only_when_asked_for(db, garden) -> None:
    """Of a running year a stranger could ask each hour, and see each watering."""
    _a_year(db)
    _event(db, "now", at=datetime.now(UTC).isoformat())
    _share(garden)
    shown = visitor(db).get(f"{DATA}mona").json()
    assert not {"year_review", "before_after"} & shown.keys()
    assert garden.call("PATCH", "p1", show_year_review=True).status_code == 200
    shown = visitor(db).get(f"{DATA}mona")
    assert shown.json()["year_review"] == COUNTED
    assert "before_after" not in shown.json()
    _event(db, "now2", at=datetime.now(UTC).isoformat())
    assert visitor(db).get(f"{DATA}mona").content == shown.content


def test_the_year_is_that_of_the_garden(db, garden) -> None:
    put(db, col.SITES, _key="s1", tenant_key=A, name="Dach", timezone="Europe/Berlin")
    put(db, col.LOCATIONS, _key="l1", site_key="s1", name="Beet")
    with source_changes_suspended():
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "location_key": "l1"})
    _share(garden)
    _event(db, "late", at=f"{LAST_YEAR - 1}-12-31T23:30:00Z")  # half past midnight in Berlin
    _event(db, "day_only", at=f"{LAST_YEAR}-01-01T00:00:00Z")
    _event(db, "next", at=f"{LAST_YEAR}-12-31T23:30:00Z")
    review = garden.call("GET", "p1", f"/year-review?year={LAST_YEAR}").json()["review"]
    assert review["watering_count"] == 2


# ── acceptance-4: then and now ────────────────────────────────────────


def test_then_and_now_are_the_outermost_photos_the_profile_shows(db, garden, pictures) -> None:
    _shown_photo(db, pictures, "2025-01-01", shown=False)
    first = _shown_photo(db, pictures, "2025-02-01")
    _shown_photo(db, pictures, "2025-06-01")
    last = _shown_photo(db, pictures, "2026-03-01")
    _shown_photo(db, pictures, "2026-09-01", shown=False)
    _share(garden)
    viewer = Garden(db, role=TenantRole("viewer"), public=True)
    answer = viewer.call("GET", "p1", "/before-after")
    assert answer.status_code == 200, answer.text
    inside = answer.json()["pair"]
    assert [inside[side]["occurred_on"] for side in ("before", "after")] == ["2025-02-01", "2026-03-01"]
    assert [inside[side]["member_photo_url"] for side in ("before", "after")] == [
        f"/api/v1/t/{A}/attachments/{photo}/thumbnails/512" for photo in (first, last)
    ]
    assert inside["before"]["alt_text"] == "Foto von Mona, Fensterblatt"
    assert "before_after" not in visitor(db).get(f"{DATA}mona").json()
    assert garden.call("PATCH", "p1", show_before_after=True).status_code == 200
    pair = visitor(db).get(f"{DATA}mona").json()["before_after"]
    listed = {item["occurred_on"]: item["photos"][0] for item in visitor(db).get(f"{DATA}mona/events").json()["items"]}
    assert pair == {
        "before": {"occurred_on": "2025-02-01", **listed["2025-02-01"]},
        "after": {"occurred_on": "2026-03-01", **listed["2026-03-01"]},
    }
    assert pictures.visitor().get(pair["before"]["url"]).status_code == 200
    for photo in (first, last):
        assert photo not in json.dumps(pair)


def test_an_event_with_several_photos_gives_its_outermost(db, garden, pictures) -> None:
    """PS-UX-018: the first photo of the oldest event, the last of the newest."""
    with source_changes_suspended():
        old, new = ([pictures.of_plant() for _ in range(3)] for _ in range(2))
    for key, day, photos in (("old", "2025-02-01", old), ("new", "2026-03-01", new)):
        _event(
            db,
            key,
            "new_leaf",
            f"{day}T10:00:00Z",
            attachment_ids=photos,
            visibility="public",
            visibility_set_by_hand=True,
        )
    _share(garden, show_before_after=True)
    pair = garden.call("GET", "p1", "/before-after").json()["pair"]
    assert [pair[side]["member_photo_url"].split("/")[-3] for side in ("before", "after")] == [old[0], new[-1]]
    shown = visitor(db).get(f"{DATA}mona").json()["before_after"]
    listed = {item["occurred_on"]: item["photos"] for item in visitor(db).get(f"{DATA}mona/events").json()["items"]}
    assert shown["before"]["url"] == listed["2025-02-01"][0]["url"]
    assert shown["after"]["url"] == listed["2026-03-01"][-1]["url"]


@pytest.mark.parametrize("days", [[], ["2025-02-01"], ["2025-02-01", "2025-02-01"]])
def test_without_two_photos_of_two_days_there_is_no_pair(db, garden, pictures, days) -> None:
    """Which of two photos of one day came first is told nowhere (PS-PRI-003)."""
    for day in days:
        _shown_photo(db, pictures, day)
    _shown_photo(db, pictures, "2026-02-01", shown=False)
    _share(garden, show_before_after=True)
    assert garden.call("GET", "p1", "/before-after").json() == {"pair": None}
    assert "before_after" not in visitor(db).get(f"{DATA}mona").json()


def test_a_photo_the_page_cannot_show_is_in_no_pair(db, garden, pictures) -> None:
    gone = _shown_photo(db, pictures, "2025-01-01")
    _shown_photo(db, pictures, "2025-02-01")
    _shown_photo(db, pictures, "2026-02-01")
    with source_changes_suspended():
        refs = db.collection(col.PLANT_INSTANCES).get("p1")["photo_refs"]
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "photo_refs": [key for key in refs if key != gone]})
    _share(garden, show_before_after=True)
    assert visitor(db).get(f"{DATA}mona").json()["before_after"]["before"]["occurred_on"] == "2025-02-01"


def test_a_profile_only_the_garden_sees_shows_no_photo_and_has_no_pair(db, garden, pictures) -> None:
    for day in ("2025-02-01", "2026-02-01"):
        _shown_photo(db, pictures, day)
    _share(garden, level="internal")
    assert garden.call("GET", "p1", "/before-after").json() == {"pair": None}


@pytest.mark.parametrize("status", ["paused", "archived", "suspended"])
def test_a_profile_that_rests_has_neither_card_nor_pair(db, garden, pictures, status) -> None:
    for day in ("2025-02-01", "2026-02-01"):
        _shown_photo(db, pictures, day)
    _a_year(db)
    _share(garden, show_before_after=True, show_year_review=True)
    assert {"year_review", "before_after"} <= visitor(db).get(f"{DATA}mona").json().keys()
    _stored(db, status=status)
    shown = visitor(db).get(f"{DATA}mona")
    assert shown.status_code == (404 if status == "suspended" else 200)
    assert not {"year_review", "before_after"} & shown.json().keys()
    assert garden.call("GET", "p1", "/before-after").json() == {"pair": None}
    assert garden.call("GET", "p1", f"/year-review?year={LAST_YEAR}").json()["review"] is None


def test_an_extra_that_fails_costs_the_visitor_the_extra_only(db, garden, monkeypatch) -> None:
    _a_year(db)
    _share(garden, show_year_review=True)

    def refused(*_: Any, **__: Any) -> None:
        raise ConnectionError("gone")

    monkeypatch.setattr(PlantProfileEventService, "extras", refused)
    shown = visitor(db).get(f"{DATA}mona")
    assert shown.status_code == 200
    assert "year_review" not in shown.json()


# ── acceptance-1: a photo goes to the profile ─────────────────────────


def _upload(garden: Garden, db, pictures: Pictures, number: int = 0):
    """Over the one route for photos of a plant, by the signed-in person."""
    http = garden._http.app
    if not any(getattr(route, "tags", None) == ["plant-photos"] for route in http.routes):
        http.include_router(photo_router, prefix="/api/v1/t/{tenant_slug}")
    garden.overrides[get_attachment_service] = lambda: pictures.attachments
    garden.overrides[get_plant_photo_service] = lambda: pictures.gallery
    data = io.BytesIO()
    Image.new("RGB", (400, 300 + number), (40, 120, 60)).save(data, "JPEG")
    start_request("5f0c2e8a-1d4b-4c55-9a39-2b8e7f1c0d42")
    bind_actor("me", is_signed_in=True)
    try:
        return garden._http.post(
            "/api/v1/t/a/plant-instances/p1/photos", files={"file": ("a.jpg", data.getvalue(), "image/jpeg")}
        )
    finally:
        clear_request()


def test_an_uploaded_photo_says_that_it_is_on_the_profile(db, garden, pictures) -> None:
    _share(garden)
    assert garden.call("GET", "p1", "/preview").json()["photo_alt_text"] == "Foto von Mona, Fensterblatt"
    answer = _upload(garden, db, pictures)
    assert answer.status_code == 201, answer.text
    (listed,) = visitor(db).get(f"{DATA}mona/events").json()["items"]
    assert (listed["event_type"], listed["photos"][0]["alt_text"]) == ("photo_added", "Foto von Mona, Fensterblatt")
    (event,) = db.collection(col.PLANT_EVENTS).all()
    assert answer.json()["profile_event"] == {
        "event_key": event["_key"],
        "visibility": "public",
        "effective_visibility": "public",
        "hidden_because": None,
    }


def test_an_uploaded_photo_says_why_it_is_not_on_the_profile(db, garden, pictures) -> None:
    without = _upload(garden, db, pictures).json()["profile_event"]
    assert (without["effective_visibility"], without["hidden_because"]) == ("internal", None)
    _share(garden)
    revision = garden.call("GET", "p1", "/policy").json()["revision"]
    changed = garden.call("PUT", "p1", "/policy", rules={}, show_own_actions_immediately=False, base_revision=revision)
    assert changed.status_code == 200, changed.text
    by_rule = _upload(garden, db, pictures, 1).json()["profile_event"]
    assert (by_rule["visibility"], by_rule["effective_visibility"]) == ("internal", "internal")
    released = garden.event("PATCH", "p1", by_rule["event_key"], visibility="public")
    assert released.json()["effective_visibility"] == "public"
    reset = garden.call("POST", "p1", "/policy/reset", base_revision=changed.json()["revision"])
    assert reset.status_code == 200, reset.text
    garden.call("POST", "p1", "/status", status="paused")
    assert _upload(garden, db, pictures, 2).json()["profile_event"]["effective_visibility"] == "internal"


def test_a_stored_photo_is_answered_also_when_its_event_cannot_be_read(db, garden, pictures, monkeypatch) -> None:
    _share(garden)
    monkeypatch.setattr(
        "app.data_access.arango.plant_event_repository.ArangoPlantEventRepository.get_event_of_photo",
        lambda *_, **__: (_ for _ in ()).throw(ConnectionError("gone")),
    )
    answer = _upload(garden, db, pictures)
    assert answer.status_code == 201
    assert answer.json()["profile_event"] is None
