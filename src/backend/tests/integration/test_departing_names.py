"""REQ-055 PS-SOC-072, PS-SOC-005a (F-44) — a text that names a person stays off the profile when the person leaves."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import MagicMock

import pytest
from arango.aql import AQL
from arango.exceptions import AQLQueryExecuteError

from app.data_access.arango import collections as col
from app.data_access.arango import person_text_repository
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.data_access.arango.person_text_repository import ArangoPersonTextRepository
from app.data_access.arango.tenant_repository import ArangoTenantRepository
from app.data_access.arango.user_repository import ArangoUserRepository
from app.domain.engines.invitation_engine import InvitationEngine
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.engines.public_text_rules_engine import NameMarks
from app.domain.engines.tenant_engine import TenantEngine
from app.domain.models.user import UserProfileUpdate
from app.domain.services.departing_name_service import DepartingNameService
from app.domain.services.tenant_service import TenantService
from app.domain.services.user_service import UserService
from tests.integration.test_account_erasure_reach import _services
from tests.integration.test_plant_profile_events import (  # noqa: F401 - the fixtures
    _delete,
    _edited,
    _listed,
    _milestone,
    _of_source,
    _photo,
    _share,
    _told,
    database,
    db,
    garden,
    pictures,
)
from tests.support.plant_identity_http import Garden
from tests.support.plant_identity_public import DATA, visitor
from tests.support.plant_identity_world import MARKS_SECRET, ME, A, B, profile_of, put

pytestmark = pytest.mark.usefixtures("arango_db")

STEP_UP: dict[str, Any] = {
    "requester": ME,
    "current_password": "x",
    "step_up_code": None,
    "step_up_token": None,
    "authenticated_with_api_key": False,
    "client_ip": None,
}


def _names(db) -> DepartingNameService:  # noqa: F811
    return DepartingNameService(
        ArangoPersonTextRepository(db),
        ArangoUserRepository(db),
        ArangoMembershipRepository(db),
        NameMarks(MARKS_SECRET),
    )


def _tenants(db, names: Any = None) -> TenantService:  # noqa: F811
    names = names or _names(db)
    return TenantService(
        tenant_repo=ArangoTenantRepository(db),
        membership_repo=ArangoMembershipRepository(db),
        invitation_repo=MagicMock(),
        assignment_repo=MagicMock(),
        tenant_engine=TenantEngine(),
        membership_engine=MembershipEngine(),
        invitation_engine=InvitationEngine(),
        step_up_verifier=MagicMock(),
        departing_names=names,
    )


def _goes(db, how: str) -> None:  # noqa: F811
    """Malte's name disappears from the garden."""
    if how == "leaves":
        assert _tenants(db).leave_tenant(A, "other")
    elif how == "is removed":
        assert _tenants(db).remove_member(A, "m_other", ["management"], **STEP_UP)
    elif how == "is removed by the operator":
        assert _tenants(db).admin_remove_membership("m_other", **STEP_UP)
    elif how == "is renamed":
        users = UserService(ArangoUserRepository(db), departing_names=_names(db))
        users.update_profile("other", UserProfileUpdate(display_name="Somebody"))
    else:
        privacy, _ = _services(db)
        privacy._departing_names = _names(db)
        asyncio.run(privacy.erase_account("other"))
    assert "Malte" not in ArangoMembershipRepository(db).active_people_names(tenant_key=A)


WAYS = ["leaves", "is removed", "is removed by the operator", "is renamed", "is erased"]


def _own_species(db, name: str) -> None:  # noqa: F811
    put(
        db,
        col.SPECIES,
        _key="own",
        tenant_key=A,
        scientific_name="Monstera own",
        scientific_name_normalized="monstera own",
        common_names=[name],
    )
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "species_key": "own"})


def _common_name(db) -> str | None:  # noqa: F811
    return visitor(db).get(f"{DATA}mona").json()["profile"]["common_name"]


def _level(garden: Garden) -> None:  # noqa: F811
    _confirmed(lambda **more: garden.call("PUT", "p1", "/visibility", visibility="public", **more))


def _confirmed(send: Any) -> None:
    asked = send()
    assert asked.status_code == 409, asked.text
    assert {row["hint"] for row in asked.json()["details"]} == {"person_name"}
    hints = [{name: row[name] for name in ("field", "hint", "digest")} for row in asked.json()["details"]]
    assert send(confirm_hints=hints).status_code == 200


def _release(garden: Garden, event: str) -> None:  # noqa: F811
    _confirmed(lambda **more: garden.event("PATCH", "p1", event, visibility="public", **more))


@pytest.mark.parametrize("how", WAYS)
def test_what_names_somebody_stays_off_the_page_until_it_is_confirmed(db, garden, pictures, how) -> None:  # noqa: F811
    _own_species(db, "Maltes Liebling")
    _share(garden, level="internal", avatar_attachment_id=None)
    _level(garden)
    db.collection(col.PLANT_IDENTITIES).update({"_key": profile_of(db, "p1")["_key"], "checked_names": []})
    opened = {"mode": "auto", "disclose": ["title", "caption"]}
    _told(garden, new_leaf=opened, photo_added={"mode": "auto", "disclose": ["caption"]})
    title = _of_source(db, _milestone(db, by="other", title="Besuch bei Malte"))["_key"]
    plain = _of_source(db, _milestone(db, title="Das fünfte Blatt"))["_key"]
    caption = _of_source(db, _photo(pictures, by="me", caption="Malte winkt"))["_key"]

    def texts() -> set[str | None]:
        return {text for item in _listed(db) for text in (item["title"], item["caption"])}

    assert texts() == {None, "Das fünfte Blatt"} and _common_name(db) is None
    _goes(db, how)
    assert len(_listed(db)) == 3, "the events stay"
    assert texts() == {None, "Das fünfte Blatt"} and _common_name(db) is None
    assert garden.event("GET", "p1", title).json()["withheld_texts"] == ["title"]
    events = db.collection(col.PLANT_EVENTS)
    assert [events.get(key).get("held_texts") or [] for key in (title, plain, caption)] == [["title"], [], ["caption"]]
    assert "malte" not in str([events.get(title), profile_of(db, "p1")["held_texts"]]).lower()

    _release(garden, title)
    _release(garden, caption)
    _level(garden)
    assert texts() == {None, "Das fünfte Blatt", "Besuch bei Malte", "Malte winkt"}
    assert _common_name(db) == "Maltes Liebling"


@pytest.mark.parametrize("how", WAYS)
def test_a_confirmation_from_before_stays_valid(db, garden, how) -> None:  # noqa: F811
    _own_species(db, "Maltes Liebling")
    _share(garden, level="internal")
    _level(garden)
    _told(garden, new_leaf={"mode": "auto", "disclose": ["title"]})
    event = _of_source(db, _milestone(db, by="other", title="Besuch bei Malte"))["_key"]
    _release(garden, event)
    _goes(db, how)
    assert [item["title"] for item in _listed(db)] == ["Besuch bei Malte"]
    assert _common_name(db) == "Maltes Liebling"


def test_a_confirmation_about_one_person_does_not_cover_the_one_who_leaves(db, garden) -> None:  # noqa: F811
    _share(garden)
    _told(garden, new_leaf={"mode": "auto", "disclose": ["title"]})
    event = _of_source(db, _milestone(db, title="Malte mit Ostrid"))["_key"]
    _release(garden, event)
    put(db, col.USERS, _key="new", display_name="Ostrid", email="new@example.org", is_active=True)
    put(db, col.MEMBERSHIPS, _key="m_new", tenant_key=A, user_key="new", role="viewer", is_active=True)
    assert _listed(db)[0]["title"] is None
    _tenants(db).leave_tenant(A, "new")
    assert _listed(db)[0]["title"] is None


def test_an_edited_text_that_named_somebody_is_asked_about_again(db, garden) -> None:  # noqa: F811
    """Nobody can tell any more whether the new text still names the person."""
    _share(garden)
    _told(garden, new_leaf={"mode": "auto", "disclose": ["title"]})
    entry = _milestone(db, title="Besuch bei Malte")
    _goes(db, "leaves")
    _release(garden, _of_source(db, entry)["_key"])
    _edited(db, entry, title="Gestern bei Malte")
    assert _listed(db)[0]["title"] is None
    _release(garden, _of_source(db, entry)["_key"])
    assert _listed(db)[0]["title"] == "Gestern bei Malte"


def test_a_name_stays_held_on_the_next_profile_of_the_plant(db, garden) -> None:  # noqa: F811
    _own_species(db, "Maltes Liebling")
    _share(garden, level="internal")
    _goes(db, "leaves")
    _delete(garden)
    _share(garden, level="internal", slug="lisa")
    _level(garden)
    assert visitor(db).get(f"{DATA}lisa").json()["profile"]["common_name"] == "Maltes Liebling"


def _own_texts(db, garden) -> None:  # noqa: F811
    _own_species(db, "Maltes Liebling")
    _share(garden, level="internal")
    _level(garden)
    _told(garden, new_leaf={"mode": "auto", "disclose": ["title"]})


@pytest.mark.parametrize("first", ["the person leaves", "the profile is deleted"])
def test_deleting_the_profile_ends_the_confirmation_and_not_the_question(db, garden, first) -> None:  # noqa: F811
    """PS-PI-019 takes the answers back; nobody knows the name any more when the next profile asks."""
    _own_texts(db, garden)
    event = _of_source(db, _milestone(db, title="Besuch bei Malte"))["_key"]
    _release(garden, event)
    if first == "the person leaves":
        _goes(db, "leaves")
        assert _listed(db)[0]["title"] == "Besuch bei Malte" and _common_name(db) == "Maltes Liebling"
        _delete(garden)
    else:
        _delete(garden)
        _goes(db, "leaves")
    _share(garden, level="internal", slug="lisa")
    _level(garden)
    _told(garden, new_leaf={"mode": "auto", "disclose": ["title"]})
    _release(garden, event)
    assert _listed(db, "lisa")[0]["title"] == "Besuch bei Malte"


def test_the_answer_about_one_who_left_does_not_cover_the_next_one(db, garden) -> None:  # noqa: F811
    _share(garden)
    _told(garden, new_leaf={"mode": "auto", "disclose": ["title"]})
    event = _of_source(db, _milestone(db, title="Malte mit Ostrid"))["_key"]
    _release(garden, event)
    put(db, col.USERS, _key="new", display_name="Ostrid", email="new@example.org", is_active=True)
    put(db, col.MEMBERSHIPS, _key="m_new", tenant_key=A, user_key="new", role="viewer", is_active=True)
    _goes(db, "leaves")
    _tenants(db).leave_tenant(A, "new")
    assert _listed(db)[0]["title"] is None


@pytest.mark.parametrize("field", ["display_name", "bio", "ambience_text", "origin_text", "location_label", "links"])
def test_a_text_of_the_profile_is_asked_about_after_the_person_left(db, garden, field) -> None:  # noqa: F811
    _share(garden, level="internal")
    text = "Malte pflegt mich"
    value = [{"label": text, "url": "https://example.org/x"}] if field == "links" else text
    shown = {"location_disclosure": "city"} if field == "location_label" else {}
    assert garden.call("PATCH", "p1", **{field: value}, **shown).status_code == 200
    _goes(db, "leaves")
    _level(garden)
    assert visitor(db).get(f"{DATA}mona").status_code == 200


def test_a_held_text_of_a_deleted_profile_says_nothing_about_the_next_one(db, garden) -> None:  # noqa: F811
    _share(garden, level="internal")
    garden.call("PATCH", "p1", bio="Malte pflegt mich")
    _goes(db, "leaves")
    _delete(garden)
    _share(garden, level="internal", slug="lisa", bio="Ich wachse")
    assert garden.call("PUT", "p1", "/visibility", visibility="public").status_code == 200


def test_an_everyday_name_withholds_no_everyday_text(db, garden) -> None:  # noqa: F811
    """Whoever takes the name "Das Blatt Neue" and gives it back holds only texts with the whole name."""
    _share(garden)
    _told(garden, new_leaf={"mode": "auto", "disclose": ["title"]})
    for title in ("Das neue Blatt", "Frische Blüte", "Das Blatt Neue war da"):
        _milestone(db, title=title)
    users = UserService(ArangoUserRepository(db), departing_names=_names(db))
    for name in ("Das Blatt Neue", "Malte"):
        users.update_profile("other", UserProfileUpdate(display_name=name))
    assert {item["title"] for item in _listed(db)} == {"Das neue Blatt", "Frische Blüte", None}


def test_a_marking_that_stopped_goes_on_where_it_was(db, garden, monkeypatch) -> None:  # noqa: F811
    """A large garden takes several steps, each kept; the person leaves after the last one."""
    monkeypatch.setattr(person_text_repository, "BATCH", 2, raising=False)
    _share(garden)
    events = [_of_source(db, _milestone(db, title=f"Malte {number}"))["_key"] for number in range(5)]
    steps: list[int] = []
    execute = AQL.execute
    fails = True

    def counted(self, query, *args: Any, **kwargs: Any):
        if "UPDATE" in query and "held_texts" in query and "plant_events" in query:
            if fails and len(steps) == 2:
                raise AQLQueryExecuteError.__new__(AQLQueryExecuteError)
            steps.append(1)
        return execute(self, query, *args, **kwargs)

    monkeypatch.setattr(AQL, "execute", counted)
    with pytest.raises(AQLQueryExecuteError):
        _tenants(db).leave_tenant(A, "other")
    marked = [bool(db.collection(col.PLANT_EVENTS).get(key).get("held_texts")) for key in events]
    assert marked.count(True) == 4 and db.collection(col.MEMBERSHIPS).get("m_other") is not None
    fails = False
    assert _tenants(db).leave_tenant(A, "other")
    assert len(steps) == 3, "only the rest"
    assert all(db.collection(col.PLANT_EVENTS).get(key)["held_texts"] == ["title"] for key in events)


def test_a_name_in_any_language_of_the_species_counts(db, garden) -> None:  # noqa: F811
    _own_species(db, "Liebling")
    names = {"de": ["Liebling"], "en": ["Malte's darling"]}
    db.collection(col.SPECIES).update(
        {"_key": "own", "common_names": ["Liebling", "Malte's darling"], "common_names_i18n": names}
    )
    _share(garden)
    _goes(db, "leaves")
    assert garden.call("PATCH", "p1", language="en").status_code == 409


def test_a_deactivated_account_is_still_somebody_in_the_garden(db, garden) -> None:  # noqa: F811
    """The operator switches it off, or its erasure waits: the membership is there, and so is the hint."""
    _share(garden)
    _told(garden, new_leaf={"mode": "auto", "disclose": ["title"]})
    _milestone(db, title="Besuch bei Malte")
    db.collection(col.USERS).update({"_key": "other", "is_active": False})
    assert _listed(db)[0]["title"] is None


def test_another_garden_keeps_its_texts_as_they_are(db, garden) -> None:  # noqa: F811
    _share(garden)
    event = _of_source(db, _milestone(db, title="Besuch bei Malte"))["_key"]
    put(db, col.MEMBERSHIPS, _key="m_b", tenant_key=B, user_key="other", role="viewer", is_active=True)
    _tenants(db).leave_tenant(B, "other")
    assert not db.collection(col.PLANT_EVENTS).get(event).get("held_texts")


def test_when_the_texts_cannot_be_marked_nobody_leaves(db, garden) -> None:  # noqa: F811
    names = MagicMock()
    names.withhold_in.side_effect = RuntimeError("away")
    with pytest.raises(RuntimeError):
        _tenants(db, names).leave_tenant(A, "other")
    assert db.collection(col.MEMBERSHIPS).get("m_other") is not None
