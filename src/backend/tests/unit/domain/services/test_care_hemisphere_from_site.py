"""#3201 — the seasonal watering interval follows the hemisphere of the plant's own site.

REQ-022: the ``winter_watering_multiplier`` applies in the winter months of the
hemisphere the plant grows in (November–February north, May–August south), and the
hemisphere comes from the site. Until #3201 every care path passed a literal
``"north"`` and the dashboard took the hemisphere from the request, so a southern
garden was watered on the northern calendar.

Every test below drives the public entry point production uses and passes **no**
hemisphere: the service has to read it from the site (GPS latitude) on its own.
"""

from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.common.enums import CalendarEventCategory, ConfirmAction, ReminderType, TaskCategory, TaskStatus
from app.common.exceptions import StoredDocumentInvalidError
from app.domain.engines.calendar_aggregation_engine import CalendarAggregationEngine
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.models.calendar import CalendarEventsQuery
from app.domain.models.care_reminder import CareConfirmation, CareProfile
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.site import Site
from app.domain.models.task import Task
from app.domain.services.calendar_service import CalendarService
from app.domain.services.care_reminder_service import CareReminderService
from app.domain.services.plant_hemisphere import HemisphereCache, hemisphere_of_plant

TENANT = "tenant-1"
#: A day in the southern winter and the northern summer.
MAY_DAY = date(2026, 5, 20)
LAST_WATERED = datetime(2026, 5, 10, tzinfo=UTC)

SOUTH_SITE = Site(_key="site-south", tenant_key=TENANT, name="Cape Town", gps_coordinates=(-33.9, 18.4))
NORTH_SITE = Site(_key="site-north", tenant_key=TENANT, name="Hamburg", gps_coordinates=(53.5, 10.0))
NO_GPS_SITE = Site(_key="site-nogps", tenant_key=TENANT, name="Somewhere")
FOREIGN_SOUTH_SITE = Site(_key="site-foreign", tenant_key="tenant-2", name="Sydney", gps_coordinates=(-33.8, 151.2))


class _Sites:
    """The three anchor reads (``SiteAnchorSource``), over fixed documents."""

    def __init__(self) -> None:
        self._sites = {s.key: s for s in (SOUTH_SITE, NORTH_SITE, NO_GPS_SITE, FOREIGN_SOUTH_SITE)}
        self._locations = {
            "loc-south": SimpleNamespace(key="loc-south", site_key="site-south"),
            "loc-foreign": SimpleNamespace(key="loc-foreign", site_key="site-foreign"),
        }
        self._slots = {"slot-south": SimpleNamespace(key="slot-south", location_key="loc-south")}

    def stored_owner(self, key: str) -> str | None:
        return self._sites[key].tenant_key if key in self._sites else None

    def stored_location_site(self, key: str) -> str | None:
        return self._locations[key].site_key if key in self._locations else None

    def get_site_by_key(self, key: str) -> Site | None:
        return self._sites.get(key)

    def get_location_by_key(self, key: str) -> SimpleNamespace | None:
        return self._locations.get(key)

    def get_slot_by_key(self, key: str) -> SimpleNamespace | None:
        return self._slots.get(key)


def _plant(key: str = "plant-1", **placement: str | None) -> PlantInstance:
    return PlantInstance(
        _key=key,
        tenant_key=TENANT,
        instance_id=f"instance-{key}",
        species_key="species-1",
        plant_name=f"Plant {key}",
        planted_on=date(2024, 1, 1),
        **placement,
    )


def _profile(plant_key: str = "plant-1") -> CareProfile:
    return CareProfile(
        key=f"cp-{plant_key}",
        watering_interval_days=7,
        winter_watering_multiplier=2.0,
        plant_key=plant_key,
        created_at=datetime(2024, 1, 1, tzinfo=UTC),
    )


def _watered(plant_key: str = "plant-1") -> CareConfirmation:
    return CareConfirmation(
        plant_key=plant_key,
        care_profile_key=f"cp-{plant_key}",
        reminder_type=ReminderType.WATERING,
        action=ConfirmAction.CONFIRMED,
        confirmed_at=LAST_WATERED,
    )


@pytest.fixture(autouse=True)
def _in_may():
    with (
        patch("app.domain.engines.care_reminder_engine.today_utc", return_value=MAY_DAY),
        patch("app.domain.services.care_reminder_service.today_utc", return_value=MAY_DAY),
    ):
        yield


def _service(plants: dict[str, PlantInstance]) -> tuple[CareReminderService, MagicMock, MagicMock]:
    care_repo = MagicMock()
    care_repo.get_last_confirmation.side_effect = lambda plant_key, _rt: _watered(plant_key)
    care_repo.get_profile_by_plant_key.side_effect = _profile
    task_repo = MagicMock()
    task_repo.find_open_care_task.return_value = None
    task_repo.create_task.side_effect = lambda task: task
    plant_repo = MagicMock()
    plant_repo.get_by_key.side_effect = plants.get
    plant_repo.get_all.return_value = (list(plants.values()), len(plants))
    service = CareReminderService(
        care_repo,
        CareReminderEngine(),
        task_repo,
        plant_repo=plant_repo,
        species_repo=MagicMock(get_by_key=MagicMock(return_value=None)),
        nutrient_plan_repo=MagicMock(get_plant_plan=MagicMock(return_value=None)),
        site_repo=_Sites(),
    )
    return service, care_repo, task_repo


# ── the resolver: plant -> site -> latitude ────────────────────────────────────


@pytest.mark.parametrize(
    ("placement", "expected"),
    [
        pytest.param({"site_key": "site-south"}, "south", id="site-named-by-the-plant"),
        pytest.param({"location_key": "loc-south"}, "south", id="site-of-the-location"),
        pytest.param({"slot_key": "slot-south"}, "south", id="site-of-the-slots-location"),
        pytest.param({"site_key": "site-north"}, "north", id="northern-site"),
        pytest.param({"site_key": "site-nogps"}, "north", id="no-coordinates-default-north"),
        pytest.param({}, "north", id="no-placement-default-north"),
        pytest.param({"site_key": "site-gone"}, "north", id="unknown-site-default-north"),
        pytest.param({"site_key": "site-foreign"}, "north", id="foreign-site-never-answers"),
        pytest.param({"location_key": "loc-foreign"}, "north", id="location-under-a-foreign-site"),
    ],
)
def test_hemisphere_is_read_from_the_plants_own_site(placement: dict[str, str], expected: str) -> None:
    assert hemisphere_of_plant(_Sites(), _plant(**placement)) == expected


def test_no_site_store_or_no_plant_answers_north() -> None:
    assert hemisphere_of_plant(None, _plant(site_key="site-south")) == "north"
    assert hemisphere_of_plant(_Sites(), None) == "north"


def _invalid_document(_key: str) -> Site:
    """What the repository does for a stored document that no longer validates: raw model construction."""
    return Site(_key="broken", name="broken", gps_coordinates=(999.0, 999.0))


@pytest.mark.parametrize("broken_read", ["get_site_by_key", "get_location_by_key"])
def test_a_stored_document_that_fails_validation_answers_north_instead_of_raising(broken_read: str) -> None:
    """No path read a site before #3201 (producer, dashboard, calendar); a broken one must not stop them now."""
    with pytest.raises(PydanticValidationError):
        _invalid_document("any")  # the double really raises what the repository raises
    sites = _Sites()
    setattr(sites, broken_read, _invalid_document)

    assert hemisphere_of_plant(sites, _plant(location_key="loc-south")) == "north"


def test_an_own_slot_that_fails_validation_answers_north_instead_of_raising() -> None:
    """The slot read raises the 409 for the tenant's own broken slot (``read_slot``); it must not escape."""

    def _broken_slot(key: str) -> SimpleNamespace:
        raise StoredDocumentInvalidError("Slot", key, ["capacity"], stored={"location_key": "loc-south"})

    sites = _Sites()
    sites.get_slot_by_key = _broken_slot  # type: ignore[method-assign]

    assert hemisphere_of_plant(sites, _plant(slot_key="slot-south")) == "north"


def test_a_listing_reads_the_site_once_for_plants_that_name_only_their_location() -> None:
    sites, memo = _Sites(), HemisphereCache()
    read, reads = sites.get_site_by_key, []
    sites.get_site_by_key = lambda key: reads.append(key) or read(key)  # type: ignore[method-assign]

    for number in range(3):
        plant = _plant(f"plant-{number}", location_key="loc-south")
        assert hemisphere_of_plant(sites, plant, cache=memo) == "south"

    assert reads == ["site-south"]


def test_one_memo_shared_across_tenants_does_not_carry_an_answer_over() -> None:
    """The memo is keyed by tenant and site: a foreign plant's north must not become the owner's answer."""
    memo: HemisphereCache = {}
    intruder = _plant("plant-x", site_key="site-south")
    intruder.tenant_key = "tenant-2"

    assert hemisphere_of_plant(_Sites(), intruder, cache=memo) == "north"
    assert hemisphere_of_plant(_Sites(), _plant(site_key="site-south"), cache=memo) == "south"
    assert hemisphere_of_plant(_Sites(), intruder, cache=memo) == "north"


# ── next watering task: the due date ───────────────────────────────────────────


@pytest.mark.parametrize(
    ("site_key", "expected_due", "expected_interval"),
    [
        # May is winter in the south: 7 days x 2.0.
        pytest.param("site-south", datetime(2026, 5, 24, tzinfo=UTC), 14, id="southern-site-winter-in-may"),
        pytest.param("site-north", datetime(2026, 5, 17, tzinfo=UTC), 7, id="northern-site-summer-in-may"),
        pytest.param(None, datetime(2026, 5, 17, tzinfo=UTC), 7, id="no-site-default-north"),
    ],
)
def test_next_watering_task_is_due_by_the_sites_season(
    site_key: str | None, expected_due: datetime, expected_interval: int
) -> None:
    service, _care_repo, task_repo = _service({"plant-1": _plant(site_key=site_key)})

    created = service.ensure_next_watering_task(_profile(), tenant_key=TENANT)

    assert created is not None
    task = task_repo.create_task.call_args[0][0]
    assert task.due_date == expected_due
    assert f"every {expected_interval} days" in task.instruction


def test_interval_edit_reschedules_by_the_sites_season() -> None:
    """The #622 reschedule path (``update_profile``) used a literal ``"north"`` too."""
    service, care_repo, task_repo = _service({"plant-1": _plant(site_key="site-south")})
    care_repo.update_profile.side_effect = lambda _key, profile: profile
    task_repo.find_open_care_task.return_value = Task(
        key="task-1",
        name="Plant plant-1 — watering",
        instruction="Water Plant plant-1 (every 7 days).",
        category=TaskCategory.CARE_REMINDER,
        entity_key="plant-1",
        entity_type="plant_instance",
        tenant_key=TENANT,
        due_date=datetime(2026, 5, 17, tzinfo=UTC),
        status=TaskStatus.PENDING,
    )

    service.update_profile("plant-1", {"watering_interval_days": 5}, tenant_key=TENANT)

    updated = task_repo.write_pending_due_date.call_args.kwargs
    # 5 days x 2.0 after 10 May.
    assert updated["due_date"] == datetime(2026, 5, 20, tzinfo=UTC)
    assert "every 10 days" in updated["instruction"]


# ── dashboard (API / MCP / print) ──────────────────────────────────────────────


def _watering_due(entries: list, plant_key: str) -> str | None:
    return next(
        (e.due_date for e in entries if e.plant_key == plant_key and e.reminder_type == ReminderType.WATERING), None
    )


def test_tenant_dashboard_serves_both_hemispheres_in_one_listing() -> None:
    """One tenant, a site on each hemisphere: no single request-wide value could be right."""
    service, _care_repo, _task_repo = _service(
        {
            "plant-n": _plant("plant-n", site_key="site-north"),
            "plant-s": _plant("plant-s", site_key="site-south"),
        }
    )

    on_20_may = service.get_care_dashboard_for_tenant(tenant_key=TENANT)
    with patch("app.domain.engines.care_reminder_engine.today_utc", return_value=date(2026, 5, 24)):
        on_24_may = service.get_care_dashboard_for_tenant(tenant_key=TENANT)

    # North: 10 May + 7 d = 17 May, overdue on both days.
    assert _watering_due(on_20_may, "plant-n") == "2026-05-17"
    assert _watering_due(on_24_may, "plant-n") == "2026-05-17"
    # South: 10 May + 14 d = 24 May — not due on 20 May, due on the 24th.
    assert _watering_due(on_20_may, "plant-s") is None
    assert _watering_due(on_24_may, "plant-s") == "2026-05-24"


def test_caller_built_dashboard_rows_cannot_choose_the_hemisphere() -> None:
    """The print path hands in rows; a ``hemisphere`` in one is overwritten by the site's."""
    service, _care_repo, _task_repo = _service({"plant-s": _plant("plant-s", site_key="site-south")})
    with patch("app.domain.engines.care_reminder_engine.today_utc", return_value=date(2026, 5, 24)):
        entries = service.get_care_dashboard(
            [{"plant_key": "plant-s", "plant_name": "south", "hemisphere": "north"}],
            tenant_key=TENANT,
        )

    assert _watering_due(entries, "plant-s") == "2026-05-24"


# ── calendar watering forecast ─────────────────────────────────────────────────


def _forecast_row(plant_key: str, site_key: str | None) -> dict[str, object]:
    return {
        "plant_key": plant_key,
        "plant_name": plant_key,
        "instance_id": plant_key,
        "species_key": "species-1",
        "site_key": site_key,
        "location_key": None,
        "slot_key": None,
        "current_phase": "",
        "care_profile": _profile(plant_key).model_dump(mode="json"),
        "last_watering": LAST_WATERED.isoformat(),
        "growth_phases": [],
        "phase_histories": [],
        "cultivar_phase_overrides": None,
        "plan_entries": [],
    }


def test_calendar_forecast_spaces_waterings_by_the_sites_season() -> None:
    sources = MagicMock()
    sources.list_tasks_due.return_value = []
    sources.list_phase_timeline_rows.return_value = []
    sources.list_maintenance_logs.return_value = []
    sources.list_watering_logs.return_value = []
    sources.list_watering_forecast_rows.return_value = [
        _forecast_row("plant-n", "site-north"),
        _forecast_row("plant-s", "site-south"),
    ]
    service = CalendarService(MagicMock(), CalendarAggregationEngine(), sources, site_repo=_Sites())

    events = service.get_events(
        CalendarEventsQuery(
            start_date=date(2026, 5, 11),
            end_date=date(2026, 6, 7),
            categories=[CalendarEventCategory.WATERING_FORECAST],
            tenant_key=TENANT,
        )
    )

    def days(plant_key: str) -> list[date]:
        return [e.start.date() for e in events if e.plant_key == plant_key and e.start is not None]

    assert days("plant-n") == [date(2026, 5, 17), date(2026, 5, 24), date(2026, 5, 31), date(2026, 6, 7)]
    assert days("plant-s") == [date(2026, 5, 24), date(2026, 6, 7)]
