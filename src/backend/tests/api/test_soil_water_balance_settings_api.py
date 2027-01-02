"""F-29 acceptance-8 and -10 — the two soil-water settings are the lead's (REQ-037 v1.6 Autorisierung).

``Site.soil_water_capacity_default_mm_per_dm`` (1-30 mm/dm, no preset) and ``Location.rain_exposed`` (``null`` = the
site type's default) through the deployed ``app.main`` app, the real ``get_current_tenant`` / ``require_permission``,
the real ``SiteService`` and a repository double that keep what each write stores.

* a lead sets, changes and clears them;
* a grower who sets, changes or clears them gets 403 — and nothing is written;
* a grower whose body carries the stored value unchanged (a form posting every field back) is not refused;
* a body without the key keeps the stored value.

``PATCH /locations/{key}`` runs the same gate in ``GardenResourceService.patch_location``; it is pinned in
``tests/unit/domain/services/test_garden_resource_service.py`` (``TestTheRainOverride``).
"""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.common.auth import get_current_user
from app.common.dependencies import get_site_service, get_tenant_service
from app.common.enums import TenantRole
from app.domain.models.user import User
from app.domain.services.site_service import SiteService
from tests.api.test_location_and_slot_references_api import _Tenants as _LeadTenants
from tests.api.test_site_thresholds_api import _Repo as _SiteRepo
from tests.unit.domain.services.test_site_service_location_tenant import OWN

_BASE = "/api/v1/t/own"
_FIELD = "soil_water_capacity_default_mm_per_dm"


class _Repo(_SiteRepo):
    """Keeps sites (merge mode with the capacity default written as given) and locations (full replace)."""

    def __init__(self) -> None:
        super().__init__()
        self.site_writes = 0
        self.location_writes = 0

    def update_site(self, key, site, *, write_soil_water_capacity_default=False, **_options):  # noqa: ANN001, ANN201
        """Like ``ArangoSiteRepository.update_site``: without the flag the capacity default is not written."""
        self.site_writes += 1
        before = self._sites.get(key)
        stored = super().update_site(key, site, write_soil_water_capacity_default=write_soil_water_capacity_default)
        if not write_soil_water_capacity_default and before is not None:
            stored = stored.model_copy(update={_FIELD: before.soil_water_capacity_default_mm_per_dm})
            self._sites[key] = stored
        return stored

    def create_site(self, site):  # noqa: ANN001, ANN201
        self.site_writes += 1
        return super().create_site(site)

    def update_location(self, key, location, *, untouched=(), **_write_options):  # noqa: ANN001, ANN201
        """Like ``ArangoSiteRepository.update_location``: an ``untouched`` column keeps its stored value."""
        self.location_writes += 1
        before = self._locations.get(key)
        kept = {name: getattr(before, name) for name in untouched} if before is not None else {}
        stored = location.model_copy(update={"key": key, **kept})
        self._locations[key] = stored
        return stored

    def create_location(self, location):  # noqa: ANN001, ANN201
        self.location_writes += 1
        stored = location.model_copy(update={"key": "loc_new"})
        self._locations["loc_new"] = stored
        return stored

    def site_has_location_name(self, *_args: Any, **_kwargs: Any) -> bool:
        return False


class _Tenants(_LeadTenants):
    role = TenantRole.LEAD

    def get_membership(self, user_key: str, tenant_key: str) -> SimpleNamespace | None:
        return SimpleNamespace(role=self.role, admin_scopes=[], is_active=True) if tenant_key == OWN else None


@pytest.fixture
def repo() -> _Repo:
    return _Repo()


@pytest.fixture
def as_role(repo: _Repo) -> Iterator[Any]:
    from app.main import app

    def _client(role: TenantRole) -> TestClient:
        tenants = type("_RoleTenants", (_Tenants,), {"role": role})
        app.dependency_overrides[get_current_user] = lambda: User(_key="u", email="u@example.org", display_name="U")
        app.dependency_overrides[get_tenant_service] = tenants
        app.dependency_overrides[get_site_service] = lambda: SiteService(repo)  # type: ignore[arg-type]
        return TestClient(app)

    try:
        yield _client
    finally:
        app.dependency_overrides.clear()


def _put_site(client: TestClient, **fields: Any):  # noqa: ANN202
    return client.put(f"{_BASE}/sites/site_own", json={"name": "Zuhause", "type": "outdoor", **fields})


def _put_location(client: TestClient, **fields: Any):  # noqa: ANN202
    body = {"name": "Beet A", "site_key": "site_own", "area_m2": 2.0} | fields
    return client.put(f"{_BASE}/locations/loc_own", json=body)


def _stored_site(repo: _Repo) -> Any:
    return repo._sites["site_own"]


# ── acceptance-8: the site default ───────────────────────────────────────────────


class TestSiteDefault:
    def test_a_lead_sets_changes_and_clears_it(self, as_role, repo: _Repo) -> None:  # noqa: ANN001
        lead = as_role(TenantRole.LEAD)

        response = _put_site(lead, **{_FIELD: 12.5})
        assert (response.status_code, response.json()[_FIELD]) == (200, 12.5)
        assert _stored_site(repo).soil_water_capacity_default_mm_per_dm == 12.5

        assert _put_site(lead, **{_FIELD: 20}).json()[_FIELD] == 20.0

        response = _put_site(lead, **{_FIELD: None})
        assert (response.status_code, response.json()[_FIELD]) == (200, None)
        assert _stored_site(repo).soil_water_capacity_default_mm_per_dm is None

    def test_a_body_without_the_key_keeps_it(self, as_role, repo: _Repo) -> None:  # noqa: ANN001
        lead = as_role(TenantRole.LEAD)
        _put_site(lead, **{_FIELD: 12.5})
        assert _put_site(lead, name="Garten").json()[_FIELD] == 12.5

    @pytest.mark.parametrize("value", [12.5, None], ids=["set", "clear"])
    def test_a_grower_who_changes_it_gets_403_and_nothing_is_written(self, as_role, repo: _Repo, value) -> None:  # noqa: ANN001
        _put_site(as_role(TenantRole.LEAD), **{_FIELD: 8.0})
        writes = repo.site_writes

        response = _put_site(as_role(TenantRole.GROWER), **{_FIELD: value})

        assert response.status_code == 403
        assert response.json()["error_code"] == "FORBIDDEN"
        assert repo.site_writes == writes
        assert _stored_site(repo).soil_water_capacity_default_mm_per_dm == 8.0

    def test_a_grower_who_sends_the_stored_value_is_not_refused(self, as_role, repo: _Repo) -> None:  # noqa: ANN001
        _put_site(as_role(TenantRole.LEAD), **{_FIELD: 8.0})
        grower = as_role(TenantRole.GROWER)

        assert _put_site(grower, name="Garten", **{_FIELD: 8.0}).status_code == 200
        assert _put_site(grower, name="Garten 2").status_code == 200  # the key left out
        assert _stored_site(repo).soil_water_capacity_default_mm_per_dm == 8.0

    def test_a_grower_creates_a_site_without_it_but_not_with_it(self, as_role) -> None:  # noqa: ANN001
        grower = as_role(TenantRole.GROWER)
        assert grower.post(f"{_BASE}/sites", json={"name": "Neu", "type": "outdoor"}).status_code == 201
        refused = grower.post(f"{_BASE}/sites", json={"name": "Neu", "type": "outdoor", _FIELD: 10})
        assert refused.status_code == 403

    def test_a_lead_creates_a_site_with_it(self, as_role) -> None:  # noqa: ANN001
        response = as_role(TenantRole.LEAD).post(f"{_BASE}/sites", json={"name": "Neu", "type": "outdoor", _FIELD: 10})
        assert (response.status_code, response.json()[_FIELD]) == (201, 10.0)

    @pytest.mark.parametrize("value", [0.5, 30.5, 0])
    def test_outside_one_to_thirty_is_422(self, as_role, value) -> None:  # noqa: ANN001
        assert _put_site(as_role(TenantRole.LEAD), **{_FIELD: value}).status_code == 422

    @pytest.mark.parametrize("value", ["12", True], ids=["string", "bool"])
    def test_a_lax_number_is_422_and_nothing_is_written(self, as_role, repo: _Repo, value) -> None:  # noqa: ANN001
        """Security review: the default is a strict number - no string, no bool coerced to one."""
        lead = as_role(TenantRole.LEAD)
        writes = repo.site_writes
        assert _put_site(lead, **{_FIELD: value}).status_code == 422
        refused = lead.post(f"{_BASE}/sites", json={"name": "Neu", "type": "outdoor", _FIELD: value})
        assert refused.status_code == 422
        assert repo.site_writes == writes


# ── acceptance-10: the rain override of a location ───────────────────────────────


class TestRainOverride:
    def test_a_lead_sets_and_clears_it_with_put(self, as_role, repo: _Repo) -> None:  # noqa: ANN001
        lead = as_role(TenantRole.LEAD)
        response = _put_location(lead, rain_exposed=True)
        assert (response.status_code, response.json()["rain_exposed"]) == (200, True)

        assert _put_location(lead, rain_exposed=False).json()["rain_exposed"] is False

        response = _put_location(lead, rain_exposed=None)
        assert (response.status_code, response.json()["rain_exposed"]) == (200, None)
        assert repo._locations["loc_own"].rain_exposed is None

    def test_a_put_without_the_key_keeps_it(self, as_role, repo: _Repo) -> None:  # noqa: ANN001
        lead = as_role(TenantRole.LEAD)
        _put_location(lead, rain_exposed=False)
        assert _put_location(lead, area_m2=3.0).json()["rain_exposed"] is False

    @pytest.mark.parametrize("value", [True, None], ids=["set", "clear"])
    def test_a_grower_who_changes_it_with_put_gets_403(self, as_role, repo: _Repo, value) -> None:  # noqa: ANN001
        _put_location(as_role(TenantRole.LEAD), rain_exposed=False)
        writes = repo.location_writes

        response = _put_location(as_role(TenantRole.GROWER), rain_exposed=value)

        assert response.status_code == 403
        assert repo.location_writes == writes
        assert repo._locations["loc_own"].rain_exposed is False

    def test_a_grower_who_sends_the_stored_value_with_put_is_not_refused(self, as_role, repo: _Repo) -> None:  # noqa: ANN001
        _put_location(as_role(TenantRole.LEAD), rain_exposed=False)
        grower = as_role(TenantRole.GROWER)
        assert _put_location(grower, area_m2=3.0, rain_exposed=False).status_code == 200
        assert _put_location(grower, area_m2=4.0).status_code == 200

    @pytest.mark.parametrize("value", ["yes", 1, "true"], ids=["word", "int", "string-true"])
    def test_a_lax_boolean_is_422_and_nothing_is_written(self, as_role, repo: _Repo, value) -> None:  # noqa: ANN001
        """Security review: ``rain_exposed`` is strict - a lax ``"yes"`` or ``1`` is no silent ``true``."""
        lead = as_role(TenantRole.LEAD)
        writes = repo.location_writes
        assert _put_location(lead, rain_exposed=value).status_code == 422
        refused = lead.post(
            f"{_BASE}/locations",
            json={"name": "Frühbeet", "site_key": "site_own", "area_m2": 1.0, "rain_exposed": value},
        )
        assert refused.status_code == 422
        assert repo.location_writes == writes

    def test_a_grower_who_sends_the_stored_value_does_not_write_it(self, as_role, repo: _Repo) -> None:  # noqa: ANN001
        """Security review: below the lead the unchanged copy is left out of the write (``untouched``)."""
        _put_location(as_role(TenantRole.LEAD), rain_exposed=False)
        stored = repo._locations["loc_own"]
        repo._locations["loc_own"] = stored.model_copy(update={"rain_exposed": True})  # the lead's change since
        _put_location(as_role(TenantRole.GROWER), area_m2=3.0, rain_exposed=True)
        assert repo._locations["loc_own"].rain_exposed is True

    def test_a_grower_create_with_the_override_is_403(self, as_role) -> None:  # noqa: ANN001
        response = as_role(TenantRole.GROWER).post(
            f"{_BASE}/locations",
            json={"name": "Frühbeet", "site_key": "site_own", "area_m2": 1.0, "rain_exposed": True},
        )
        assert response.status_code == 403
