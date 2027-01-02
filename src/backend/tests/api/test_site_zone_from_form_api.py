"""#3517 — a hardiness zone chosen in the site form takes effect (REQ-039 §2, synchronisation of the two fields).

The deployed ``app.main`` app and the real ``SiteService`` over a repository double: the path the site form and an
older client, which knows only ``climate_zone``, take.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.common.auth import get_current_user
from app.common.dependencies import get_site_service, get_tenant_service
from app.common.enums import SiteType
from app.domain.models.hardiness_zone import HardinessZone
from app.domain.models.site import Site
from app.domain.models.user import User
from app.domain.services.site_service import SiteService
from tests.api.test_location_and_slot_references_api import _Tenants
from tests.api.test_site_frost_dates_api import _Repo as _MergingRepo

_SITES = "/api/v1/t/own/sites"
_YEAR = datetime.now(UTC).year
_RESOLVED = datetime(2026, 10, 1, 5, 0, tzinfo=UTC)


def _zone(label: str, last_frost: str | None) -> HardinessZone:
    return HardinessZone(
        zone=label,
        zone_number=int(label[:-1]),
        subzone=label[-1],
        temp_min_c=-15.0,
        temp_max_c=-12.2,
        temp_min_f=5.0,
        temp_max_f=10.0,
        description_de="Testzone",
        typical_last_frost_md=last_frost,
    )


_CATALOGUE = {"7b": _zone("7b", "05-05"), "8a": _zone("8a", "04-25")}


class _Repo(_MergingRepo):
    def store(self, **fields: Any) -> None:
        self._sites["site_own"] = self._sites["site_own"].model_copy(update=fields)

    def create_site(self, site: Site) -> Site:
        self._sites["site_new"] = site.model_copy(update={"key": "site_new"})
        return self._sites["site_new"]


@pytest.fixture
def repo() -> _Repo:
    return _Repo()


@pytest.fixture
def client(repo: _Repo) -> Iterator[TestClient]:
    from app.main import app

    app.dependency_overrides[get_current_user] = lambda: User(_key="lead", email="lead@example.org", display_name="L")
    app.dependency_overrides[get_tenant_service] = _Tenants
    app.dependency_overrides[get_site_service] = lambda: SiteService(  # type: ignore[arg-type]
        repo, zone_catalog=_CATALOGUE.get
    )
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


#: What the GPS derivation stores.
_DERIVED: dict[str, Any] = {
    "climate_zone": "7b",
    "hardiness_zone": "7b",
    "hardiness_zone_source": "derived_gps",
    "hardiness_zone_resolved_at": _RESOLVED,
    "mean_annual_minimum_c": -13.1,
    "last_frost_date_avg": date(2026, 5, 5),
    "last_frost_date_source": "zone",
}


def _put(client: TestClient, **fields: Any) -> dict[str, Any]:
    response = client.put(f"{_SITES}/site_own", json={"name": "Garten", "type": "outdoor", **fields})
    assert response.status_code == 200, response.text
    return response.json()


def _zone_of(body: dict[str, Any]) -> tuple[str, str | None, str]:
    return body["climate_zone"], body["hardiness_zone"], body["hardiness_zone_source"]


@pytest.mark.parametrize(
    "sent",
    [{"climate_zone": "8a"}, {"hardiness_zone": "8a"}, {"climate_zone": "8a", "hardiness_zone": "7b"}],
    ids=["older client", "form", "whole object sent back with the other field changed"],
)
@pytest.mark.parametrize("source", ["derived_gps", "manual"], ids=["derived", "from v0013"])
def test_a_chosen_zone_replaces_the_stored_one(
    client: TestClient, repo: _Repo, source: str, sent: dict[str, str]
) -> None:
    repo.store(**_DERIVED | {"hardiness_zone_source": source})

    body = _put(client, **sent)

    assert _zone_of(body) == ("8a", "8a", "manual")
    # Both belong to a derived zone.
    assert (body["hardiness_zone_resolved_at"], body["mean_annual_minimum_c"]) == (None, None)
    assert (body["last_frost_date_avg"], body["last_frost_date_source"]) == (f"{_YEAR}-04-25", "zone")


def test_an_entered_frost_date_stays_when_the_zone_changes(client: TestClient, repo: _Repo) -> None:
    repo.store(**_DERIVED | {"last_frost_date_avg": date(2026, 4, 1), "last_frost_date_source": "manual"})

    body = _put(client, climate_zone="8a")

    assert body["hardiness_zone"] == "8a"
    assert (body["last_frost_date_avg"], body["last_frost_date_source"]) == ("2026-04-01", "manual")


@pytest.mark.parametrize(
    "sent",
    [{}, {"climate_zone": "7b"}, {"climate_zone": "7B "}, {"climate_zone": "7b", "hardiness_zone": "7b"}],
    ids=["left out", "sent back", "sent back in another spelling", "whole object sent back"],
)
def test_a_save_that_does_not_touch_the_zone_keeps_the_derived_one(
    client: TestClient, repo: _Repo, sent: dict[str, str]
) -> None:
    repo.store(**_DERIVED)

    body = _put(client, **sent)

    assert _zone_of(body) == ("7b", "7b", "derived_gps")
    assert body["hardiness_zone_resolved_at"] is not None
    assert body["mean_annual_minimum_c"] == -13.1
    assert (body["last_frost_date_avg"], body["last_frost_date_source"]) == ("2026-05-05", "zone")


@pytest.mark.parametrize("stored", ["7b", ""], ids=["in sync", "emptied before without effect"])
def test_the_form_clears_the_zone(client: TestClient, repo: _Repo, stored: str) -> None:
    repo.store(**_DERIVED | {"climate_zone": stored})

    body = _put(client, climate_zone="", hardiness_zone=None)

    # The state of a new site: the next derivation fills it again.
    assert _zone_of(body) == ("", None, "manual")
    assert (body["hardiness_zone_resolved_at"], body["mean_annual_minimum_c"]) == (None, None)
    assert (body["last_frost_date_avg"], body["last_frost_date_source"]) == (None, None)


def test_an_older_client_clears_the_zone(client: TestClient, repo: _Repo) -> None:
    repo.store(**_DERIVED)

    assert _zone_of(_put(client, climate_zone="")) == ("", None, "manual")


@pytest.mark.parametrize("stored", ["8a", "gemäßigt", ""], ids=["other label", "free text", "empty"])
def test_fields_that_already_differ_stay_until_somebody_changes_the_zone(
    client: TestClient, repo: _Repo, stored: str
) -> None:
    repo.store(**_DERIVED | {"climate_zone": stored})

    assert _zone_of(_put(client, climate_zone=stored)) == (stored, "7b", "derived_gps")
    assert _zone_of(_put(client, climate_zone=stored, hardiness_zone="7b")) == (stored, "7b", "derived_gps")
    assert _zone_of(_put(client)) == (stored, "7b", "derived_gps")


def test_the_form_can_choose_the_zone_that_was_chosen_before_without_effect(client: TestClient, repo: _Repo) -> None:
    repo.store(**_DERIVED | {"climate_zone": "8a"})

    assert _zone_of(_put(client, hardiness_zone="8a")) == ("8a", "8a", "manual")


@pytest.mark.parametrize("text", ["gemäßigt", "8", "USDA 7b", "14a", "0b"])
def test_free_text_never_becomes_a_zone_and_survives_one(client: TestClient, repo: _Repo, text: str) -> None:
    repo.store(**_DERIVED)

    assert _zone_of(_put(client, climate_zone=text)) == (text, "7b", "derived_gps")
    assert _zone_of(_put(client, hardiness_zone="8a")) == (text, "8a", "manual")


@pytest.mark.parametrize("label", ["8a", "8A", " 8a "])
@pytest.mark.parametrize("field", ["climate_zone", "hardiness_zone"])
def test_a_new_site_takes_the_chosen_zone(client: TestClient, field: str, label: str) -> None:
    response = client.post(_SITES, json={"name": "Neu", "type": "outdoor", field: label})

    assert response.status_code == 201, response.text
    body = response.json()
    assert _zone_of(body) == ("8a", "8a", "manual")
    # A manual zone is never derived, so nothing else would fill the date.
    assert (body["last_frost_date_avg"], body["last_frost_date_source"]) == (f"{_YEAR}-04-25", "zone")


@pytest.mark.parametrize("text", ["", "gemäßigt"])
def test_a_new_site_without_a_zone_has_none(client: TestClient, text: str) -> None:
    body = client.post(_SITES, json={"name": "Neu", "type": "outdoor", "climate_zone": text}).json()

    assert _zone_of(body) == (text, None, "manual")
    assert body["last_frost_date_avg"] is None


def test_a_new_site_keeps_an_entered_frost_date(client: TestClient) -> None:
    body = client.post(
        _SITES, json={"name": "Neu", "type": "outdoor", "climate_zone": "8a", "last_frost_date_avg": "2000-04-01"}
    ).json()

    assert (body["last_frost_date_avg"], body["last_frost_date_source"]) == ("2000-04-01", "manual")


def test_choosing_a_first_zone_fills_an_unset_frost_date(client: TestClient) -> None:
    body = _put(client, climate_zone="8a")

    assert (body["last_frost_date_avg"], body["last_frost_date_source"]) == (f"{_YEAR}-04-25", "zone")


@pytest.mark.parametrize(
    "sent",
    [{}, {"climate_zone": "8a"}, {"hardiness_zone": "8a"}],
    ids=["left out", "sent back", "chosen again"],
)
@pytest.mark.parametrize("stored", ["8a", "8A"])
def test_a_zone_only_the_form_field_holds_is_taken_over_with_its_dates(
    client: TestClient, repo: _Repo, stored: str, sent: dict[str, str]
) -> None:
    """Every site created in the form before the fix looks like this."""
    repo.store(climate_zone=stored, hardiness_zone=None)

    body = _put(client, **sent)

    assert _zone_of(body) == ("8a", "8a", "manual")
    assert (body["last_frost_date_avg"], body["last_frost_date_source"]) == (f"{_YEAR}-04-25", "zone")


@pytest.mark.parametrize("source", ["manual", None], ids=["entered", "unknown origin"])
def test_taking_a_zone_over_leaves_other_dates_alone(client: TestClient, repo: _Repo, source: str | None) -> None:
    repo.store(climate_zone="8a", last_frost_date_avg=date(2020, 4, 1), last_frost_date_source=source)

    body = _put(client, hardiness_zone="8a")

    assert (body["last_frost_date_avg"], body["last_frost_date_source"]) == ("2020-04-01", source)


def test_a_derived_zone_becomes_manual_by_clearing_and_choosing_it(client: TestClient, repo: _Repo) -> None:
    repo.store(**_DERIVED)

    _put(client, climate_zone="", hardiness_zone=None)

    assert _zone_of(_put(client, hardiness_zone="7b")) == ("7b", "7b", "manual")


@pytest.mark.parametrize("zone", ["14a", "0b", "99a", "7", "gemäßigt", ""])
@pytest.mark.parametrize("method", ["post", "put"])
def test_a_hardiness_zone_that_does_not_exist_is_refused(client: TestClient, method: str, zone: str) -> None:
    url = _SITES if method == "post" else f"{_SITES}/site_own"

    response = client.request(method, url, json={"name": "Garten", "type": "outdoor", "hardiness_zone": zone})

    assert response.status_code == 422, response.text


def test_a_stored_zone_outside_the_scale_stays_readable(client: TestClient, repo: _Repo) -> None:
    repo._sites["site_own"] = Site.model_validate(repo._sites["site_own"].model_dump() | {"hardiness_zone": "99a"})

    assert client.get(f"{_SITES}/site_own").json()["hardiness_zone"] == "99a"


_PROTECTED = ["indoor", "windowsill", "grow_tent"]
_OUTSIDE = ["outdoor", "greenhouse", "balcony"]
_SOUTH = [-33.9, 18.4]


@pytest.mark.parametrize(
    ("fields", "filled"),
    [
        *(({"type": site_type}, False) for site_type in _PROTECTED),
        *(({"type": site_type}, True) for site_type in _OUTSIDE),
        ({"type": "outdoor", "gps_coordinates": _SOUTH}, False),
    ],
    ids=[*_PROTECTED, *_OUTSIDE, "southern hemisphere"],
)
def test_only_a_site_the_zone_dates_describe_gets_them(
    client: TestClient, repo: _Repo, fields: dict[str, Any], filled: bool
) -> None:
    """The dates are those of the open garden in the north; the form hides them for the other types."""
    created = client.post(_SITES, json={"name": "Neu", "climate_zone": "8a", **fields}).json()
    repo.store(type=SiteType(fields["type"]), climate_zone="8a", gps_coordinates=fields.get("gps_coordinates"))
    saved = _put(client, **fields)

    for body in (created, saved):
        assert body["hardiness_zone"] == "8a"
        assert body["last_frost_date_source"] == ("zone" if filled else None)
        assert (body["last_frost_date_avg"] is not None) is filled


def test_a_site_moved_outside_gets_the_dates_of_its_zone(client: TestClient, repo: _Repo) -> None:
    repo.store(type=SiteType.INDOOR, climate_zone="8a", hardiness_zone="8a")

    body = _put(client, type="balcony")

    assert (body["last_frost_date_avg"], body["last_frost_date_source"]) == (f"{_YEAR}-04-25", "zone")


@pytest.mark.parametrize("fields", [{"type": "grow_tent"}, {"gps_coordinates": _SOUTH}], ids=["inside", "south"])
@pytest.mark.parametrize("source", ["zone", "manual", None])
def test_a_site_moved_away_loses_only_the_dates_of_its_zone(
    client: TestClient, repo: _Repo, source: str | None, fields: dict[str, Any]
) -> None:
    repo.store(**_DERIVED | {"type": SiteType.OUTDOOR, "last_frost_date_source": source})

    body = _put(client, **fields)

    assert body["last_frost_date_avg"] == (None if source == "zone" else "2026-05-05")
    assert body["last_frost_date_source"] == (None if source == "zone" else source)


def test_a_cleared_date_inside_stays_empty(client: TestClient, repo: _Repo) -> None:
    repo.store(**_DERIVED | {"type": SiteType.INDOOR, "last_frost_date_source": "manual"})

    assert _put(client, type="indoor", last_frost_date_avg=None)["last_frost_date_avg"] is None
