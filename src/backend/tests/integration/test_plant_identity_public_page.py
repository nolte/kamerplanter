"""F-42 — a plant profile for everybody: when it is shown, what is shown, and one answer for every "no"."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from itertools import product
from typing import Any

import pytest
from arango.exceptions import ServerConnectionError
from structlog.testing import capture_logs

from app.api.v1.auth.router import limiter
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.public_profile_switch_repository import (
    SWITCH_KEY,
    ArangoPublicProfileSwitchRepository,
)
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.domain.engines.public_text_rules_engine import text_digest
from app.domain.services.public_profile_switch import PublicProfileSwitch
from app.main import app
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_http import Garden
from tests.support.plant_identity_public import DATA, PAGE, SentMail, accesses, visitor, whole
from tests.support.plant_identity_world import PERIOD, A, B, audit, lay_out, profile_of, put
from tests.support.seed_boot import create_database

pytestmark = pytest.mark.usefixtures("arango_db")

METHODS = ("GET", "HEAD")
PLACES = (DATA, PAGE)


@pytest.fixture(scope="module")
def database():
    name = run_database_name("plant_identity_public_page")
    system, db = create_database(name)
    yield db
    system.delete_database(name)


@pytest.fixture
def db(database, monkeypatch):
    limiter.reset()
    monkeypatch.setattr(limiter, "enabled", False)
    lay_out(database)
    database.collection(col.CULTIVARS).truncate()
    put(database, col.USERS, _key="me", display_name="Lena", email="me@example.org", is_active=True)
    put(database, col.MEMBERSHIPS, _key="m_me", tenant_key=A, user_key="me", role="lead", is_active=True)
    yield database
    app.dependency_overrides.clear()


@pytest.fixture
def garden(db) -> Garden:
    return Garden(db, public=True)


def _share(garden: Garden, plant: str = "p1", level: str = "public", slug: str = "mona", **fields: Any) -> None:
    body = {"public_slug": slug, "display_name": "Mona", "bio": "Hallo", **fields}
    created = garden.call("POST", plant, **body)
    assert created.status_code == 201, created.text
    shared = garden.call("PUT", plant, "/visibility", visibility=level)
    assert shared.status_code == 200, shared.text


def _token(db, plant: str = "p1") -> str:
    return profile_of(db, plant)["unlisted_access_token"]


def _stored(db, plant: str = "p1", **fields: Any) -> None:
    db.collection(col.PLANT_IDENTITIES).update({"_key": profile_of(db, plant)["_key"], **fields}, keep_none=False)


# ── acceptance-1: what is shown ───────────────────────────────────────


def test_a_public_profile_answers_without_sign_in(db, garden) -> None:
    _share(garden)
    shown = visitor(db).get(f"{DATA}mona")
    assert shown.status_code == 200, shown.text
    assert shown.json() == {
        "slug": "mona",
        "language": "de",
        "allow_indexing": False,
        "can_report": False,
        "shows_footer": False,
        "profile": garden.call("GET", "p1", "/preview?visibility=public").json()["profile"],
    }
    assert shown.headers["cache-control"] == "public, max-age=60, s-maxage=0"
    assert shown.headers["x-robots-tag"] == "noindex"
    assert shown.headers["referrer-policy"] == "no-referrer"
    assert "set-cookie" not in shown.headers


def test_what_everybody_sees_is_the_preview_field_by_field(db, garden) -> None:
    """Every field filled, for both levels: nothing more, nothing less, nothing else."""
    _share(
        garden,
        ambience_text="Ostfenster",
        origin_text="Vom Markt",
        location_disclosure="city",
        location_label="Hamburg",
        links=[{"label": "Mehr", "url": "https://example.org/a"}],
        since_date="2023-04-01",
    )
    for level in ("public", "unlisted"):
        garden.call("PUT", "p1", "/visibility", visibility=level)
        address = f"mona~{_token(db)}" if level == "unlisted" else "mona"
        shown = visitor(db).get(f"{DATA}{address}").json()["profile"]
        preview = garden.call("GET", "p1", f"/preview?visibility={level}").json()["profile"]
        assert shown.keys() == preview.keys()
        assert {field: (shown[field], preview[field]) for field in shown if shown[field] != preview[field]} == {}
        assert shown["location_label"] == "Hamburg"


def test_a_cookie_changes_nothing(db, garden) -> None:
    _share(garden)
    client = visitor(db)
    without = [whole(client.get(f"{place}{slug}")) for place in PLACES for slug in ("mona", "nobody")]
    jar = {"Cookie": "kp_refresh_token=x; kp_active_tenant=y", "Authorization": "Bearer nonsense"}
    assert [
        whole(client.get(f"{place}{slug}", headers=jar)) for place in PLACES for slug in ("mona", "nobody")
    ] == without


def test_an_unlisted_profile_answers_only_with_its_secret_part(db, garden) -> None:
    _share(garden, level="unlisted")
    client, token = visitor(db), _token(db)
    for url in (f"{DATA}mona~{token}", f"{DATA}mona?t={token}", f"{PAGE}mona~{token}"):
        shown = client.get(url)
        assert shown.status_code == 200, url
        assert shown.headers["cache-control"] == "private, no-cache"
        assert shown.headers["x-robots-tag"] == "noindex"
        assert token not in shown.text
    for wrong in ("", "~", f"~{token[:-1]}", f"~{token}0", f"~{token.upper()}X", "~%C3%A4", f"?t={token[1:]}"):
        assert client.get(f"{DATA}mona{wrong}").status_code == 404, wrong


def test_an_unchanged_page_is_not_sent_again(db, garden) -> None:
    _share(garden)
    client = visitor(db)
    etag = client.get(f"{DATA}mona").headers["etag"]
    again = client.get(f"{DATA}mona", headers={"If-None-Match": etag})
    assert (again.status_code, again.content) == (304, b"")
    garden.call("PATCH", "p1", bio="Neu")
    assert client.get(f"{DATA}mona", headers={"If-None-Match": etag}).json()["profile"]["bio"] == "Neu"


def test_search_engines_may_come_only_when_the_garden_says_so(db, garden) -> None:
    _share(garden)
    garden.call("PUT", "p1", "/visibility", visibility="public", allow_indexing=True)
    for place in PLACES:
        assert "x-robots-tag" not in visitor(db).get(f"{place}mona").headers
    assert visitor(db).get(f"{DATA}mona").json()["allow_indexing"] is True


# ── acceptance-2: one answer for every "no" ───────────────────────────


def _away(*_: Any, **__: Any) -> None:
    raise ServerConnectionError("the database of ten_a does not answer")


def test_every_no_is_the_same_answer(db, garden, monkeypatch) -> None:
    """Status, headers and bytes, for the page and its data, GET and HEAD; each reason alone keeps the profile away."""
    _share(garden)
    _share(garden, "p2", "unlisted", "lisa")
    garden.call("PUT", "p2", "/slug", public_slug="liselotte")
    _share(garden, "p3", "internal", "only-here")
    secret = _token(db, "p2")
    answers: dict[tuple[str, str], dict[str, tuple]] = {}

    def ask(why: str, *addresses: str, **service: Any) -> None:
        client = visitor(db, **service)
        for method, place in product(METHODS, PLACES):
            for address in addresses or ("mona", f"liselotte~{secret}", "only-here"):
                found = answers.setdefault((method, place), {})
                found[f"{why}: {address[:40]}"] = whole(client.request(method, f"{place}{address}"))

    ask("nothing there", "nobody", "x", "UPPER", "a" * 5000, "%C3%A4%00", "admin", "-", "~", "~~", f"nobody~{secret}")
    ask("no or wrong secret", "liselotte", "liselotte~", "liselotte~wrong", "lisa", "lisa~wrong", "lisa~%F0%9F%8C%B1")
    ask("secret in the query", "liselotte?t=wrong", "lisa?t=", "only-here?t=wrong", "nobody?t=wrong")
    ask("internal", "only-here", "only-here~")
    ask("switch off", public=False)
    with monkeypatch.context() as broken:
        for where, name in (
            (ArangoPlantIdentityRepository, "get_by_address"),
            (ArangoPlantInstanceRepository, "get_by_key"),
            (ArangoSpeciesRepository, "get_by_key"),
        ):
            with broken.context() as one:
                one.setattr(where, name, _away)
                ask(f"{name} fails")
    for why, fields in {
        "blocked": {"status": "suspended", "status_reason": "operator"},
        "deleted": {"status": "deleted", "deleted_at": datetime.now(UTC).isoformat()},
        "level from another period": {"level_chosen_in": "an-earlier-one"},
        "level from nobody": {"level_chosen_in": None},
        "unreadable": {"visibility": "nonsense"},
        "without its plant": {"plant_instance_key": "gone"},
        "plant of another garden": {"plant_instance_key": "b1"},
    }.items():
        before = {plant: profile_of(db, plant) for plant in ("p1", "p2")}
        for plant in before:
            _stored(db, plant, **fields)
            ask(why, "mona" if plant == "p1" else f"liselotte~{secret}")
            db.collection(col.PLANT_IDENTITIES).replace(before[plant], check_rev=False)
    for name, species in (("cannabis", "hemp"), ("species gone", "nothing")):
        for plant in ("p1", "p2"):
            db.collection(col.PLANT_INSTANCES).update({"_key": plant, "species_key": species})
        ask(name)
    for plant in ("p1", "p2"):
        db.collection(col.PLANT_INSTANCES).update({"_key": plant, "species_key": "monstera"})
    for status in ("suspended", "pending_deletion", "orphaned", "deleted"):
        db.collection(col.TENANTS).update({"_key": A, "status": status})
        ask(f"garden {status}")
    db.collection(col.TENANTS).update({"_key": A, "status": "active"})

    for (method, place), found in answers.items():
        expected = found["nothing there: nobody"]
        assert expected[0] == 404
        assert expected[1]["cache-control"] == "no-store"
        assert expected[1]["x-robots-tag"] == "noindex"
        assert (expected[2] == b"") == (method == "HEAD")
        assert {why: answer for why, answer in found.items() if answer != expected} == {}, (method, place)
    for place in PLACES:
        head, get = (answers[method, place]["nothing there: nobody"] for method in METHODS[::-1])
        assert head[:2] == get[:2], "HEAD says what GET says"
    for place, address in product(PLACES, ("mona", f"liselotte~{secret}")):  # nothing else kept them away
        assert visitor(db).get(f"{place}{address}").status_code == 200


REPORT = {"reason": "spam", "message": "Wirbt"}


def test_every_no_costs_the_same_reads(db, garden, monkeypatch) -> None:
    """PS-SEC-010: as many reads of the same kind, so that not even the time tells whether there is a profile."""
    _share(garden, avatar_attachment_id=None)
    _share(garden, "p2", "unlisted", "lisa")
    garden.call("PUT", "p2", "/slug", public_slug="liselotte")
    _share(garden, "p3", "public", "moved")
    garden.call("PUT", "p3", "/slug", public_slug="current")
    db.collection(col.SYSTEM_META).insert({"_key": SWITCH_KEY, "period": PERIOD}, overwrite=True)
    secret = _token(db, "p2")
    costs: dict[str, list[tuple[str, ...]]] = {}

    def ask(why: str, *addresses: str, enabled: bool = True) -> None:
        switch = PublicProfileSwitch(ArangoPublicProfileSwitchRepository(db), enabled=enabled)
        client = visitor(db, period=switch.period)
        for place, address in product(PLACES, addresses):
            answers = []
            costs[f"{why}: {place}{address}"] = accesses(
                db, monkeypatch, lambda p=place, a=address, to=answers: to.append(client.get(f"{p}{a}").status_code)
            )
            assert answers == [404], (why, place, address)
        for address in addresses:
            answers = []
            costs[f"{why}: report of {address}"] = accesses(
                db,
                monkeypatch,
                lambda a=address, to=answers: to.append(client.post(f"{DATA}{a}/report", json=REPORT).status_code),
            )
            assert answers == [202], (why, address)

    monkeypatch.setattr(settings, "operator_contact_email", "operator@example.org")
    monkeypatch.setattr(settings, "email_adapter", "smtp")
    ask("nothing there", "nobody", f"nobody~{secret}", "UPPER")
    ask("no or wrong secret", "liselotte", "liselotte~wrong", "lisa", "lisa~wrong")
    ask("switched off", "mona", f"liselotte~{secret}", "moved", "nobody", enabled=False)
    for why, fields in {
        "internal": {"visibility": "internal"},
        "blocked": {"status": "suspended", "status_reason": "operator"},
        "another period": {"level_chosen_in": "an-earlier-one"},
        "deleted": {"status": "deleted", "deleted_at": datetime.now(UTC).isoformat(), "plant_instance_key": None},
        "without its plant": {"plant_instance_key": "gone_"},
        "unreadable": {"visibility": "nonsense"},
    }.items():
        before = {plant: profile_of(db, plant) for plant in ("p1", "p2", "p3")}
        for plant, stored in before.items():
            changed = {name: f"{value}{plant}" if value == "gone_" else value for name, value in fields.items()}
            db.collection(col.PLANT_IDENTITIES).update({"_key": stored["_key"], **changed}, keep_none=False)
        ask(why, "mona", f"liselotte~{secret}", f"lisa~{secret}", "moved", "current")
        for stored in before.values():
            db.collection(col.PLANT_IDENTITIES).replace(stored, check_rev=False)
    for why, collection, fields in (
        ("garden suspended", col.TENANTS, {"_key": A, "status": "suspended"}),
        ("cannabis", col.PLANT_INSTANCES, {"_key": "p1", "species_key": "hemp"}),
        ("plant of another garden", col.PLANT_INSTANCES, {"_key": "p1", "tenant_key": B}),
    ):
        before = db.collection(collection).get(fields["_key"])
        db.collection(collection).update(fields)
        ask(why, "mona")
        db.collection(collection).replace(before, check_rev=False)
    assert visitor(db).get(f"{DATA}mona").status_code == 200, "nothing else kept it away"

    expected = costs[f"nothing there: {DATA}nobody"]
    assert [row[:3] for row in expected if row[-1]] == [("post", "_api", "cursor")], "one query"
    assert {why: cost for why, cost in costs.items() if cost != expected} == {}


STATUSES = ("active", "paused", "archived", "suspended")


def test_shown_is_exactly_what_was_chosen_while_the_switch_is_on(db, garden) -> None:
    """Every combination of what decides, over the stored record, with and without the secret part."""
    _share(garden, level="unlisted")
    token = _token(db)
    wrong = []
    for level, status, period, species, is_on in product(
        ("internal", "unlisted", "public"), STATUSES, (PERIOD, "earlier", None), ("monstera", "hemp"), (True, False)
    ):
        _stored(
            db, visibility=level, status=status, level_chosen_in=period, unlisted_access_token=token, status_reason=None
        )
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": species})
        is_open = is_on and period == PERIOD and species == "monstera" and status != "suspended"
        client = visitor(db, public=is_on)
        for address, opens in (("mona", level == "public"), (f"mona~{token}", level != "internal")):
            expected = 200 if is_open and opens else 404
            got = {client.get(f"{place}{address}").status_code for place in PLACES}
            if got != {expected}:
                wrong.append((level, status, period, species, is_on, "~" in address, got))
    assert wrong == []


def test_a_failure_is_told_to_the_operator_and_names_nobody(db, garden, monkeypatch) -> None:
    _share(garden, level="unlisted")
    monkeypatch.setattr(ArangoPlantIdentityRepository, "get_by_address", _away)
    with capture_logs() as logs:
        assert visitor(db).get(f"{DATA}mona~{_token(db)}").status_code == 404
    (told,) = [line for line in logs if line["event"] == "public_profile_unreadable"]
    assert told["log_level"] == "warning"
    assert not any(word in str(logs) for word in (A, "mona", _token(db)))


def test_the_secret_part_is_in_no_log_line(db, garden, caplog) -> None:
    with capture_logs() as logs:
        _share(garden, level="unlisted")
        token = _token(db)
        visitor(db).get(f"{DATA}mona~{token}")
        visitor(db).get(f"{PAGE}mona~{token}?app=1")
        renewed = garden.call("POST", "p1", "/link/rotate").json()["url"].partition("~")[2]
    assert not any(secret in f"{logs}{caplog.text}{audit(db)}" for secret in (token, renewed))


# ── acceptance-3: earlier addresses ───────────────────────────────────


def test_an_earlier_address_leads_on_while_the_profile_is_shown(db, garden) -> None:
    _share(garden)
    garden.call("PUT", "p1", "/slug", public_slug="lisa")
    for method, place in product(METHODS, PLACES):
        moved = visitor(db).request(method, f"{place}mona")
        assert (moved.status_code, moved.headers["location"]) == (301, f"{place}lisa")
        assert visitor(db).request(method, moved.headers["location"]).status_code == 200


def test_an_earlier_address_that_was_given_up_or_is_over_is_a_no(db, garden) -> None:
    _share(garden)
    garden.call("PUT", "p1", "/slug", public_slug="lisa", old_slug_mode="invalidate")
    no = {place: whole(visitor(db).get(f"{place}nobody")) for place in PLACES}
    assert {place: whole(visitor(db).get(f"{place}mona")) for place in PLACES} == no
    garden.call("PUT", "p1", "/slug", public_slug="lotte")
    history = profile_of(db, "p1")["slug_history"]
    past = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    _stored(db, slug_history=[{**entry, "valid_until": past} for entry in history])
    assert {place: whole(visitor(db).get(f"{place}lisa")) for place in PLACES} == no


def test_an_earlier_address_of_an_unlisted_profile_leads_on_only_with_the_secret(db, garden) -> None:
    _share(garden, level="unlisted")
    garden.call("PUT", "p1", "/slug", public_slug="lisa")
    client = visitor(db)
    no = whole(client.get(f"{PAGE}nobody"))
    assert whole(client.get(f"{PAGE}mona")) == no
    moved = client.get(f"{PAGE}mona~{_token(db)}")
    assert (moved.status_code, moved.headers["location"]) == (301, f"{PAGE}lisa~{_token(db)}")
    assert moved.headers["cache-control"] == "private, no-cache"


# ── acceptance-4: the link and its renewal ────────────────────────────


def test_a_renewed_link_ends_the_old_one(db, garden) -> None:
    _share(garden, level="unlisted")
    before = profile_of(db, "p1")
    first = garden.call("GET", "p1", "/share-link").json()["url"]
    assert first == f"https://kamerplanter.example/p/mona~{_token(db)}"
    second = garden.call("POST", "p1", "/link/rotate").json()["url"]
    after = profile_of(db, "p1")
    assert second == f"https://kamerplanter.example/p/mona~{_token(db)}" != first
    assert after["publication_epoch"] == before["publication_epoch"] + 1
    client = visitor(db)
    base = "https://kamerplanter.example"
    assert whole(client.get(first.removeprefix(base))) == whole(client.get(f"{PAGE}nobody"))
    assert client.get(second.removeprefix(base)).status_code == 200
    (row,) = [row for row in audit(db) if row["action"] == "identity.link_rotated"]
    assert (row["actor"]["kind"], row["actor"]["user_key"]) == ("user", "me")


@pytest.mark.parametrize("level", ["internal", "public"])
def test_only_an_unlisted_profile_has_a_link_to_renew(db, garden, level) -> None:
    _share(garden, level=level)
    refused = garden.call("POST", "p1", "/link/rotate")
    assert (refused.status_code, refused.json()["error_code"]) == (422, "identity.not_unlisted")
    url = garden.call("GET", "p1", "/share-link").json()["url"]
    assert url == (None if level == "internal" else "https://kamerplanter.example/p/mona")


@pytest.mark.parametrize("why", ["switch off", "blocked", "cannabis"])
def test_there_is_no_link_to_what_nobody_sees(db, garden, why) -> None:
    _share(garden, level="unlisted")
    if why == "blocked":
        _stored(db, status="suspended", status_reason="operator")
    if why == "cannabis":
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": "hemp"})
    asked = Garden(db, public=why != "switch off").call("GET", "p1", "/share-link")
    assert asked.json()["url"] is None


# ── No profile becomes public by itself ───────────────────────────────


@pytest.mark.parametrize("level", ["unlisted", "public"])
def test_a_level_from_an_earlier_period_waits_for_somebody_to_choose_it(db, garden, level) -> None:
    _share(garden, level=level)
    _stored(db, level_chosen_in="before-the-switch-was-off")
    old = _token(db) if level == "unlisted" else ""
    seen = garden.call("GET", "p1").json()
    assert (seen["visibility"], seen["effective_visibility"], seen["visibility_restriction"]) == (
        level,
        "internal",
        "not_confirmed",
    )
    assert garden.call("PATCH", "p1", bio="Neu").status_code == 200
    assert garden.call("POST", "p1", "/status", status="paused").status_code == 200
    assert visitor(db).get(f"{DATA}mona~{old}").status_code == 404
    assert garden.call("PUT", "p1", "/visibility", visibility=level).json()["effective_visibility"] == level
    address = f"mona~{_token(db)}" if level == "unlisted" else "mona"
    assert visitor(db).get(f"{DATA}{address}").status_code == 200
    if old:
        assert visitor(db).get(f"{DATA}mona~{old}").status_code == 404, "the link is a new one"


def test_choosing_an_earlier_level_again_asks_for_every_hint(db, garden) -> None:
    _share(garden, level="internal", bio="Bei Lena")
    _stored(db, visibility="public", level_chosen_in="earlier")
    refused = garden.call("PUT", "p1", "/visibility", visibility="public")
    assert (refused.status_code, refused.json()["error_code"]) == (409, "identity.text_hints")
    assert visitor(db).get(f"{DATA}mona").status_code == 404


# ── PS-SOC-072: names the garden gave itself ──────────────────────────


def _own_species(db, key: str = "own", **names: Any) -> None:
    put(
        db,
        col.SPECIES,
        _key=key,
        tenant_key=A,
        scientific_name=f"Monstera {key}",
        scientific_name_normalized=f"monstera {key}",
        **{"common_names": ["Meine"], **names},
    )
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": key})


@pytest.mark.parametrize("how", ["species renamed", "other species", "cultivar renamed", "other cultivar"])
def test_a_name_that_changed_goes_through_the_hints_before_it_is_shown(db, garden, how) -> None:
    """Whichever way it changed: the page leaves it out until somebody answered for it."""
    _own_species(db)
    put(db, col.CULTIVARS, _key="cv", tenant_key=A, species_key="own", name="Zarte")
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "cultivar_key": "cv"})
    _share(garden, show_cultivar=True)
    field = "cultivar" if "cultivar" in how else "common_name"
    assert visitor(db).get(f"{DATA}mona").json()["profile"][field] in ("Zarte", "Meine")
    if how == "species renamed":
        db.collection(col.SPECIES).update({"_key": "own", "common_names": ["Lena"]})
    elif how == "other species":
        _own_species(db, "other", common_names=["Lena"])
        db.collection(col.CULTIVARS).update({"_key": "cv", "species_key": "other"})
    elif how == "cultivar renamed":
        db.collection(col.CULTIVARS).update({"_key": "cv", "name": "Lena"})
    else:
        put(db, col.CULTIVARS, _key="cv2", tenant_key=A, species_key="own", name="Lena")
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "cultivar_key": "cv2"})
    shown = visitor(db).get(f"{DATA}mona")
    assert shown.json()["profile"][field] is None
    assert "Lena" not in shown.text + visitor(db).get(f"{PAGE}mona").text
    preview = garden.call("GET", "p1", "/preview?visibility=public").json()
    assert (preview["withheld_names"], preview["profile"]) == ([field], shown.json()["profile"])
    asked = garden.call("PUT", "p1", "/visibility", visibility="public")
    assert (asked.status_code, [d["field"] for d in asked.json()["details"]]) == (409, [field])
    confirmed = [{key: d[key] for key in ("field", "hint", "digest")} for d in asked.json()["details"]]
    assert garden.call("PUT", "p1", "/visibility", visibility="public", confirm_hints=confirmed).is_success
    assert visitor(db).get(f"{DATA}mona").json()["profile"][field] == "Lena"
    assert garden.call("GET", "p1", "/preview?visibility=public").json()["withheld_names"] == []


def test_a_harmless_new_name_is_shown_at_once(db, garden) -> None:
    _own_species(db)
    _share(garden)
    db.collection(col.SPECIES).update({"_key": "own", "common_names": ["Unsere"]})
    assert visitor(db).get(f"{DATA}mona").json()["profile"]["common_name"] == "Unsere"


@pytest.mark.parametrize("stored", ["as it is stored now", "as it was before hints were kept"])
def test_a_name_nobody_was_asked_about_gets_its_hint_when_a_person_of_that_name_joins(db, garden, stored) -> None:
    """F-44: only what somebody answered for is exempt, hint by hint."""
    _own_species(db, common_names=["Ostrid"])
    _share(garden)
    if stored != "as it is stored now":
        db.collection(col.PLANT_IDENTITIES).update(
            {"_key": profile_of(db, "p1")["_key"], "checked_names": [text_digest("Ostrid")]}
        )
    assert visitor(db).get(f"{DATA}mona").json()["profile"]["common_name"] == "Ostrid"
    put(db, col.USERS, _key="new", display_name="Ostrid", email="new@example.org", is_active=True)
    put(db, col.MEMBERSHIPS, _key="m_new", tenant_key=A, user_key="new", role="viewer", is_active=True)
    assert visitor(db).get(f"{DATA}mona").json()["profile"]["common_name"] is None
    asked = garden.call("PUT", "p1", "/visibility", visibility="public")
    assert asked.status_code == 409, asked.text
    confirmed = [{key: d[key] for key in ("field", "hint", "digest")} for d in asked.json()["details"]]
    assert garden.call("PUT", "p1", "/visibility", visibility="public", confirm_hints=confirmed).is_success
    assert visitor(db).get(f"{DATA}mona").json()["profile"]["common_name"] == "Ostrid"
    assert garden.call("PUT", "p1", "/visibility", visibility="public").is_success, "answered once"


def test_a_confirmed_name_is_asked_about_again_when_it_is_another_persons_too(db, garden) -> None:
    _own_species(db, common_names=["Malte Ostrid"])
    for key, name in (("m1", "Malte"), ("m2", "Ostrid")):
        put(db, col.USERS, _key=key, display_name=name, email=f"{key}@example.org", is_active=True)
    put(db, col.MEMBERSHIPS, _key="ms1", tenant_key=A, user_key="m1", role="viewer", is_active=True)
    _share(garden, level="internal")

    def confirm() -> None:
        asked = garden.call("PUT", "p1", "/visibility", visibility="public")
        assert asked.status_code == 409, asked.text
        hints = [{key: d[key] for key in ("field", "hint", "digest")} for d in asked.json()["details"]]
        assert garden.call("PUT", "p1", "/visibility", visibility="public", confirm_hints=hints).is_success

    def shown() -> str | None:
        return visitor(db).get(f"{DATA}mona").json()["profile"]["common_name"]

    confirm()
    assert shown() == "Malte Ostrid"
    put(db, col.MEMBERSHIPS, _key="ms2", tenant_key=A, user_key="m2", role="viewer", is_active=True)
    assert shown() is None
    confirm()
    assert shown() == "Malte Ostrid"
    assert "ostrid" not in str(profile_of(db, "p1")["checked_names"]).lower()


def test_when_people_cannot_be_looked_up_nothing_is_shown(db, garden, monkeypatch) -> None:
    """Without the names of the garden's people a new name cannot be judged."""
    _own_species(db)
    _share(garden)
    db.collection(col.SPECIES).update({"_key": "own", "common_names": ["Lena"]})
    no = whole(visitor(db).get(f"{DATA}nobody"))
    monkeypatch.setattr(ArangoMembershipRepository, "active_people_names", _away)
    assert whole(visitor(db).get(f"{DATA}mona")) == no


# ── The page for link previews ────────────────────────────────────────

NASTY = "<script>alert(1)</script>\"><img src=x onerror=y> &amp; ' `"


@pytest.mark.parametrize("field", ["display_name", "bio", "common_name"])
def test_the_page_escapes_what_people_wrote(db, garden, field) -> None:
    texts = {"display_name": NASTY[:60], "bio": NASTY}
    _own_species(db, common_names=[NASTY] if field == "common_name" else ["Meine"])
    _share(garden, **({field: texts[field]} if field in texts else {}))
    page = visitor(db).get(f"{PAGE}mona")
    assert page.status_code == 200
    assert page.headers["content-type"] == "text/html; charset=utf-8"
    assert "&lt;script&gt;" in page.text
    for raw in ("<script", "<img", '"><'):
        assert raw not in page.text
    policy = page.headers["content-security-policy"]
    assert "default-src 'none'" in policy
    assert "script" not in policy and "unsafe" not in policy
    assert page.headers["x-content-type-options"] == "nosniff"


def test_an_unlisted_page_says_nothing_about_its_plant_until_the_garden_allows_it(db, garden) -> None:
    _share(garden, level="unlisted")
    address = f"{PAGE}mona~{_token(db)}"
    quiet = visitor(db).get(address).text
    assert not any(word in quiet for word in ("Mona", "Hallo", "Fensterblatt", "mona", "og:"))
    garden.call("PATCH", "p1", og_preview_enabled=True)
    told = visitor(db).get(address).text
    assert 'property="og:title" content="Mona · Fensterblatt"' in told
    assert _token(db) not in told


@pytest.mark.parametrize("slug", ["mona", "nobody"])
def test_the_page_leads_on_once(db, garden, slug) -> None:
    _share(garden)
    first = visitor(db).get(f"{PAGE}{slug}")
    assert 'http-equiv="refresh" content="0;url=?app=1"' in first.text
    assert "refresh" not in visitor(db).get(f"{PAGE}{slug}?app=1").text


def test_only_an_opened_profile_leads_search_engines_to_a_document_that_lets_them_in(db, garden) -> None:
    """F-43: what the web server answers after this page cannot know the profile, and its "noindex" counts first."""
    _share(garden)
    _share(garden, "p2", "unlisted", "lisa")
    kept_away = [visitor(db).get(f"{PAGE}{address}").text for address in ("mona", "nobody", f"lisa~{_token(db, 'p2')}")]
    assert all("url=?app=1" in page and 'href="?app=1"' in page for page in kept_away)
    assert not any("listed" in page or "canonical" in page for page in kept_away)

    garden.call("PUT", "p1", "/visibility", visibility="public", allow_indexing=True)
    opened = visitor(db).get(f"{PAGE}mona")
    assert "x-robots-tag" not in opened.headers
    assert "url=?app=listed" in opened.text and 'href="?app=listed"' in opened.text
    assert f'<link rel="canonical" href="{settings.app_base_url}/p/mona">' in opened.text
    assert '<meta name="description" content="' in opened.text


# ── Limits (PS-SEC-010) ───────────────────────────────────────────────


@pytest.fixture
def limits(db, monkeypatch):
    def set_to(**values: str) -> None:
        for name, value in values.items():
            monkeypatch.setattr(settings, name, value)
        monkeypatch.setattr(limiter, "enabled", True)
        limiter.reset()

    return set_to


@pytest.mark.parametrize("which", ["social_public_rate_limit", "social_public_rate_limit_global"])
def test_too_many_says_nothing_about_the_profile(db, garden, limits, which) -> None:
    """Page and data take from one budget, whatever they find; pictures have their own (F-44)."""
    _share(garden)
    _share(garden, "p2", "internal", "hidden")
    limits(**{which: "3/minute"})
    client = visitor(db)
    first = [client.get(url).status_code for url in (f"{DATA}mona", f"{PAGE}nobody", f"{DATA}mona/events")]
    assert first == [200, 404, 200]
    for place in PLACES:
        refused = {slug: client.get(f"{place}{slug}") for slug in ("mona", "hidden", "nobody")}
        assert {answer.status_code for answer in refused.values()} == {429}
        if place == PAGE:
            assert len({str(whole(answer)) for answer in refused.values()}) == 1
        else:
            assert {answer.json()["error_code"] for answer in refused.values()} == {"public.rate_limited"}
    assert client.head(f"{DATA}mona").status_code == client.get(f"{DATA}mona/events").status_code == 429
    assert client.get("/api/v1/public/media/xyz").status_code == 404


# ── Reports (acceptance-6) ────────────────────────────────────────────


@pytest.fixture
def reports(monkeypatch) -> SentMail:
    monkeypatch.setattr(settings, "operator_contact_email", "operator@example.org")
    monkeypatch.setattr(settings, "email_adapter", "smtp")
    return SentMail()


def test_a_report_is_a_plain_mail_and_the_answer_says_nothing(db, garden, reports) -> None:
    _share(garden)
    _share(garden, "p2", "unlisted", "lisa")
    _share(garden, "p3", "internal", "hidden")
    client, token = visitor(db, mail=reports), _token(db, "p2")
    body = {"reason": "harassment", "message": "Zeile\r\nBcc: x@example.org\n<b>fett</b>\x07"}
    asked = ("mona", f"lisa~{token}", "lisa", "lisa~wrong", "hidden", "nobody", "UPPER")
    answers = {address: whole(client.post(f"{DATA}{address}/report", json=body)) for address in asked}
    assert {answer[0] for answer in answers.values()} == {202}
    assert len({str(answer) for answer in answers.values()}) == 1
    assert len(reports.sent) == 2, "only about what its sender can see"
    for to, subject, text in reports.sent:
        assert (to, subject) == ("operator@example.org", "Kamerplanter: report about a plant profile")
        assert "harassment" in text
        assert "> Bcc: x@example.org" in text and "> <b>fett</b>" in text
        assert token not in text and "\x07" not in text
        assert not any(word in text for word in (A, "testclient", "127.0.0.1", "Lena"))


def test_a_mail_that_cannot_be_sent_changes_nothing_for_the_sender(db, garden, reports) -> None:
    _share(garden)
    client = visitor(db, mail=reports)
    sent = whole(client.post(f"{DATA}mona/report", json={"reason": "spam", "message": "geheim"}))
    reports.fails_with = ConnectionError("geheim")
    with capture_logs() as logs:
        assert whole(client.post(f"{DATA}mona/report", json={"reason": "spam", "message": "geheim"})) == sent
    assert [line["event"] for line in logs if line["log_level"] == "error"] == ["profile_report_not_sent"]
    assert "geheim" not in str(logs)


def test_without_an_address_nobody_can_report(db, garden, monkeypatch) -> None:
    monkeypatch.setattr(settings, "operator_contact_email", "")
    monkeypatch.setattr(settings, "email_adapter", "smtp")
    _share(garden)
    assert visitor(db).get(f"{DATA}mona").json()["can_report"] is False
    answers = [visitor(db).post(f"{DATA}{slug}/report", json={"reason": "spam"}) for slug in ("mona", "nobody")]
    assert {answer.json()["error_code"] for answer in answers} == {"public.reports_unavailable"}


@pytest.mark.parametrize(
    "body",
    [
        {"reason": "because"},
        {"reason": "spam", "message": "x" * 1001},
        {"reason": "spam", "post_url": "javascript:alert(1)"},
        {"reason": "spam", "reply_to": "me@example.org"},
        {},
    ],
    ids=["reason", "length", "address", "unknown field", "empty"],
)
def test_a_report_is_bounded(db, garden, reports, body) -> None:
    _share(garden)
    answers = [visitor(db, mail=reports).post(f"{DATA}{slug}/report", json=body) for slug in ("mona", "nobody")]
    assert {answer.status_code for answer in answers} == {422}
    there, nowhere = ({key: answer.json()[key] for key in ("error_code", "message", "details")} for answer in answers)
    assert there == nowhere
    assert reports.sent == []


@pytest.mark.parametrize(
    "which", ["rate_limit_profile_report", "rate_limit_profile_report_slug", "rate_limit_profile_report_global"]
)
def test_reports_are_limited_alike_for_every_address(db, garden, reports, limits, which) -> None:
    _share(garden)
    limits(**{which: "2/day"})
    client = visitor(db, mail=reports)
    for slug in ("mona", "nobody"):
        limiter.reset()
        got = [client.post(f"{DATA}{slug}/report", json={"reason": "spam"}).status_code for _ in range(3)]
        assert got == [202, 202, 429]


def test_the_answer_to_a_report_ends_the_connection(db, garden, reports) -> None:
    """The mail goes out after it: on a kept connection the next request would wait, and tell that there is one."""
    _share(garden)
    for slug in ("mona", "nobody"):
        answer = visitor(db, mail=reports).post(f"{DATA}{slug}/report", json=REPORT)
        assert (answer.status_code, answer.headers["connection"]) == (202, "close"), slug


def test_nothing_the_sender_typed_stands_above_the_warning(db, garden, reports) -> None:
    _share(garden)
    body = {"reason": "spam", "message": "Schau", "post_url": "https://example.org/sign-in"}
    assert visitor(db, mail=reports).post(f"{DATA}mona/report", json=body).status_code == 202
    ((_, _, text),) = reports.sent
    above, warning, below = text.partition("It is not checked")
    assert warning
    assert not any(typed in above for typed in ("example.org/sign-in", "Schau"))
    assert "> Schau" in below.splitlines()
    assert [line for line in below.splitlines() if "example.org/sign-in" in line] == [
        "> Concerns: https://example.org/sign-in"
    ]


def test_the_operator_hears_once_that_no_more_reports_are_taken(db, garden, reports, limits) -> None:
    limits(rate_limit_profile_report_global="2/day")
    client = visitor(db, mail=reports)
    with capture_logs() as logs:
        got = [client.post(f"{DATA}nobody/report", json={"reason": "spam"}).status_code for _ in range(4)]
    assert got == [202, 202, 429, 429]
    told = [line for line in logs if line["event"] == "profile_reports_used_up"]
    assert [line["log_level"] for line in told] == ["warning"]
    assert not any(word in str(told) for word in ("nobody", "testclient"))


# ── Longer addresses ──────────────────────────────────────────────────

LONGER = ("/", "//", "/more", "/more/")


def test_a_longer_address_is_a_no_and_never_a_redirect(db, garden) -> None:
    """The framework would redirect to ``http://``, with the secret part and the ``Host`` the client sent."""
    _share(garden)
    _share(garden, "p2", "unlisted", "lisa")
    client, token = visitor(db), _token(db, "p2")
    for method, place in product(METHODS, PLACES):
        no = whole(client.request(method, f"{place}nobody"))
        for address, more in product(("mona", "nobody", f"lisa~{token}"), LONGER):
            asked = client.request(method, f"{place}{address}{more}", headers={"Host": "evil.example"})
            assert whole(asked) == no, (method, place, address, more)
    for more in ("/", "//"):
        for asked in (
            client.post(f"{DATA}mona/report{more}", json=REPORT),
            client.get(f"/api/v1/public/media/abc{more}"),
        ):
            assert (asked.status_code, "location" in asked.headers) in ((404, False), (405, False)), more


@pytest.mark.parametrize("url", [f"{DATA}mona/", f"{PAGE}mona/", "/api/v1/public/media/abc/"])
def test_a_longer_address_counts_like_any_other(db, garden, limits, url) -> None:
    limits(social_public_rate_limit="2/minute", social_public_media_rate_limit="2/minute")
    client = visitor(db)
    assert [client.get(url).status_code for _ in range(3)] == [404, 404, 429]


# ── Other web sites ───────────────────────────────────────────────────


def test_no_other_web_site_may_ask_with_credentials(db, garden) -> None:
    _share(garden)
    origin = {"Origin": settings.cors_origins[0]}
    client = visitor(db)
    asks = {"Access-Control-Request-Method": "GET"}
    for answer in (
        client.get(f"{DATA}mona", headers=origin),
        client.get(f"{DATA}nobody", headers=origin),
        client.get(f"{PAGE}mona", headers=origin),
        client.options(f"{DATA}mona", headers={**origin, **asks}),
    ):
        assert "access-control-allow-credentials" not in answer.headers
    signed_in = client.options("/api/v1/auth/login", headers={**origin, **asks})
    assert signed_in.headers["access-control-allow-credentials"] == "true"
