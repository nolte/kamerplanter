"""REQ-015-A §4 (#3467) — a site's frost dates: entering, keeping, clearing, and what the zone job may write."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import FrostTolerance
from app.data_access.arango.site_repository import ArangoSiteRepository
from app.domain.engines.calendar_aggregation_engine import CalendarAggregationEngine
from app.domain.engines.sowing_calendar_engine import FrostConfig, SowingCalendarEngine, SpeciesData
from app.domain.models.hardiness_zone import HardinessZone
from app.domain.models.site import Site
from app.domain.models.weather import ClimateNormal
from app.domain.services.calendar_service import CalendarService
from app.domain.services.hardiness_zone_service import HardinessZoneService
from app.domain.services.site_service import SiteService

OWN = "t1"
_THIS_YEAR = datetime.now(UTC).year

_ZONE = HardinessZone(
    zone="7a",
    zone_number=7,
    subzone="a",
    temp_min_c=-17.8,
    temp_max_c=-15.0,
    temp_min_f=0.0,
    temp_max_f=5.0,
    description_de="Testzone",
    typical_last_frost_md="05-08",
    typical_first_frost_md="10-15",
)
_COLD_ZONE = _ZONE.model_copy(update={"zone": "5a", "typical_last_frost_md": "05-25"})


def _site(**fields: Any) -> Site:
    return Site(**{"_key": "s1", "tenant_key": OWN, "name": "Garten", "type": "outdoor", **fields})


class _Repo:
    def __init__(self, stored: Site) -> None:
        self.stored = stored
        self.written: Site | None = None
        self.cleared: tuple[str, ...] = ()

    def get_site_or_raise(self, key: str) -> Site:
        return self.stored

    def create_site(self, site: Site) -> Site:
        return site

    def update_site(self, key: str, site: Site, *, cleared: tuple[str, ...] = (), **_options: Any) -> Site:
        self.written, self.cleared = site, tuple(cleared)
        return site


def _edit(stored: Site, sent: set[str], **body: Any) -> _Repo:
    repo = _Repo(stored)
    service = SiteService(repo, zone_catalog={"7a": _ZONE, "5a": _COLD_ZONE}.get)  # type: ignore[arg-type]
    site = Site(**{"name": "Garten", "type": "outdoor", "hardiness_zone": stored.hardiness_zone, **body})
    service.update_site("s1", site, tenant_key=OWN, frost_dates_sent=sent)
    assert repo.written is not None
    return repo


class TestSiteEdit:
    def test_an_entered_date_is_marked_as_entered(self) -> None:
        repo = _edit(_site(), {"last_frost_date_avg"}, last_frost_date_avg=date(2000, 5, 3))

        assert repo.written.last_frost_date_avg == date(2000, 5, 3)
        assert repo.written.last_frost_date_source == "manual"
        assert repo.cleared == ()

    def test_a_date_the_body_left_out_is_not_written(self) -> None:
        stored = _site(last_frost_date_avg=date(2026, 5, 8), last_frost_date_source="zone")

        repo = _edit(stored, set())

        # ``None`` is dropped by the repository's merge, so the stored date and its origin stay.
        assert repo.written.last_frost_date_avg is None
        assert repo.written.last_frost_date_source is None
        assert repo.cleared == ()

    def test_the_unchanged_zone_value_does_not_become_an_entered_one(self) -> None:
        stored = _site(last_frost_date_avg=date(2026, 5, 8), last_frost_date_source="zone")

        repo = _edit(stored, {"last_frost_date_avg"}, last_frost_date_avg=date(2000, 5, 8))

        assert repo.written.last_frost_date_source is None
        assert repo.written.last_frost_date_avg is None

    def test_clearing_returns_to_the_zone_value(self) -> None:
        stored = _site(hardiness_zone="7a", last_frost_date_avg=date(2000, 4, 1), last_frost_date_source="manual")

        repo = _edit(stored, {"last_frost_date_avg"})

        assert repo.written.last_frost_date_avg == date(_THIS_YEAR, 5, 8)
        assert repo.written.last_frost_date_source == "zone"
        assert repo.cleared == ()

    def test_clearing_uses_the_zone_chosen_in_the_form_when_none_was_derived(self) -> None:
        stored = _site(first_frost_date_avg=date(2000, 9, 1), first_frost_date_source="manual")

        repo = _edit(stored, {"first_frost_date_avg"}, climate_zone="7a")

        assert repo.written.first_frost_date_avg == date(_THIS_YEAR, 10, 15)

    @pytest.mark.parametrize("climate_zone", ["", "gemäßigt", "3b"])
    def test_clearing_without_a_zone_value_nulls_date_and_origin(self, climate_zone: str) -> None:
        stored = _site(last_frost_date_avg=date(2000, 4, 1), last_frost_date_source="manual")

        repo = _edit(stored, {"last_frost_date_avg"}, climate_zone=climate_zone)

        assert repo.written.last_frost_date_avg is None
        assert set(repo.cleared) == {"last_frost_date_avg", "last_frost_date_source"}

    @pytest.mark.parametrize("label", ["climate_zone", "hardiness_zone"])
    @pytest.mark.parametrize("sent", [set(), {"last_frost_date_avg"}], ids=["left out", "sent back"])
    def test_a_zone_date_follows_an_edited_zone_label(self, label: str, sent: set[str]) -> None:
        # Left behind, the date would match no zone any more and the job would take it for an entered one.
        stored = _site(**{label: "5a"}, last_frost_date_avg=date(2026, 5, 25), last_frost_date_source="zone")
        body = {"last_frost_date_avg": date(2000, 5, 25)} if sent else {}

        repo = _edit(stored, sent, **{label: "7a"}, **body)

        assert repo.written.last_frost_date_avg == date(_THIS_YEAR, 5, 8)
        assert repo.written.last_frost_date_source == "zone"

    def test_a_zone_date_goes_with_a_label_that_has_no_value(self) -> None:
        stored = _site(climate_zone="5a", last_frost_date_avg=date(2026, 5, 25), last_frost_date_source="zone")

        repo = _edit(stored, set(), climate_zone="")

        # Unset, so the assumption applies and the next zone fills it.
        assert set(repo.cleared) == {"last_frost_date_avg", "last_frost_date_source"}

    @pytest.mark.parametrize(
        ("day", "source"), [(25, "manual"), (25, None), (20, "zone")], ids=["entered", "unknown origin", "older image"]
    )
    def test_other_dates_ignore_an_edited_zone_label(self, day: int, source: str | None) -> None:
        stored = _site(climate_zone="5a", last_frost_date_avg=date(2026, 5, day), last_frost_date_source=source)

        repo = _edit(stored, set(), climate_zone="7a")

        assert (repo.written.last_frost_date_avg, repo.cleared) == (None, ())

    def test_the_ice_saints_have_no_zone_value(self) -> None:
        stored = _site(hardiness_zone="7a", eisheilige_date=date(2000, 5, 11))

        repo = _edit(stored, {"eisheilige_date"})

        assert repo.cleared == ("eisheilige_date",)

    def test_null_for_a_date_that_was_never_stored_writes_nothing(self) -> None:
        repo = _edit(_site(hardiness_zone="7a"), {"last_frost_date_avg", "eisheilige_date"})

        assert repo.written.last_frost_date_avg is None
        assert repo.cleared == ()

    def test_a_new_site_marks_only_the_dates_it_got(self) -> None:
        service = SiteService(_Repo(_site()))  # type: ignore[arg-type]

        created = service.create_site(_site(last_frost_date_avg=date(2000, 5, 3)))

        assert created.last_frost_date_source == "manual"
        assert created.first_frost_date_source is None


class TestRepository:
    def _write(self, **options: Any) -> dict[str, Any]:
        db = MagicMock()
        db.collection.return_value.update.return_value = {"new": {"_key": "s1", "name": "Garten"}}
        ArangoSiteRepository(db).update_site("s1", Site(name="Garten"), **options)
        return db.collection.return_value.update.call_args.args[0]

    def test_a_cleared_field_is_stored_as_null(self) -> None:
        assert self._write(cleared=("last_frost_date_avg",))["last_frost_date_avg"] is None

    def test_other_unset_fields_are_not_part_of_the_write(self) -> None:
        assert "first_frost_date_avg" not in self._write(cleared=("last_frost_date_avg",))

    def test_an_unknown_field_is_refused(self) -> None:
        with pytest.raises(AttributeError):
            self._write(cleared=("last_frost",))


class TestZoneResolution:
    def _resolve(self, *reads: Site) -> Site:
        site_repo = MagicMock()
        site_repo.get_site_by_key.side_effect = [*reads, reads[-1]][:2]
        site_repo.update_site.side_effect = lambda key, updated: updated
        climate_repo = MagicMock()
        climate_repo.get_by_site.return_value = [
            ClimateNormal(
                site_key="s1",
                tenant_key=OWN,
                source="nasa-power",
                fetched_at=datetime.now(tz=UTC),
                coldest_month_min_c=-17.0,
                monthly_temp_min_c=[-17.0] * 12,
            )
        ]
        zone_repo = MagicMock()
        zone_repo.get_by_zone.side_effect = lambda zone: _COLD_ZONE if zone == "5a" else _ZONE
        service = HardinessZoneService(zone_repo=zone_repo, site_repo=site_repo, climate_normal_repo=climate_repo)
        return service.resolve_for_site("s1", tenant_key=OWN)

    def test_an_unset_date_is_filled_and_marked(self) -> None:
        result = self._resolve(_site())

        assert result.last_frost_date_avg == date(_THIS_YEAR, 5, 8)
        assert result.last_frost_date_source == "zone"

    @pytest.mark.parametrize("source", ["manual", None], ids=["entered", "unknown origin"])
    def test_an_entered_date_and_one_of_unknown_origin_stay(self, source: str | None) -> None:
        stored = date(2020, 4, 1)

        result = self._resolve(_site(last_frost_date_avg=stored, last_frost_date_source=source))

        assert result.last_frost_date_avg == stored
        assert result.last_frost_date_source == source

    def test_an_earlier_zone_value_follows_the_zone(self) -> None:
        result = self._resolve(
            _site(
                hardiness_zone="5a",
                hardiness_zone_source="derived_gps",
                last_frost_date_avg=date(2025, 5, 25),
                last_frost_date_source="zone",
            )
        )

        assert result.last_frost_date_avg == date(_THIS_YEAR, 5, 8)

    @pytest.mark.parametrize("zone", ["7a", None], ids=["same zone", "no zone"])
    def test_a_zone_date_that_is_not_the_value_of_its_zone_was_edited_and_stays(self, zone: str | None) -> None:
        # An older image edits the date but does not know the origin field, so ``zone`` is left beside it.
        edited = _site(
            hardiness_zone=zone,
            hardiness_zone_source="derived_gps",
            last_frost_date_avg=date(2026, 4, 20),
            last_frost_date_source="zone",
        )

        assert self._resolve(edited).last_frost_date_avg == date(2026, 4, 20)

    def test_a_date_entered_while_the_climate_data_was_fetched_stays(self) -> None:
        entered = _site(last_frost_date_avg=date(2000, 4, 20), last_frost_date_source="manual")

        result = self._resolve(_site(), entered)

        assert result.last_frost_date_avg == date(2000, 4, 20)


class TestCalendarFrostConfig:
    def _config(self, site: Site | None) -> FrostConfig:
        sites = MagicMock()
        sites.get_site_by_key.return_value = site
        service = CalendarService(MagicMock(), CalendarAggregationEngine(), MagicMock(), site_repo=sites)
        _entries, frost = service.get_sowing_calendar("s1" if site else None, 2027, tenant_key=OWN)
        return frost

    @pytest.mark.parametrize("site", [None, _site()], ids=["no site", "site without dates"])
    def test_nothing_stored_assumes_the_fifteenth_of_may(self, site: Site | None) -> None:
        frost = self._config(site)

        assert frost.last_frost_date == date(2027, 5, 15)
        assert frost.eisheilige_date == date(2027, 5, 15)
        assert (frost.last_frost_source, frost.eisheilige_assumed) == ("default", True)

    @pytest.mark.parametrize("site_type", ["greenhouse", "indoor", "windowsill", "grow_tent"])
    def test_a_protected_site_keeps_the_earlier_assumption(self, site_type: str) -> None:
        frost = self._config(_site(type=site_type))

        assert (frost.last_frost_date, frost.last_frost_source) == (date(2027, 5, 1), "default")
        species = SpeciesData(
            key="sp",
            scientific_name="Testus",
            frost_sensitivity=FrostTolerance.SENSITIVE,
            sowing_indoor_weeks_before_last_frost=8,
            sowing_outdoor_after_last_frost_days=14,
        )
        (entry,) = SowingCalendarEngine().build_calendar([species], frost, 2027)
        first = {bar.phase: bar.start_date for bar in reversed(entry.bars)}
        # Before #3467: 6 March and 16 May. Never later than that.
        assert first["indoor_sowing"] == date(2027, 3, 6)
        assert first["outdoor_planting"] == date(2027, 5, 15)

    @pytest.mark.parametrize(("stored", "shown"), [("manual", "manual"), ("zone", "zone"), (None, "unknown")])
    def test_a_stored_date_names_its_origin(self, stored: str | None, shown: str) -> None:
        frost = self._config(
            _site(
                last_frost_date_avg=date(2000, 4, 20),
                last_frost_date_source=stored,
                eisheilige_date=date(2000, 5, 13),
            )
        )

        assert frost.last_frost_date == date(2027, 4, 20)
        assert (frost.last_frost_source, frost.eisheilige_assumed) == (shown, False)

    @pytest.mark.parametrize(
        ("site_type", "protected"),
        [
            ("outdoor", False),
            ("balcony", False),
            ("greenhouse", True),
            ("indoor", True),
            ("windowsill", True),
            ("grow_tent", True),
        ],
    )
    def test_only_open_sites_fall_under_the_frost_rule(self, site_type: str, protected: bool) -> None:
        assert self._config(_site(type=site_type)).protected_site is protected

    def test_a_southern_site_is_recognised_by_its_latitude(self) -> None:
        assert self._config(_site(gps_coordinates=(-33.9, 18.4))).southern_hemisphere is True
        assert self._config(_site(gps_coordinates=(52.5, 13.4))).southern_hemisphere is False
