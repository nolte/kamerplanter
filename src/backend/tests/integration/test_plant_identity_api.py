"""REQ-055 §23.1, F-39 — the routes of a plant's profile over the real service and a real ArangoDB."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event
from time import sleep
from typing import Any

import pytest

from app.api.v1.auth.router import limiter
from app.common import dependencies
from app.common.enums import (
    IdentityStatus,
    IdentityVisibility,
    OldSlugMode,
    ProfileReleaseReason,
    SecurityAuditAction,
    TenantRole,
)
from app.common.exceptions import (
    IdentityExistsError,
    IdentitySlugTakenError,
    KamerplanterError,
    PlantIdentityLimitReachedError,
    WriteConflictError,
)
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango import plant_identity_repository
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.domain.engines.password_engine import PasswordEngine
from app.domain.engines.plant_identity_engine import PlantIdentityEngine
from app.domain.services.security_audit_service import SecurityAuditService
from app.domain.services.step_up_service import StepUpVerifier
from app.tasks.retention_tasks import purge_plant_identity_addresses, purge_social_audit_events
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_http import PASSWORD, PERSON, Garden
from tests.support.plant_identity_world import ME, A, B, audit, lay_out, plant_row, profile_of, put, service_over
from tests.support.seed_boot import create_database

pytestmark = pytest.mark.usefixtures("arango_db")

LEAD, GROWER, VIEWER = TenantRole.LEAD, TenantRole.GROWER, TenantRole.VIEWER


@pytest.fixture(scope="module")
def database():
    name = run_database_name("plant_identity_api")
    system, db = create_database(name)
    yield db
    system.delete_database(name)


@pytest.fixture
def db(database):
    limiter.reset()
    lay_out(database)
    yield database
    limiter.reset()


def _error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error_code"]


# ── acceptance-1 ──────────────────────────────────────────────────────


def test_a_profile_starts_active_internal_and_named_after_its_plant(db) -> None:
    garden = Garden(db, role=GROWER)
    assert _error(garden.call("GET", "p1")) == (404, "identity.not_found")
    created = garden.call("POST", "p1")
    assert created.status_code == 201
    body = created.json()
    expected = {
        "display_name": "Fensterblatt",
        "public_slug": "fensterblatt",
        "since_date": "2026-03-01",
        "since_precision": "month",
        "status": "active",
        "visibility": "internal",
        "effective_visibility": "internal",
        "visibility_restriction": "public_profiles_disabled",
        "location_disclosure": "none",
        "language": "de",
    }
    assert {name: body[name] for name in expected} == expected
    assert not body.keys() & {"created_by", "unlisted_access_token", "tenant_key", "held_slugs", "publication_epoch"}
    assert garden.call("GET", "p1").json() == body
    assert garden.opened == [("p1", A)]


def test_the_name_of_the_plant_comes_before_the_one_of_its_species(db) -> None:
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "plant_name": " Mona "})
    body = Garden(db).call("POST", "p1").json()
    assert (body["display_name"], body["public_slug"]) == ("Mona", "mona-fensterblatt")


@pytest.mark.parametrize(
    ("locale", "language"),
    [
        ("de_DE", "de-DE"),
        ("DE", "de"),
        ("en-GB", "en-GB"),
        (" en ", "en"),
        ("german", "de"),
        ("", "de"),
        ("e", "de"),
        ("zh_Hant_TW", "zh-Hant-TW"),
        ("en-" + "x" * 50, "de"),
    ],
)
def test_the_language_of_an_account_is_free_text_and_never_an_error(db, locale, language) -> None:
    garden = Garden(db, user=PERSON.model_copy(update={"locale": locale}))
    created = garden.call("POST", "p1")
    assert (created.status_code, created.json()["language"]) == (201, language)
    assert garden.suggest(display_name="Mona").status_code == 200


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Mona\u202eanoM", "Mona anoM"),
        ("Mona\nLisa", "Mona Lisa"),
        ("\u200e", "Fensterblatt"),
        ("\u200b", "Fensterblatt"),
        ("x" * 90, "x" * 60),
    ],
)
def test_the_name_of_a_plant_is_free_text_and_never_an_error(db, name, expected) -> None:
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "plant_name": name})
    created = Garden(db).call("POST", "p1")
    assert (created.status_code, created.json()["display_name"]) == (201, expected)


def test_a_second_profile_for_the_same_plant_is_refused(db) -> None:
    garden = Garden(db)
    garden.call("POST", "p1")
    assert _error(garden.call("POST", "p1")) == (409, "identity.already_exists")


def test_a_plant_that_left_gets_no_profile(db) -> None:
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "removed_on": "2026-05-01"})
    assert _error(Garden(db).call("POST", "p1")) == (422, "identity.plant_removed")


def test_patch_writes_what_was_sent_empties_on_null_and_keeps_the_rest(db) -> None:
    garden = Garden(db)
    garden.call("POST", "p1", bio="Hallo", ambience_text="Ostfenster", links=[{"label": "x", "url": "https://x.org"}])
    body = garden.call("PATCH", "p1", bio=None, show_cultivar=False, display_name="Mona").json()
    assert body["bio"] is None
    assert body["ambience_text"] == "Ostfenster"
    assert body["links"] == [{"label": "x", "url": "https://x.org"}]
    assert (body["display_name"], body["show_cultivar"]) == ("Mona", False)
    assert body["public_slug"] == "fensterblatt"
    assert "bio" not in profile_of(db, "p1")
    assert audit(db)[-1]["details"] == {"fields": ["bio", "display_name", "show_cultivar"]}


@pytest.mark.parametrize(
    "body",
    [
        {"avatar_attachment_id": 1},
        {"header_attachment_id": "a" * 255},
        {"unknown": 1},
        {"display_name": None},
        {"display_name": "   "},
        {"language": None},
        {"links": None},
        {"public_slug": "other"},
        {"visibility": "public"},
        {"status": "suspended"},
        {"links": [{"label": "x", "url": "http://x.org"}]},
        {"links": [{"label": "x", "url": "javascript:alert(1)"}]},
        {"links": [{"label": "x", "url": "https://x.org"}] * 5},
        {"bio": "x" * 501},
    ],
    ids=str,
)
def test_patch_refuses_what_it_cannot_store(db, body) -> None:
    garden = Garden(db)
    garden.call("POST", "p1")
    before = profile_of(db, "p1")
    assert garden.call("PATCH", "p1", **body).status_code == 422
    assert profile_of(db, "p1") == before


@pytest.mark.parametrize("field", ["visibility", "status", "created_by"])
@pytest.mark.parametrize("value", [None, "public"])
def test_creating_refuses_what_only_another_step_may_set(db, field, value) -> None:
    assert Garden(db).call("POST", "p1", **{field: value}).status_code == 422
    assert profile_of(db, "p1") is None


# ── acceptance-2: the address ─────────────────────────────────────────


@pytest.mark.parametrize(
    ("slug", "code"),
    [
        ("ab", "identity.slug_invalid"),
        ("a" * 41, "identity.slug_invalid"),
        ("Mona", "identity.slug_invalid"),
        ("-mona", "identity.slug_invalid"),
        ("mona_1", "identity.slug_invalid"),
        ("mona\n", "identity.slug_invalid"),
        ("admin", "identity.slug_reserved"),
        ("post-harvest", "identity.slug_reserved"),
    ],
)
def test_an_address_that_cannot_be_one(db, slug, code) -> None:
    garden = Garden(db)
    assert _error(garden.call("POST", "p1", public_slug=slug)) == (422, code)
    garden.call("POST", "p1")
    assert _error(garden.call("PUT", "p1", "/slug", public_slug=slug)) == (422, code)


def _holders(db) -> dict[str, str]:
    """An address for each way somebody can hold one, all in the other garden."""
    for key in ("internal", "shown", "gone", "moved", "blocked"):
        put(db, col.PLANT_INSTANCES, **plant_row(f"b-{key}", B))
    other = service_over(db, public=True)
    for key in ("internal", "shown", "gone", "moved", "blocked"):
        other.create(f"b-{key}", {"public_slug": f"held-{key}"}, tenant_key=B, actor=ME)
    other.set_visibility("b-shown", IdentityVisibility.PUBLIC, allow_indexing=True, tenant_key=B, actor=ME)
    other.change_slug("b-moved", "new-one", old_slug_mode=OldSlugMode.REDIRECT, tenant_key=B, actor=ME)
    other.change_slug("b-blocked", "new-two", old_slug_mode=OldSlugMode.INVALIDATE, tenant_key=B, actor=ME)
    other.delete(
        "b-gone",
        confirm_slug="held-gone",
        tenant_key=B,
        requester=ME,
        current_password=None,
        step_up_code=None,
        step_up_token=None,
        authenticated_with_api_key=False,
        client_ip=None,
    )
    return {key: f"held-{key}" for key in ("internal", "shown", "gone", "moved", "blocked")}


@pytest.mark.parametrize("act", ["create", "change"])
def test_a_taken_address_answers_alike_whoever_holds_it(db, act) -> None:
    held = _holders(db)
    garden = Garden(db)
    if act == "change":
        garden.call("POST", "p1", display_name="Mona")
    answers = set()
    for slug in held.values():
        response = (
            garden.call("POST", "p1", public_slug=slug, display_name="Mona")
            if act == "create"
            else garden.call("PUT", "p1", "/slug", public_slug=slug)
        )
        body = response.json()
        answers.add((response.status_code, body["error_code"], body["message"], str(body["details"])))
        assert B not in response.text
    assert len(answers) == 1
    (status, code, _, details), *_ = answers
    assert (status, code) == (409, "identity.slug_taken")
    assert "mona-fensterblatt-2" in details


def test_suggestions_are_free_and_say_nothing_about_the_others(db) -> None:
    held = _holders(db)
    for slug in held.values():
        body = Garden(db).suggest(display_name=slug.replace("-", " ")).json()
        assert body == {"suggestions": [f"{slug}-2", f"{slug}-3", f"{slug}-4"]}
    free = Garden(db).suggest(display_name="Mona", species_key="monstera").json()
    assert free == {"suggestions": ["mona-fensterblatt", "mona-fensterblatt-2", "mona-fensterblatt-3"]}
    assert Garden(db, role=VIEWER).suggest(display_name="Mona").status_code == 403


@pytest.mark.parametrize("name", ["admin", "日本", "x", "Öl & Tee", "a" * 60])
def test_every_name_gets_usable_suggestions(db, name) -> None:
    suggestions = Garden(db).suggest(display_name=name).json()["suggestions"]
    assert len(set(suggestions)) == 3
    for number, slug in enumerate(suggestions):
        put(db, col.PLANT_INSTANCES, **plant_row(f"x{number}"))
        assert Garden(db).call("POST", f"x{number}", public_slug=slug).status_code == 201


def _at_once(*acts) -> list[Any]:
    barrier = Barrier(len(acts))

    def run(act):
        barrier.wait()
        try:
            return act()
        except KamerplanterError as error:
            return error

    with ThreadPoolExecutor(len(acts)) as pool:
        return list(pool.map(run, acts))


def test_two_at_once_for_one_address_one_wins(db) -> None:
    for round_ in range(4):
        put(db, col.PLANT_INSTANCES, **plant_row(f"left{round_}"))
        put(db, col.PLANT_INSTANCES, **plant_row(f"right{round_}", B))
        wish = {"public_slug": f"wanted-{round_}"}
        results = _at_once(
            lambda r=round_, w=wish: service_over(db).create(f"left{r}", w, tenant_key=A, actor=ME),
            lambda r=round_, w=wish: service_over(db).create(f"right{r}", w, tenant_key=B, actor=ME),
        )
        assert [type(r) for r in results].count(IdentitySlugTakenError) == 1
        assert len(list(db.collection(col.PLANT_IDENTITIES).find(wish))) == 1


@pytest.mark.parametrize("method", ["create", "change"])
@pytest.mark.parametrize(("wish", "code"), [("held", "identity.slug_taken"), ("free-one", "WRITE_CONFLICT")])
def test_a_conflict_says_taken_only_when_the_address_is(db, monkeypatch, method, wish, code) -> None:
    """ArangoDB may answer a lost race with 1200 instead of 1210; another change of the profile answers 1200 too."""
    service_over(db).create("p1", {"public_slug": "held"}, tenant_key=A, actor=ME)
    service_over(db).create("p2", {}, tenant_key=A, actor=ME)

    def conflicting(*args, **kwargs):
        raise WriteConflictError("plant_identity")

    monkeypatch.setattr(ArangoPlantIdentityRepository, method, conflicting)
    with pytest.raises(KamerplanterError) as refused:
        if method == "create":
            service_over(db).create("p3", {"public_slug": wish}, tenant_key=A, actor=ME)
        else:
            service_over(db).change_slug("p2", wish, old_slug_mode=OldSlugMode.REDIRECT, tenant_key=A, actor=ME)
    assert refused.value.error_code == code


def test_two_at_once_for_one_plant_one_wins(db) -> None:
    results = _at_once(*[lambda: service_over(db).create("p1", {}, tenant_key=A, actor=ME)] * 2)
    assert [type(r) for r in results].count(IdentityExistsError) == 1
    assert db.collection(col.PLANT_IDENTITIES).count() == 1


def test_two_at_once_without_a_wish_both_get_one(db) -> None:
    results = _at_once(
        lambda: service_over(db).create("p1", {}, tenant_key=A, actor=ME),
        lambda: service_over(db).create("b1", {}, tenant_key=B, actor=ME),
    )
    assert sorted(r.identity.public_slug for r in results) == ["fensterblatt", "fensterblatt-2"]


def test_the_quota_holds_against_two_at_once(db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "social_max_identities_per_tenant", 2)
    service_over(db).create("p1", {}, tenant_key=A, actor=ME)
    count = ArangoPlantIdentityRepository._count

    def slow_count(*args) -> int:
        counted = count(*args)
        sleep(0.5)  # long enough for the other one to count too, if anything let it
        return counted

    monkeypatch.setattr(ArangoPlantIdentityRepository, "_count", slow_count)
    results = _at_once(
        lambda: service_over(db).create("p2", {"display_name": "Mona"}, tenant_key=A, actor=ME),
        lambda: service_over(db).create("p3", {"display_name": "Karl"}, tenant_key=A, actor=ME),
    )
    assert [type(r) for r in results].count(PlantIdentityLimitReachedError) == 1
    assert ArangoPlantIdentityRepository(db).count_live(tenant_key=A) == 2
    assert _error(Garden(db).call("POST", "c1")) == (422, "PLANT_IDENTITY_LIMIT_REACHED")
    assert Garden(db, B).call("POST", "b1").status_code == 201


def test_a_person_gets_suggestions_sixty_times_an_hour(db) -> None:
    garden = Garden(db)
    answers = [garden.suggest(display_name="Mona").status_code for _ in range(61)]
    assert answers == [200] * 60 + [429]
    somebody_else = PERSON.model_copy(update={"key": "other"})
    assert Garden(db, user=somebody_else).suggest(display_name="Mona").status_code == 200


def test_a_person_is_told_thirty_times_that_an_address_is_taken(db, monkeypatch) -> None:
    assert type(settings).model_fields["rate_limit_identity_slug_taken"].default == "30/hour"
    monkeypatch.setattr(settings, "rate_limit_identity_slug_taken", "2/hour")
    Garden(db, B).call("POST", "b1", public_slug="held")
    garden = Garden(db)
    for _ in range(2):
        assert _error(garden.call("POST", "p1", public_slug="held")) == (409, "identity.slug_taken")
    for slug in ("held", "free-one"):  # alike: a refused person learns nothing more
        refused = garden.call("POST", "p1", public_slug=slug)
        assert _error(refused) == (429, "identity.slug_check_limit")
        assert int(refused.headers["Retry-After"]) > 0
    assert garden.call("POST", "p1").status_code == 429  # the address it would get tells the same
    service_over(db).create("p1", {}, tenant_key=A, actor=ME)
    assert _error(garden.call("PUT", "p1", "/slug", public_slug="held")) == (429, "identity.slug_check_limit")
    somebody_else = PERSON.model_copy(update={"key": "other"})
    assert Garden(db, user=somebody_else).call("POST", "p2", public_slug="held").status_code == 409


# ── acceptance-3: change of address ───────────────────────────────────


def test_the_old_address_redirects_or_is_blocked(db) -> None:
    garden = Garden(db)
    garden.call("POST", "p1", public_slug="one")
    before = datetime.now(UTC)
    garden.call("PUT", "p1", "/slug", public_slug="two")
    body = garden.call("PUT", "p1", "/slug", public_slug="three", old_slug_mode="invalidate").json()
    assert body["public_slug"] == "three"
    kept = {e["slug"]: (e["mode"], datetime.fromisoformat(e["valid_until"]) - before) for e in body["slug_history"]}
    assert kept["one"][0] == "redirect"
    assert timedelta(days=365) <= kept["one"][1] < timedelta(days=366)
    assert kept["two"][0] == "blocked"
    assert timedelta(days=90) <= kept["two"][1] < timedelta(days=91)
    # Back to the one that redirects: yes. To the one the person had blocked: no.
    assert _error(garden.call("PUT", "p1", "/slug", public_slug="two")) == (409, "identity.slug_taken")
    assert garden.call("PUT", "p1", "/slug", public_slug="one").status_code == 200


def test_the_fourth_change_in_thirty_days_is_refused(db) -> None:
    garden = Garden(db)
    garden.call("POST", "p1")
    for slug in ("one", "two", "three", "three"):  # the same again is no change
        assert garden.call("PUT", "p1", "/slug", public_slug=slug).status_code == 200
    refused = garden.call("PUT", "p1", "/slug", public_slug="four")
    assert _error(refused) == (429, "identity.slug_change_limit")
    assert int(refused.headers["Retry-After"]) > 29 * 86400
    stored = profile_of(db, "p1")
    first, *rest = stored["slug_changed_at"]
    long_ago = (datetime.fromisoformat(first) - timedelta(days=31)).isoformat()
    db.collection(col.PLANT_IDENTITIES).update({"_key": stored["_key"], "slug_changed_at": [long_ago, *rest]})
    assert garden.call("PUT", "p1", "/slug", public_slug="four").status_code == 200


# ── Visibility ────────────────────────────────────────────────────────


@pytest.mark.parametrize("level", ["unlisted", "public"])
def test_no_level_above_internal_while_the_switch_is_off(db, level) -> None:
    garden = Garden(db)
    garden.call("POST", "p1")
    refused = garden.call("PUT", "p1", "/visibility", visibility=level, allow_indexing=False)
    assert _error(refused) == (422, "identity.public_profiles_disabled")
    assert profile_of(db, "p1")["visibility"] == "internal"


def test_with_the_switch_on_the_level_is_kept_and_its_secret_never_shown(db) -> None:
    garden = Garden(db, public=True)
    garden.call("POST", "p1")
    body = garden.call("PUT", "p1", "/visibility", visibility="unlisted", allow_indexing=True).json()
    assert (body["visibility"], body["effective_visibility"]) == ("unlisted", "unlisted")
    assert body["allow_indexing"] is False
    secret = profile_of(db, "p1")["unlisted_access_token"]
    assert len(secret) == 32
    for response in (garden.call("GET", "p1"), garden.list(), garden.call("PATCH", "p1", bio="x")):
        assert secret not in response.text
    assert secret not in str(audit(db))
    garden.call("PUT", "p1", "/slug", public_slug="another")
    assert profile_of(db, "p1")["unlisted_access_token"] != secret
    garden.call("PUT", "p1", "/visibility", visibility="internal")
    assert "unlisted_access_token" not in profile_of(db, "p1")


def test_cannabis_stays_in_its_garden_by_genus(db) -> None:
    garden = Garden(db, public=True)
    garden.call("POST", "c1")
    refused = garden.call("PUT", "c1", "/visibility", visibility="public")
    assert _error(refused) == (422, "identity.regulated_species")
    assert garden.call("GET", "c1").json()["visibility_restriction"] == "regulated_species"
    assert Garden(db, public=True, regulated=True).call("PUT", "c1", "/visibility", visibility="public").is_success


@pytest.mark.parametrize(
    "later",
    [
        "the plant gets another species",
        "the species is renamed",
        "a common name says it",
        "a synonym says it",
        "the species is gone",
    ],
)
def test_a_shown_profile_is_hidden_when_its_plant_turns_out_to_be_cannabis(db, later) -> None:
    garden = Garden(db, public=True)
    garden.call("POST", "p1")
    assert garden.call("PUT", "p1", "/visibility", visibility="public").json()["effective_visibility"] == "public"
    if later == "the plant gets another species":
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": "hemp"})
    elif later == "the species is renamed":
        db.collection(col.SPECIES).update({"_key": "monstera", "scientific_name": "× Cannabis ruderalis"})
    elif later == "a common name says it":
        db.collection(col.SPECIES).update({"_key": "monstera", "common_names": ["Hanf"]})
    elif later == "a synonym says it":
        db.collection(col.SPECIES).update({"_key": "monstera", "synonyms": ["Cannabis sativa"]})
    else:
        db.collection(col.SPECIES).delete("monstera")
    body = garden.call("GET", "p1").json()
    assert (body["visibility"], body["effective_visibility"]) == ("public", "internal")
    assert garden.list().json()[0]["effective_visibility"] == "internal"


# ── Status, list ──────────────────────────────────────────────────────


def test_the_steps_between_the_states(db) -> None:
    garden = Garden(db)
    garden.call("POST", "p1")
    for step in ("paused", "archived", "active", "archived"):
        assert garden.call("POST", "p1", "/status", status=step).json()["status"] == step
    assert _error(garden.call("POST", "p1", "/status", status="paused")) == (422, "identity.invalid_transition")
    for step in ("suspended", "deleted"):
        assert garden.call("POST", "p1", "/status", status=step).status_code == 422
    stored = profile_of(db, "p1")
    db.collection(col.PLANT_IDENTITIES).update({"_key": stored["_key"], "status": "suspended"})
    for step in ("active", "archived"):
        assert _error(garden.call("POST", "p1", "/status", status=step)) == (422, "identity.invalid_transition")


def test_the_profile_of_a_plant_that_left_stays_archived(db) -> None:
    garden = Garden(db)
    garden.call("POST", "p1")
    garden.call("POST", "p1", "/status", status="archived")
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "removed_on": "2026-05-01"})
    assert _error(garden.call("POST", "p1", "/status", status="active")) == (422, "identity.invalid_transition")


@pytest.mark.parametrize("who", ["garden", "operator"])
def test_a_plant_that_leaves_while_its_profile_comes_back_takes_it_along(db, monkeypatch, who: str) -> None:
    """Either one may be first; afterwards no profile is active whose plant is gone."""
    repo = ArangoPlantIdentityRepository(db)
    service_over(db).create("p1", {}, tenant_key=A, actor=ME)
    service_over(db).set_status("p1", IdentityStatus.ARCHIVED, tenant_key=A, actor=ME)
    if who == "operator":
        key = profile_of(db, "p1")["_key"]
        db.collection(col.PLANT_IDENTITIES).update(
            {"_key": key, "status": "suspended", "status_reason": "operator", "status_before_block": "active"}
        )
    store = plant_identity_repository.store_change
    decided = Event()

    def slow_store(*args, **kwargs):
        decided.set()
        sleep(0.5)  # long enough for the plant to leave meanwhile, if anything let it
        return store(*args, **kwargs)

    monkeypatch.setattr(plant_identity_repository, "store_change", slow_store)

    def comes_back():
        if who == "garden":
            return service_over(db).set_status("p1", IdentityStatus.ACTIVE, tenant_key=A, actor=ME)
        return repo.change_as_operator(
            key,
            lambda identity, gone: PlantIdentityEngine.release(
                identity, ProfileReleaseReason.MISTAKE, plant_removed=gone
            ),
            actor_key="operator",
            audit=lambda identity, _done: SecurityAuditService.profile_moderation_entry(
                action=SecurityAuditAction.PLANT_PROFILE_RELEASED,
                actor_user_key="operator",
                tenant_key=identity.tenant_key,
                identity_key=key,
                reason="released",
            ),
        )

    def leaves():
        assert decided.wait(10)
        return ArangoPlantInstanceRepository(db).update_fields("p1", {"removed_on": "2026-05-01"})

    _at_once(comes_back, leaves)

    assert db.collection(col.PLANT_INSTANCES).get("p1")["removed_on"] == "2026-05-01"
    assert profile_of(db, "p1")["status"] == "archived"


def test_the_list_is_the_gardens_own_and_paged(db) -> None:
    garden = Garden(db, role=VIEWER)
    lead = Garden(db)
    for plant, name in (("p1", "C"), ("p2", "A"), ("p3", "B")):
        lead.call("POST", plant, display_name=name)
    Garden(db, B).call("POST", "b1", display_name="Z")
    lead.call("POST", "p3", "/status", status="paused")
    assert [i["display_name"] for i in garden.list().json()] == ["A", "B", "C"]
    assert [i["display_name"] for i in garden.list(offset=1, limit=1).json()] == ["B"]
    assert [i["display_name"] for i in garden.list(status="paused").json()] == ["B"]
    assert garden.list(visibility="public").json() == []


# ── acceptance-4 and -5: deletion ─────────────────────────────────────


class _Codes:
    def __getattr__(self, name):
        return lambda *args, **kwargs: None


def _verifier() -> StepUpVerifier:
    from app.data_access.external.step_up_throttle import MemoryStepUpThrottleStore

    return StepUpVerifier(MemoryStepUpThrottleStore(), PasswordEngine(), code_store=_Codes(), code_secret="s" * 32)


def test_deleting_asks_for_the_address_and_the_password(db) -> None:
    garden = Garden(db, step_up=_verifier())
    garden.call("POST", "p1", public_slug="mona", bio="Hallo")
    wrong = garden.call("DELETE", "p1", confirm_slug="lisa", current_password=PASSWORD)
    assert _error(wrong) == (422, "identity.confirm_slug_mismatch")
    assert garden.call("DELETE", "p1", confirm_slug="mona").status_code in (401, 403, 422)
    assert garden.call("DELETE", "p1", confirm_slug="mona", current_password="nope").status_code in (401, 403, 422)
    assert profile_of(db, "p1")["status"] == "active"
    assert garden.call("DELETE", "p1", confirm_slug="mona", current_password=PASSWORD).status_code == 204
    assert _error(garden.call("GET", "p1")) == (404, "identity.not_found")
    assert garden.list().json() == []
    (left,) = db.collection(col.PLANT_IDENTITIES).all()
    assert "Hallo" not in str(left)
    assert "bio" not in left
    assert "created_by" not in left
    assert _error(garden.call("POST", "p1", public_slug="mona")) == (409, "identity.slug_taken")
    assert garden.call("POST", "p1", public_slug="mona-2").status_code == 201


def test_the_night_frees_addresses_after_their_time_and_not_before(db) -> None:
    service = service_over(db)
    service.create("p1", {"public_slug": "one"}, tenant_key=A, actor=ME)
    service.change_slug("p1", "two", old_slug_mode=OldSlugMode.INVALIDATE, tenant_key=A, actor=ME)
    Garden(db).call("DELETE", "p1", confirm_slug="two")
    service.create("p2", {"public_slug": "three"}, tenant_key=A, actor=ME)
    service.change_slug("p2", "four", old_slug_mode=OldSlugMode.REDIRECT, tenant_key=A, actor=ME)
    repo, now = ArangoPlantIdentityRepository(db), datetime.now(UTC)
    everything = ["one", "two", "three", "four"]
    assert repo.purge_addresses(now=now + timedelta(days=89)) == (0, 0)
    assert repo.taken_slugs(everything) == set(everything)
    assert repo.purge_addresses(now=now + timedelta(days=91)) == (1, 1)
    assert repo.taken_slugs(everything) == {"three", "four"}
    assert repo.purge_addresses(now=now + timedelta(days=366)) == (1, 0)
    assert repo.taken_slugs(everything) == {"four"}
    assert profile_of(db, "p2")["public_slug"] == "four"


def _tombstones(db, number: int) -> None:
    db.collection(col.PLANT_IDENTITIES).insert_many(
        [
            {
                "_key": f"gone{n}",
                "tenant_key": A,
                "former_plant_instance_key": f"gone{n}",
                "public_slug": f"gone-{n}",
                "held_slugs": [f"gone-{n}"],
                "status": "deleted",
                "deleted_at": "2026-01-01T00:00:00+00:00",
            }
            for n in range(number)
        ]
    )


def test_the_night_works_in_portions_until_nothing_is_left(db, monkeypatch) -> None:
    monkeypatch.setattr(plant_identity_repository, "_PURGE_BATCH", 2)
    _tombstones(db, 5)
    repo = ArangoPlantIdentityRepository(db)
    assert repo.purge_addresses(now=datetime.now(UTC)) == (0, 5)
    for plant in ("p1", "p2", "p3"):
        service_over(db).create(plant, {}, tenant_key=A, actor=ME)
    assert repo.purge_audit(before=datetime.now(UTC) + timedelta(seconds=1)) == 3


def test_somebody_writing_at_the_same_moment_does_not_end_the_night(db, monkeypatch) -> None:
    _tombstones(db, 2)
    repo = ArangoPlantIdentityRepository(db)
    held = db.begin_transaction(write=[col.PLANT_IDENTITIES])
    held.collection(col.PLANT_IDENTITIES).update({"_key": "gone1", "updated_at": "now"})
    waited = []

    def pause(seconds: float) -> None:
        waited.append(seconds)
        held.abort_transaction()

    monkeypatch.setattr(plant_identity_repository.time, "sleep", pause)
    assert repo.purge_addresses(now=datetime.now(UTC)) == (0, 2)
    assert len(waited) == 1


def test_the_night_gives_up_after_a_few_tries_and_is_tried_again(db, monkeypatch) -> None:
    _tombstones(db, 1)
    monkeypatch.setattr(plant_identity_repository.time, "sleep", lambda seconds: None)
    held = db.begin_transaction(write=[col.PLANT_IDENTITIES])
    try:
        held.collection(col.PLANT_IDENTITIES).update({"_key": "gone0", "updated_at": "now"})
        with pytest.raises(WriteConflictError):
            ArangoPlantIdentityRepository(db).purge_addresses(now=datetime.now(UTC))
    finally:
        held.abort_transaction()
    for task in (purge_plant_identity_addresses, purge_social_audit_events):
        assert WriteConflictError in task.autoretry_for


def test_the_audit_is_kept_a_year_and_holds_no_text(db) -> None:
    garden = Garden(db)
    garden.call("POST", "p1", bio="geheim", display_name="Mona")
    garden.call("PATCH", "p1", bio="noch geheimer")
    garden.call("POST", "p1", "/status", status=IdentityStatus.PAUSED)
    rows = audit(db)
    assert [row["action"] for row in rows] == ["identity.created", "identity.changed", "identity.status_changed"]
    assert {row["actor"]["user_key"] for row in rows} == {"me"}
    assert "geheim" not in str(rows)
    assert "Mona" not in str(rows)
    repo, now = ArangoPlantIdentityRepository(db), datetime.now(UTC)
    assert repo.purge_audit(before=now - timedelta(days=365)) == 0
    assert repo.purge_audit(before=now + timedelta(seconds=1)) == 3


def test_the_nightly_tasks_keep_the_periods(db, monkeypatch) -> None:
    """A year for the audit (NFR-011 R-31), 90 days for the address of a deleted profile (R-28)."""
    monkeypatch.setattr(dependencies, "get_plant_identity_repo", lambda: ArangoPlantIdentityRepository(db))
    now = datetime.now(UTC)
    for plant, days in (("p1", 91), ("p2", 89)):
        service_over(db).create(plant, {}, tenant_key=A, actor=ME)
        ArangoPlantInstanceRepository(db).delete(plant)
        db.collection(col.PLANT_IDENTITIES).update_match(
            {"former_plant_instance_key": plant}, {"deleted_at": (now - timedelta(days=days)).isoformat()}
        )
    # The two log rows name an account that this database does not have.
    assert purge_plant_identity_addresses() == {"profiles": 0, "tombstones": 1, "leftovers": 2, "locks": 0}
    first, second, *_ = audit(db)
    for row, days in ((first, 366), (second, 364)):
        db.collection(col.SOCIAL_AUDIT_EVENTS).update(
            {"_key": row["_key"], "occurred_at": (now - timedelta(days=days)).isoformat()}
        )
    assert purge_social_audit_events() == 1


# ── acceptance-4: who may ─────────────────────────────────────────────

WRITES = [
    ("POST", "", {}),
    ("PATCH", "", {"bio": "x"}),
    ("PUT", "/slug", {"public_slug": "other"}),
    ("PUT", "/visibility", {"visibility": "internal"}),
    ("POST", "/status", {"status": "paused"}),
    ("POST", "/link/rotate", {}),
    ("DELETE", "", {"confirm_slug": "mona"}),
]


def test_the_link_with_its_secret_is_for_those_who_may_change_the_profile(db) -> None:
    Garden(db).call("POST", "p1", public_slug="mona")
    asked = {role: Garden(db, role=role).call("GET", "p1", "/share-link").status_code for role in (VIEWER, GROWER)}
    assert asked == {VIEWER: 403, GROWER: 200}


@pytest.mark.parametrize(("method", "part", "body"), WRITES, ids=lambda v: str(v))
def test_a_viewer_reads_only_and_a_grower_does_not_delete(db, method, part, body) -> None:
    if not (method == "POST" and not part):
        Garden(db).call("POST", "p1", public_slug="mona")
    before = profile_of(db, "p1")
    assert Garden(db, role=VIEWER).call(method, "p1", part, **body).status_code == 403
    assert profile_of(db, "p1") == before
    assert (Garden(db, role=GROWER).call(method, "p1", part, **body).status_code == 403) is (method == "DELETE")


@pytest.mark.parametrize(
    ("method", "part", "body"),
    [("GET", "", {}), ("GET", "/preview", {}), ("GET", "/share-link", {}), *WRITES],
    ids=lambda v: str(v),
)
def test_a_foreign_plant_answers_like_a_missing_one(db, method, part, body) -> None:
    Garden(db, B).call("POST", "b1", public_slug="mona")
    before = profile_of(db, "b1")
    garden = Garden(db)
    foreign, missing = (garden.call(method, key, part, **body) for key in ("b1", "nope"))
    assert foreign.status_code == missing.status_code == 404
    said = [
        {k: v for k, v in r.json().items() if k not in ("error_id", "timestamp", "path")} for r in (foreign, missing)
    ]
    assert str(said[0]).replace("b1", "nope") == str(said[1])
    assert profile_of(db, "b1") == before


@pytest.mark.parametrize(("method", "part", "body"), [("GET", "", {}), *WRITES], ids=lambda v: str(v))
@pytest.mark.parametrize("damaged", [col.PLANT_INSTANCES, col.PLANT_IDENTITIES])
def test_a_damaged_record_of_another_garden_answers_like_a_missing_one(db, damaged, method, part, body) -> None:
    """#3496: the model's refusal would say that the key exists."""
    Garden(db, B).call("POST", "b1", public_slug="mona")
    _damage(db, damaged, "b1")
    garden = Garden(db)
    foreign, missing = (garden.call(method, key, part, **body) for key in ("b1", "nope"))
    assert foreign.status_code == missing.status_code == 404
    said = [
        {k: v for k, v in r.json().items() if k not in ("error_id", "timestamp", "path")} for r in (foreign, missing)
    ]
    assert str(said[0]).replace("b1", "nope") == str(said[1])


@pytest.mark.parametrize(
    ("method", "part", "body"), [("GET", "", {}), *(w for w in WRITES if w[:2] != ("POST", ""))], ids=lambda v: str(v)
)
def test_the_own_damaged_profile_is_a_conflict_that_names_the_field(db, method, part, body) -> None:
    garden = Garden(db)
    garden.call("POST", "p1", public_slug="mona")
    _damage(db, col.PLANT_IDENTITIES, "p1")
    answer = garden.call(method, "p1", part, **body)
    assert _error(answer) == (409, "STORED_DOCUMENT_INVALID")
    assert "language" in answer.text


def _damage(db, collection: str, plant_key: str) -> None:
    key = plant_key if collection == col.PLANT_INSTANCES else profile_of(db, plant_key)["_key"]
    field = "planted_on" if collection == col.PLANT_INSTANCES else "language"
    db.collection(collection).update({"_key": key, field: "not one"})
