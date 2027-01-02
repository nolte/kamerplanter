"""#3517 — a chosen hardiness zone in ArangoDB: what is nulled, what is merged, and the ``located_in_zone`` edge."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from arango import ArangoClient
from arango.database import StandardDatabase

from app.data_access.arango import collections as col
from app.data_access.arango.hardiness_zone_repository import ArangoHardinessZoneRepository
from app.data_access.arango.site_repository import ArangoSiteRepository
from app.domain.models.site import Site
from app.domain.services.site_service import SiteService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("site_zone_from_form")
TENANT = "ten_a"
_YEAR = datetime.now(UTC).year


@pytest.fixture(scope="module")
def database() -> Iterator[StandardDatabase]:
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    col.ensure_collections(db)
    for zone, last_frost in (("7b", "05-05"), ("8a", "04-25")):
        db.collection(col.HARDINESS_ZONES).insert(
            {
                "_key": zone,
                "zone": zone,
                "zone_number": int(zone[0]),
                "subzone": zone[1],
                "temp_min_c": -15.0,
                "temp_max_c": -12.2,
                "temp_min_f": 5.0,
                "temp_max_f": 10.0,
                "description_de": "Testzone",
                "typical_last_frost_md": last_frost,
            }
        )
    yield db
    system.delete_database(TEST_DATABASE)
    client.close()


@pytest.fixture
def db(database: StandardDatabase) -> StandardDatabase:
    for name in (col.SITES, col.LOCATED_IN_ZONE):
        database.collection(name).truncate()
    for key in ("derived", "other"):
        database.collection(col.SITES).insert(
            {
                "_key": key,
                "tenant_key": TENANT,
                "name": key,
                "type": "outdoor",
                "climate_zone": "7b",
                "hardiness_zone": "7b",
                "hardiness_zone_source": "derived_gps",
                "hardiness_zone_resolved_at": "2026-10-01T05:00:00+00:00",
                "mean_annual_minimum_c": -13.1,
                "last_frost_date_avg": "2026-05-05",
                "last_frost_date_source": "zone",
            }
        )
        database.collection(col.LOCATED_IN_ZONE).insert(
            {"_from": f"{col.SITES}/{key}", "_to": f"{col.HARDINESS_ZONES}/7b", "source": "derived_gps"}
        )
    return database


@pytest.fixture
def service(db: StandardDatabase) -> SiteService:
    zones = ArangoHardinessZoneRepository(db)
    return SiteService(ArangoSiteRepository(db), zone_catalog=zones.get_by_zone, zone_assignments=zones)


def _edges(db: StandardDatabase, key: str) -> list[tuple[str, str]]:
    return [(e["_to"].split("/")[1], e["source"]) for e in db.collection(col.LOCATED_IN_ZONE).find({"_from": key})]


def _edit(service: SiteService, **fields: Any) -> None:
    site = Site(name="Garten", type="outdoor", **fields)
    service.update_site("derived", site, tenant_key=TENANT, zone_fields_sent=set(fields))


def test_a_chosen_zone_is_stored_with_its_edge(db: StandardDatabase, service: SiteService) -> None:
    _edit(service, climate_zone="8a")

    stored = db.collection(col.SITES).get("derived")
    assert (stored["climate_zone"], stored["hardiness_zone"], stored["hardiness_zone_source"]) == ("8a", "8a", "manual")
    assert (stored["hardiness_zone_resolved_at"], stored["mean_annual_minimum_c"]) == (None, None)
    assert (stored["last_frost_date_avg"], stored["last_frost_date_source"]) == (f"{_YEAR}-04-25", "zone")
    assert _edges(db, "sites/derived") == [("8a", "manual")]
    assert _edges(db, "sites/other") == [("7b", "derived_gps")]


def test_an_untouched_zone_keeps_its_row_and_edge(db: StandardDatabase, service: SiteService) -> None:
    before = db.collection(col.SITES).get("derived")

    _edit(service, climate_zone="7b")

    stored = db.collection(col.SITES).get("derived")
    fields = [name for name in before if "zone" in name or "frost" in name or name == "mean_annual_minimum_c"]
    assert {name: stored[name] for name in fields if name != "hardiness_zone_resolved_at"} == {
        name: before[name] for name in fields if name != "hardiness_zone_resolved_at"
    }
    assert datetime.fromisoformat(stored["hardiness_zone_resolved_at"]) == datetime(2026, 10, 1, 5, tzinfo=UTC)
    assert _edges(db, "sites/derived") == [("7b", "derived_gps")]


def test_a_cleared_zone_is_null_and_has_no_edge(db: StandardDatabase, service: SiteService) -> None:
    _edit(service, climate_zone="", hardiness_zone=None)

    stored = db.collection(col.SITES).get("derived")
    assert (stored["climate_zone"], stored["hardiness_zone"], stored["last_frost_date_avg"]) == ("", None, None)
    assert _edges(db, "sites/derived") == []
    assert _edges(db, "sites/other") == [("7b", "derived_gps")]


def test_a_new_site_gets_the_edge_of_its_zone(db: StandardDatabase, service: SiteService) -> None:
    created = service.create_site(Site(name="Neu", type="outdoor", tenant_key=TENANT, climate_zone="8a"))

    assert _edges(db, f"sites/{created.key}") == [("8a", "manual")]


def test_a_zone_the_catalogue_does_not_hold_leaves_no_edge(db: StandardDatabase, service: SiteService) -> None:
    _edit(service, hardiness_zone="3a")

    assert db.collection(col.SITES).get("derived")["hardiness_zone"] == "3a"
    assert _edges(db, "sites/derived") == []


class _FailingOnce(ArangoHardinessZoneRepository):
    failed = False

    def _fail_once(self) -> None:
        if not self.failed:
            self.failed = True
            raise ConnectionError("edge write failed")

    def assign_site_to_zone(self, site_key: str, zone: str, *, source: str, resolved_at: datetime) -> None:
        self._fail_once()
        super().assign_site_to_zone(site_key, zone, source=source, resolved_at=resolved_at)

    def unassign_site(self, site_key: str) -> None:
        self._fail_once()
        super().unassign_site(site_key)


@pytest.mark.parametrize(
    ("fields", "edges"),
    [
        ({"climate_zone": "8a"}, [("8a", "manual")]),
        ({"hardiness_zone": "8a"}, [("8a", "manual")]),
        ({"climate_zone": "", "hardiness_zone": None}, []),
    ],
    ids=["older client", "form", "cleared"],
)
def test_a_retry_repairs_the_edge(db: StandardDatabase, fields: dict[str, Any], edges: list[tuple[str, str]]) -> None:
    zones = _FailingOnce(db)
    service = SiteService(ArangoSiteRepository(db), zone_catalog=zones.get_by_zone, zone_assignments=zones)
    with pytest.raises(ConnectionError):
        _edit(service, **fields)
    assert _edges(db, "sites/derived") == [("7b", "derived_gps")]

    _edit(service, **fields)

    assert _edges(db, "sites/derived") == edges


class _DerivedMeanwhile(ArangoSiteRepository):
    """A derivation that lands between the read and the write of an edit."""

    def update_site(self, key: str, site: Site, **options: Any) -> Site:
        self.collection.update(
            {"_key": key, "climate_zone": "8a", "hardiness_zone": "8a", "mean_annual_minimum_c": -11.0}
            | {"hardiness_zone_source": "derived_gps", "hardiness_zone_resolved_at": "2027-01-01T05:00:00+00:00"}
        )
        return super().update_site(key, site, **options)


@pytest.mark.parametrize("fields", [{}, {"climate_zone": "7b"}], ids=["left out", "sent back"])
def test_an_untouched_save_does_not_revert_a_parallel_derivation(db: StandardDatabase, fields: dict[str, Any]) -> None:
    zones = ArangoHardinessZoneRepository(db)
    service = SiteService(_DerivedMeanwhile(db), zone_catalog=zones.get_by_zone, zone_assignments=zones)

    _edit(service, **fields)

    stored = db.collection(col.SITES).get("derived")
    assert (stored["climate_zone"], stored["hardiness_zone"], stored["mean_annual_minimum_c"]) == ("8a", "8a", -11.0)
    assert stored["hardiness_zone_resolved_at"].startswith("2027-01-01")


def test_a_right_edge_is_not_written_again(db: StandardDatabase, service: SiteService) -> None:
    before = next(iter(db.collection(col.LOCATED_IN_ZONE).find({"_from": "sites/derived"})))

    _edit(service, climate_zone="7b")

    assert next(iter(db.collection(col.LOCATED_IN_ZONE).find({"_from": "sites/derived"}))) == before


@pytest.mark.parametrize("wrong", [None, "8a"], ids=["missing", "wrong zone"])
def test_any_save_repairs_the_edge(db: StandardDatabase, service: SiteService, wrong: str | None) -> None:
    edges = db.collection(col.LOCATED_IN_ZONE)
    edges.truncate()
    if wrong:
        edges.insert({"_from": "sites/derived", "_to": f"hardiness_zones/{wrong}", "source": "manual"})

    _edit(service)

    assert _edges(db, "sites/derived") == [("7b", "derived_gps")]
