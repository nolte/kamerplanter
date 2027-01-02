"""REQ-055 §17.2, §19.4, §23.1, F-40 — the preview and the hints over the real service and a real ArangoDB."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from app.api.v1.auth.router import limiter
from app.common.enums import IdentityVisibility, TenantRole
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.domain.engines.public_projection_engine import PublicProjectionEngine
from app.domain.models.plant_identity import PlantIdentity
from app.domain.models.public_projection import ProjectionSource
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_http import PERSON, Garden
from tests.support.plant_identity_world import A, B, audit, lay_out, profile_of, put
from tests.support.seed_boot import create_database

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture(scope="module")
def database():
    name = run_database_name("plant_identity_projection")
    system, db = create_database(name)
    yield db
    system.delete_database(name)


@pytest.fixture
def db(database):
    limiter.reset()
    lay_out(database)
    for name in (col.SITES, col.CULTIVARS):
        database.collection(name).truncate()
    _member(database, "malte", "Malte Schulz")
    return database


def _member(db, key: str, name: str | None, tenant: str = A, *, is_active: bool = True, **account: Any) -> None:
    put(db, col.USERS, _key=key, display_name=name, email=f"{key}@mail.example", is_active=True, **account)
    put(db, col.MEMBERSHIPS, _key=f"m_{key}", tenant_key=tenant, user_key=key, role="grower", is_active=is_active)


def _preview(garden: Garden, plant: str = "p1", level: str = "public") -> dict[str, Any]:
    response = garden.call("GET", plant, f"/preview?visibility={level}")
    assert response.status_code == 200, response.text
    return response.json()


def _hints(response) -> list[tuple[str, str]]:
    assert (response.status_code, response.json()["error_code"]) == (409, "identity.text_hints"), response.text
    return [(detail["field"], detail["hint"]) for detail in response.json()["details"]]


def _shown(response) -> list[dict[str, str]]:
    """What the answer asks about, as it is sent back to confirm it."""
    assert _hints(response)
    return [{name: detail[name] for name in ("field", "hint", "digest")} for detail in response.json()["details"]]


def _confirmed(garden: Garden, method: str, part: str = "", **body: Any):
    """Ask, and confirm exactly what was asked about."""
    return garden.call(method, "p1", part, **body, confirm_hints=_shown(garden.call(method, "p1", part, **body)))


# ── acceptance-4, acceptance-6: the preview ───────────────────────────


@pytest.mark.parametrize("level", ["unlisted", "public"])
def test_the_preview_of_an_internal_profile_is_what_the_public_page_would_show(db, level) -> None:
    put(db, col.CULTIVARS, _key="thai", name="Thai Constellation", species_key="monstera", tenant_key="")
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "cultivar_key": "thai", "location_key": "loc_secret"})
    garden = Garden(db)
    garden.call("POST", "p1", display_name="Mona", bio="Ich wachse.", language="en")
    before = profile_of(db, "p1")

    answer = _preview(garden, level=level)

    assert answer == {
        "is_preview": True,
        "visibility": level,
        "hidden_because": None,
        "profile": {
            "display_name": "Mona",
            "scientific_name": "Monstera deliciosa",
            "common_name": "Swiss cheese plant",
            "cultivar": "Thai Constellation",
            "bio": "Ich wachse.",
            "ambience_text": None,
            "origin_text": None,
            "since": "2026-03",
            "location_label": None,
            "links": [],
            "avatar_url": None,
            "header_url": None,
            "lifespan": None,
        },
        "member_avatar_url": None,
        "member_header_url": None,
        "photo_alt_text": "Photo of Mona, Swiss cheese plant",
        "withheld_names": [],
    }
    assert profile_of(db, "p1") == before


def test_the_preview_of_a_shared_profile_is_the_projection_at_its_level(db) -> None:
    """Against the function until F-42 brings the public route."""
    garden = Garden(db, public=True)
    garden.call("POST", "p1", display_name="Mona", location_disclosure="city", location_label="Hamburg")
    level = garden.call("PUT", "p1", "/visibility", visibility="public").json()["effective_visibility"]
    source = ProjectionSource(
        identity=PlantIdentity.model_validate(profile_of(db, "p1")),
        visibility=IdentityVisibility(level),
        is_regulated=False,
        scientific_name="Monstera deliciosa",
        common_name="Fensterblatt",
    )
    shown = PublicProjectionEngine(public_profiles_enabled=True).profile(source)
    assert shown is not None
    assert _preview(garden, level=level)["profile"] == shown.model_dump(mode="json")


def test_a_place_only_as_the_garden_chose_it_never_from_the_site(db) -> None:
    """PS-ACC-031."""
    put(
        db,
        col.SITES,
        _key="site1",
        name="Hinterhof Altona",
        tenant_key=A,
        latitude=53.5503,
        longitude=9.9937,
        timezone="Europe/Berlin",
    )
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "site_key": "site1"})
    garden = Garden(db)
    garden.call("POST", "p1", location_label="Hamburg")
    nowhere = garden.call("GET", "p1", "/preview?visibility=public")
    assert not any(place in nowhere.text for place in ("Hamburg", "Altona", "53.55", "9.99", "site1"))
    garden.call("PATCH", "p1", location_disclosure="city")
    answer = garden.call("GET", "p1", "/preview?visibility=public")
    assert answer.json()["profile"]["location_label"] == "Hamburg"
    assert not any(place in answer.text for place in ("Altona", "53.55", "9.99", "site1"))


def test_a_name_appears_only_where_somebody_typed_it(db) -> None:
    """PS-ACC-032."""
    garden = Garden(db)
    garden.call("POST", "p1")
    assert "Malte" not in garden.call("GET", "p1", "/preview?visibility=public").text
    garden.call("PATCH", "p1", origin_text="Seit 2024 bei Malte")
    assert _preview(garden)["profile"]["origin_text"] == "Seit 2024 bei Malte"


@pytest.mark.parametrize(
    ("plant", "stored", "level", "reason"),
    [
        ("p1", {}, "internal", "internal"),
        ("p1", {"status": "suspended", "status_reason": "operator"}, "public", "suspended"),
        ("c1", {}, "public", "regulated_species"),
    ],
)
def test_nothing_where_the_public_page_would_show_nothing(db, plant, stored, level, reason) -> None:
    garden = Garden(db)
    garden.call("POST", plant, bio="Geheim")
    db.collection(col.PLANT_IDENTITIES).update({"_key": profile_of(db, plant)["_key"], **stored})
    response = garden.call("GET", plant, f"/preview?visibility={level}")
    assert response.json() == {
        "is_preview": True,
        "visibility": level,
        "hidden_because": reason,
        "profile": None,
        "member_avatar_url": None,
        "member_header_url": None,
        "photo_alt_text": None,
        "withheld_names": [],
    }


@pytest.mark.parametrize("status", ["paused", "archived"])
def test_a_paused_and_an_archived_profile_stay_visible(db, status) -> None:
    """§9.5, PS-SEC-010."""
    garden = Garden(db)
    garden.call("POST", "p1")
    garden.call("POST", "p1", "/status", status=status)
    assert _preview(garden)["profile"]["display_name"] == "Fensterblatt"


def test_the_archive_says_from_when_to_when(db) -> None:
    garden = Garden(db)
    garden.call("POST", "p1")
    garden.call("POST", "p1", "/status", status="archived")
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "removed_on": date(2026, 11, 5).isoformat()})
    assert _preview(garden)["profile"]["lifespan"] == {"since": "2026-03", "until": "2026-11"}


def test_every_member_may_look_and_an_unknown_level_is_refused(db) -> None:
    Garden(db).call("POST", "p1")
    viewer = Garden(db, role=TenantRole.VIEWER)
    assert viewer.call("GET", "p1", "/preview").json()["visibility"] == "unlisted"
    assert viewer.call("GET", "p1", "/preview?visibility=followers").status_code == 422
    missing = viewer.call("GET", "p2", "/preview")
    assert (missing.status_code, missing.json()["error_code"]) == (404, "identity.not_found")


# ── acceptance-5: the hints ───────────────────────────────────────────

BAD = {
    "bio": "Besuch bei Malte",
    "ambience_text": "Ostweg 3",
    "origin_text": "von www.shop.example",
    "display_name": "Tausch",
}
FOUND = [
    ("display_name", "blocked_term"),
    ("bio", "person_name"),
    ("ambience_text", "address"),
    ("origin_text", "outside_link"),
]


def test_a_profile_only_its_garden_sees_is_stored_without_a_question(db) -> None:
    garden = Garden(db, public=True, blocked=("Tausch",))
    assert garden.call("POST", "p1", **BAD).status_code == 201
    assert garden.call("PATCH", "p1", bio="Malte, Ostweg 3").status_code == 200


def test_raising_the_level_asks_first_and_keeps_everything_until_it_is_confirmed(db) -> None:
    garden = Garden(db, public=True, blocked=("Tausch",))
    garden.call("POST", "p1", **BAD)
    before, told = profile_of(db, "p1"), audit(db)
    for level in ("unlisted", "public"):
        refused = garden.call("PUT", "p1", "/visibility", visibility=level)
        assert _hints(refused) == FOUND
        assert "Malte" not in refused.text
    assert (profile_of(db, "p1"), audit(db)) == (before, told)

    confirmed = _confirmed(garden, "PUT", "/visibility", visibility="unlisted")
    assert confirmed.json()["visibility"] == "unlisted"
    assert _hints(garden.call("PUT", "p1", "/visibility", visibility="public")) == FOUND
    assert garden.call("PUT", "p1", "/visibility", visibility="unlisted").status_code == 200
    assert garden.call("PUT", "p1", "/visibility", visibility="internal").status_code == 200


def test_saving_a_text_others_see_asks_about_that_text(db) -> None:
    """PS-ACC-067, third case."""
    garden = Garden(db, public=True)
    garden.call("POST", "p1", origin_text="Ostweg 3")
    assert _confirmed(garden, "PUT", "/visibility", visibility="unlisted").status_code == 200
    before = profile_of(db, "p1")
    assert _hints(garden.call("PATCH", "p1", bio="Maltes Pflanze")) == [("bio", "person_name")]
    label = [{"label": "Malte", "url": "https://blog.example"}]
    assert ("links.0.label", "person_name") in _hints(garden.call("PATCH", "p1", links=label))
    assert profile_of(db, "p1") == before
    assert garden.call("PATCH", "p1", show_cultivar=False).status_code == 200
    assert _confirmed(garden, "PATCH", bio="Maltes Pflanze").json()["bio"] == "Maltes Pflanze"
    assert garden.call("PATCH", "p1", bio="Maltes Pflanze").status_code == 200, "nothing changed, nothing to ask"


def test_its_own_address_and_links_are_no_outside_links(db) -> None:
    garden = Garden(db, public=True)
    text = "https://kamerplanter.example/p/mona und https://blog.example/mona"
    links = [{"label": "Blog", "url": "https://blog.example/mona"}]
    garden.call("POST", "p1", public_slug="mona", bio=text, links=links)
    assert garden.call("PUT", "p1", "/visibility", visibility="public").status_code == 200
    assert _hints(garden.call("PATCH", "p1", links=[])) == [("bio", "outside_link")]


@pytest.mark.parametrize("level", ["unlisted", "public"])
def test_no_level_opens_with_a_confirmation_while_no_page_exists(db, level) -> None:
    garden = Garden(db)
    garden.call("POST", "p1", **BAD)
    everything = _shown(Garden(db, public=True).call("PUT", "p1", "/visibility", visibility=level))
    refused = garden.call("PUT", "p1", "/visibility", visibility=level, confirm_hints=everything)
    assert (refused.status_code, refused.json()["error_code"]) == (422, "identity.public_profiles_disabled")
    assert profile_of(db, "p1")["visibility"] == "internal"


def test_a_hint_nobody_was_shown_is_not_confirmed(db) -> None:
    """Another text, another hint, another field: each is asked about again, with the whole list."""
    garden = Garden(db, public=True)
    garden.call("POST", "p1", bio="bei Malte")
    seen = _shown(garden.call("PUT", "p1", "/visibility", visibility="public"))
    garden.call("PATCH", "p1", bio="bei Malte, Ostweg 3")  # somebody else, meanwhile
    both = [("bio", "address"), ("bio", "person_name")]
    assert _hints(garden.call("PUT", "p1", "/visibility", visibility="public", confirm_hints=seen)) == both
    garden.call("PATCH", "p1", bio="bei Malte", origin_text="Ostweg 3")
    again = garden.call("PUT", "p1", "/visibility", visibility="public", confirm_hints=seen)
    assert _hints(again) == [("bio", "person_name"), ("origin_text", "address")]
    assert garden.call("PUT", "p1", "/visibility", visibility="public", confirm_hints=_shown(again)).status_code == 200


def test_a_bare_yes_confirms_nothing(db) -> None:
    garden = Garden(db, public=True)
    garden.call("POST", "p1", bio="bei Malte")
    for answer in (True, [{"field": "bio", "hint": "person_name"}], [{"field": "bio", "hint": "all", "digest": "x"}]):
        refused = garden.call("PUT", "p1", "/visibility", visibility="public", confirm_hints=answer)
        assert refused.status_code == 422, answer
    made_up = [{"field": "bio", "hint": "person_name", "digest": "0" * 16}]
    assert _hints(garden.call("PUT", "p1", "/visibility", visibility="public", confirm_hints=made_up))


def test_showing_the_place_asks_about_it(db) -> None:
    garden = Garden(db, public=True)
    garden.call("POST", "p1", location_label="Ostweg 3")
    assert garden.call("PUT", "p1", "/visibility", visibility="public").status_code == 200, "nobody sees it yet"
    assert _hints(garden.call("PATCH", "p1", location_disclosure="city")) == [("location_label", "address")]


def _own_names(db, owner: str) -> None:
    put(
        db,
        col.SPECIES,
        _key="own",
        tenant_key=owner,
        scientific_name="Solanum maltei Malte",
        scientific_name_normalized="solanum maltei malte",
        common_names=["Maltes Tomate", "Plain tomato"],
        common_names_i18n={"de": ["Maltes Tomate"], "en": ["Plain tomato"]},
    )
    put(db, col.CULTIVARS, _key="mine", name="Schulz 7", species_key="own", tenant_key=owner)
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": "own", "cultivar_key": "mine"})


def test_names_the_garden_gave_are_asked_about_before_others_read_them(db) -> None:
    _own_names(db, A)
    garden = Garden(db, public=True)
    garden.call("POST", "p1", display_name="Mona", language="en", show_cultivar=False)
    in_english = garden.call("PUT", "p1", "/visibility", visibility="public")
    assert _hints(in_english) == [("scientific_name", "person_name")]
    assert garden.call("PUT", "p1", "/visibility", visibility="public", confirm_hints=_shown(in_english)).is_success
    assert garden.call("PATCH", "p1", bio="Hallo").status_code == 200, "a name that did not change is not asked again"
    assert _hints(garden.call("PATCH", "p1", language="de")) == [("common_name", "person_name")]
    assert _hints(garden.call("PATCH", "p1", show_cultivar=True)) == [("cultivar", "person_name")]


def test_names_of_the_shared_catalogue_are_not_asked_about(db) -> None:
    _own_names(db, "")
    garden = Garden(db, public=True)
    garden.call("POST", "p1", display_name="Mona")
    assert garden.call("PUT", "p1", "/visibility", visibility="public").status_code == 200


def test_changes_have_one_budget_for_each_person(db) -> None:
    """PS-SEC-037: the hint about a person answers whether somebody here has that name."""
    assert type(settings).model_fields["rate_limit_identity_changes"].default == "120/hour"
    garden = Garden(db, public=True)
    answers = [garden.call("POST", "p1").status_code, garden.call("POST", "p2").status_code]
    for _ in range(59):
        answers.append(garden.call("PATCH", "p1", bio="Hallo").status_code)
        answers.append(garden.call("PUT", "p2", "/visibility", visibility="internal").status_code)
    assert answers == [201, 201] + [200] * 118
    assert garden.call("PATCH", "p1", bio="Hallo").status_code == 429
    assert garden.call("PUT", "p1", "/visibility", visibility="internal").status_code == 429
    assert garden.call("POST", "p3").status_code == 429
    assert garden.call("GET", "p1").status_code == 200
    somebody_else = PERSON.model_copy(update={"key": "other"})
    assert Garden(db, user=somebody_else).call("PATCH", "p1", bio="Hallo").status_code == 200


def test_the_people_of_a_garden_are_its_active_members_with_an_account(db) -> None:
    _member(db, "lena", "Lena")
    _member(db, "robot", "Home Assistant", account_type="service")
    _member(db, "system-user", "Gaertner")
    _member(db, "left", "Olaf", is_active=False)
    _member(db, "nameless", None)
    _member(db, "other", "Bertha", B)
    names = ArangoMembershipRepository(db).active_people_names(tenant_key=A)
    assert sorted(names) == ["Lena", "Malte Schulz"]
