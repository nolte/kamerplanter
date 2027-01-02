"""F-29 review L3 — a PUT body without a lead-only soil-water key does not write that field at all.

``PUT /sites/{key}`` without ``soil_water_capacity_default_mm_per_dm`` and ``PUT /locations/{key}`` without
``rain_exposed`` keep the stored value. Writing the value the service read back would overwrite a change the lead
made between that read and the write (a grower's edit racing the lead's). So the service hands the repository the
instruction to leave the column alone: ``write_soil_water_capacity_default=False`` for the site (the repository then
names it ``untouched``, pinned in ``tests/unit/data_access/arango/test_site_repository_soil_water_default.py``), and
``rain_exposed`` among the location's ``untouched`` columns (the repository leaves those out of the written document,
pinned below and in ``test_site_repository_location_update_untouched.py``).
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.common.enums import TenantRole
from app.data_access.arango.site_repository import ArangoSiteRepository
from app.domain.models.site import Location, Site
from app.domain.services.site_service import LOCATION_FIELDS_KEPT_ON_EDIT, SiteService

OWN = "t1"
_FIELD = "soil_water_capacity_default_mm_per_dm"
#: The rest of the write of an edit that does not change the hardiness zone (#3517).
_ZONE_LEFT_ALONE = {
    "cleared": (),
    "untouched": (
        "hardiness_zone",
        "hardiness_zone_source",
        "hardiness_zone_resolved_at",
        "mean_annual_minimum_c",
        "climate_zone",
    ),
}


def _stored_site() -> Site:
    return Site(_key="s1", name="Garten", type="outdoor", tenant_key=OWN, **{_FIELD: 8.0})


def _stored_location() -> Location:
    return Location(_key="loc1", name="Beet", site_key="s1", area_m2=2.0, rain_exposed=True)


@pytest.fixture
def repo() -> MagicMock:
    fake = MagicMock()
    fake.get_site_or_raise.return_value = _stored_site()
    fake.get_site_by_key.return_value = _stored_site()
    fake.get_location_or_raise.return_value = _stored_location()
    fake.get_location_by_key.return_value = _stored_location()
    fake.update_site.side_effect = lambda key, site, **_: site
    fake.update_location.side_effect = lambda key, location, **_: location
    return fake


class TestSite:
    def test_a_body_without_the_key_tells_the_repository_not_to_write_it(self, repo: MagicMock) -> None:
        body = Site(name="Garten 2", type="outdoor")

        SiteService(repo).update_site(
            "s1", body, tenant_key=OWN, role=TenantRole.GROWER, keep_soil_water_capacity_default=True
        )

        assert repo.update_site.call_args.kwargs == {"write_soil_water_capacity_default": False, **_ZONE_LEFT_ALONE}

    @pytest.mark.parametrize("value", [12.5, None], ids=["set", "clear"])
    def test_a_body_with_the_key_writes_it(self, repo: MagicMock, value: float | None) -> None:
        body = Site(name="Garten", type="outdoor", **{_FIELD: value})

        SiteService(repo).update_site("s1", body, tenant_key=OWN, role=TenantRole.LEAD)

        assert repo.update_site.call_args.kwargs == {"write_soil_water_capacity_default": True, **_ZONE_LEFT_ALONE}
        assert repo.update_site.call_args.args[1].soil_water_capacity_default_mm_per_dm == value

    @pytest.mark.parametrize("role", [TenantRole.GROWER, TenantRole.VIEWER, None], ids=["grower", "viewer", "none"])
    def test_below_the_lead_the_sent_stored_value_is_never_written(
        self, repo: MagicMock, role: TenantRole | None
    ) -> None:
        """Security review: the unchanged copy passes the gate, but writing it would revert a parallel lead change."""
        body = Site(name="Garten 2", type="outdoor", **{_FIELD: 8.0})

        SiteService(repo).update_site("s1", body, tenant_key=OWN, role=role)

        assert repo.update_site.call_args.kwargs == {"write_soil_water_capacity_default": False, **_ZONE_LEFT_ALONE}


class TestLocation:
    def _put(
        self,
        repo: MagicMock,
        *,
        keep: bool,
        rain_exposed: bool | None = None,
        role: TenantRole | None = TenantRole.LEAD,
    ) -> None:
        body = Location(name="Beet", site_key="s1", area_m2=3.0, rain_exposed=rain_exposed)
        SiteService(repo).update_location("loc1", body, tenant_key=OWN, role=role, keep_rain_exposed=keep)

    def test_a_body_without_the_key_leaves_it_untouched(self, repo: MagicMock) -> None:
        self._put(repo, keep=True)

        assert "rain_exposed" in repo.update_location.call_args.kwargs["untouched"]

    def test_a_body_with_the_key_writes_it(self, repo: MagicMock) -> None:
        self._put(repo, keep=False, rain_exposed=None)

        assert "rain_exposed" not in repo.update_location.call_args.kwargs["untouched"]
        assert repo.update_location.call_args.args[1].rain_exposed is None

    @pytest.mark.parametrize("role", [TenantRole.GROWER, TenantRole.VIEWER, None], ids=["grower", "viewer", "none"])
    def test_below_the_lead_the_sent_stored_value_is_never_written(
        self, repo: MagicMock, role: TenantRole | None
    ) -> None:
        """Security review: the unchanged copy passes the gate, but writing it would revert a parallel lead change."""
        self._put(repo, keep=False, rain_exposed=True, role=role)

        assert "rain_exposed" in repo.update_location.call_args.kwargs["untouched"]


def test_the_repository_leaves_an_untouched_rain_override_out_of_the_written_document() -> None:
    db = MagicMock()
    db.collection.return_value.update.return_value = {
        "new": {"_key": "loc1", "name": "Beet", "site_key": "s1", "area_m2": 2.0}
    }
    db.begin_transaction.return_value.collection = db.collection
    location = Location(name="Beet", site_key="s1", area_m2=3.0, rain_exposed=True)

    ArangoSiteRepository(db).update_location(
        "loc1", location, untouched=(*LOCATION_FIELDS_KEPT_ON_EDIT, "rain_exposed")
    )

    assert "rain_exposed" not in db.collection.return_value.update.call_args.args[0]
