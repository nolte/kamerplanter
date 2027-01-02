"""REQ-055 PS-EVT-001/007, F-27 — the timeline read against a real ArangoDB: scope, order, pages, filters, names."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from arango import ArangoClient

from app.common.dependencies import bind_plant_event_recorder
from app.common.enums import AdminScope, EventActorKind, EventOrigin, PlantEventType, TenantRole
from app.common.exceptions import NotFoundError
from app.data_access.arango import collections as col
from app.data_access.arango.plant_diary_repository import ArangoPlantDiaryRepository
from app.data_access.arango.plant_event_repository import MAX_STATEMENT_SECONDS, ArangoPlantEventRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.tenant_repository import ArangoTenantRepository
from app.data_access.arango.watering_log_repository import ArangoWateringLogRepository
from app.domain.models.plant_diary_entry import PlantDiaryEntry
from app.domain.models.plant_timeline import TimelineCursor, TimelineFilter, TimelinePage
from app.domain.models.tenant_context import TenantContext
from app.domain.models.watering_log import WateringLog
from app.domain.services.plant_timeline_service import PlantTimelineService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

DATABASE = run_database_name("plant_timeline")
A, B = "ten_a", "ten_b"
USED = (
    col.PLANT_EVENTS,
    col.PLANT_IDENTITIES,
    col.PLANT_INSTANCES,
    col.TENANTS,
    col.USERS,
    col.MEMBERSHIPS,
    col.PLANT_DIARY_ENTRIES,
    col.WATERING_LOGS,
)
# What the diary and the watering log link to or look up when they save.
LINKED = (col.SLOTS, col.LOCATIONS, col.FERTILIZERS, col.PLANTING_RUNS, col.ATTACHMENTS)
EDGES = (col.HAS_DIARY_ENTRY, col.RUN_CONTAINS, col.LOG_SLOT, col.LOG_PLANT, col.LOG_FERTILIZER, col.HAS_SLOT)


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    system.create_database(DATABASE)
    db = client.db(DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    for name in USED + LINKED:
        db.create_collection(name)
    for name in EDGES:
        db.create_collection(name, edge=True)
    db.collection(col.PLANT_EVENTS).add_persistent_index(fields=col.PLANT_EVENT_SOURCE_INDEX_FIELDS, unique=True)
    for fields in col.PLANT_EVENT_READ_INDEXES:
        db.collection(col.PLANT_EVENTS).add_persistent_index(fields=fields)
    yield db
    system.delete_database(DATABASE)


@pytest.fixture
def db(database):
    for name in USED + EDGES:
        database.collection(name).truncate()
    for key, owner in (("p1", A), ("p2", A), ("foreign", B)):
        put(
            database,
            col.PLANT_INSTANCES,
            _key=key,
            tenant_key=owner,
            instance_id=key,
            species_key="sp",
            planted_on="2026-03-01",
        )
    tenant(database)
    for user, name in (("me", "Lena"), ("other", "Kai"), ("left", "Paula"), ("gone", "Erased")):
        put(database, col.USERS, _key=user, display_name=name, email=f"{user}@example.org")
    for user in ("me", "other"):
        put(database, col.MEMBERSHIPS, _key=f"m_{user}", user_key=user, tenant_key=A, role="grower", is_active=True)
    put(database, col.MEMBERSHIPS, _key="m_left", user_key="left", tenant_key=A, role="grower", is_active=False)
    # The former member still works in another garden: that membership must not name them here.
    put(database, col.MEMBERSHIPS, _key="m_left_b", user_key="left", tenant_key=B, role="grower", is_active=True)
    return database


def put(db, collection: str, **document: Any) -> None:
    db.collection(collection).insert(document, overwrite=True)


def tenant(db, tenant_type: str = "personal", organization_kind: str | None = None) -> None:
    put(
        db,
        col.TENANTS,
        _key=A,
        name="A",
        slug="a",
        owner_user_key="me",
        tenant_type=tenant_type,
        settings={"organization_kind": organization_kind},
    )


def event(db, key: str, at: str = "2026-05-04T09:30:00Z", **fields: Any) -> str:
    put(
        db,
        col.PLANT_EVENTS,
        **{
            "_key": key,
            "tenant_key": A,
            "plant_instance_key": "p1",
            "event_type": "watered",
            "occurred_at": at,
            "recorded_at": at,
            "origin": "user",
            "actor": {"kind": "user", "user_key": "me", "label": None},
            "source_ref": {"collection": col.WATERING_LOGS, "key": key, "changed_at": None},
            "visibility": "internal",
            "payload": {},
            "attachment_ids": [],
            "source_deleted_at": None,
            "payload_version": 1,
        }
        | fields,
    )
    return key


def read(
    db,
    *,
    plant: str = "p1",
    role: TenantRole = TenantRole.VIEWER,
    scopes: tuple[AdminScope, ...] = (),
    service_account: bool = False,
    limit: int = 50,
    cursor: str | None = None,
    **criteria: Any,
) -> TimelinePage:
    service = PlantTimelineService(
        ArangoPlantEventRepository(db), ArangoPlantInstanceRepository(db), ArangoTenantRepository(db)
    )
    return service.list_events(
        plant,
        TimelineFilter(**criteria),
        viewer=TenantContext(tenant_key=A, tenant_slug="a", user_key="me", role=role, admin_scopes=list(scopes)),
        viewer_is_service_account=service_account,
        limit=limit,
        cursor=TimelineCursor.decode(cursor) if cursor else None,
    )


def keys(page: TimelinePage) -> list[str]:
    return [entry.key for entry in page.items]


class TestScope:
    def test_only_the_events_of_this_plant_and_garden(self, db) -> None:
        event(db, "mine")
        event(db, "neighbour", plant_instance_key="p2")
        event(db, "strange", tenant_key=B)
        assert keys(read(db)) == ["mine"]

    @pytest.mark.parametrize("plant", ["foreign", "absent"])
    def test_a_foreign_plant_is_not_found(self, db, plant) -> None:
        event(db, "theirs", plant_instance_key="foreign", tenant_key=B)
        with pytest.raises(NotFoundError):
            read(db, plant=plant)

    def test_an_event_of_a_deleted_source_is_left_out(self, db) -> None:
        event(db, "gone", source_deleted_at="2026-05-05T00:00:00Z")
        assert keys(read(db)) == []


class TestOrderAndPages:
    def test_newest_first_by_instant_not_by_spelling(self, db) -> None:
        event(db, "a_whole", "2026-05-04T09:30:00Z")
        event(db, "b_half", "2026-05-04T09:30:00.500000Z")
        event(db, "c_offset", "2026-05-04T11:30:00.250000+02:00")
        event(db, "d_day", "2026-05-05T00:00:00Z")
        assert keys(read(db)) == ["d_day", "b_half", "c_offset", "a_whole"]

    def test_pages_hold_every_event_once_also_at_one_instant(self, db) -> None:
        expected = [event(db, f"e{n:02}") for n in range(7)][::-1]
        seen: list[str] = []
        cursor: str | None = None
        for _ in range(4):
            page = read(db, limit=3, cursor=cursor)
            seen += keys(page)
            cursor = page.next_cursor
            if cursor is None:
                break
            assert len(page.items) == 3
        assert seen == expected

    def test_an_event_recorded_between_two_pages_shifts_nothing(self, db) -> None:
        for n in range(4):
            event(db, f"e{n}", f"2026-05-0{n + 1}T00:00:00Z")
        first = read(db, limit=2)
        event(db, "new", "2026-06-01T00:00:00Z")
        assert keys(read(db, limit=2, cursor=first.next_cursor)) == ["e1", "e0"]

    def test_the_last_full_page_has_no_cursor(self, db) -> None:
        event(db, "e1")
        event(db, "e2")
        assert read(db, limit=2).next_cursor is None


class TestRecordedEvents:
    def test_what_the_recorder_wrote_arrives_newest_first_with_its_source(self, db) -> None:
        """PS-ACC-010, the part without a phase change: entries written by their own repositories."""
        bind_plant_event_recorder(db)
        diary = ArangoPlantDiaryRepository(db)
        entry = diary.create(
            PlantDiaryEntry(
                tenant_key=A,
                plant_key="p1",
                entry_type="milestone",
                milestone_kind="new_leaf",
                title="Unfurled",
                text="secret",
                measurements={"leaf_length_cm": 34},
                created_by="me",
            )
        )
        at = datetime(2026, 5, 4, 9, 30, tzinfo=UTC)
        log = ArangoWateringLogRepository(db).create(
            WateringLog(tenant_key=A, logged_at=at, volume_liters=1, plant_keys=["p1"], performed_by_user_key="other")
        )
        leaf, watering = read(db).items
        assert (leaf.event_type, leaf.title, leaf.payload) == ("new_leaf", "Unfurled", {"leaf_length_cm": 34.0})
        assert (leaf.origin, leaf.actor.is_me, leaf.source_ref.key) == ("user", True, entry.key)
        assert (watering.event_type, watering.occurred_at, watering.source_ref.key) == ("watered", at, log.key)
        assert (watering.actor.is_me, watering.actor.name) == (False, "Kai")
        diary.delete(entry.key)
        assert keys(read(db)) == [watering.key]


class TestFilters:
    def test_by_type_origin_and_range(self, db) -> None:
        event(db, "w1", "2026-05-01T00:00:00Z")
        event(db, "w2", "2026-05-02T00:00:00.500000Z")
        event(db, "p", "2026-05-03T00:00:00Z", event_type="phase_changed", origin="system")
        assert keys(read(db, event_types=[PlantEventType.WATERED])) == ["w2", "w1"]
        assert keys(read(db, origins=[EventOrigin.SYSTEM, EventOrigin.AI])) == ["p"]
        at = datetime(2026, 5, 2, 0, 0, 0, 500000, tzinfo=UTC)
        assert keys(read(db, occurred_from=at, occurred_to=at)) == ["w2"]

    @pytest.mark.parametrize("offset", [-4, 0, 2])
    def test_a_record_of_a_day_belongs_to_that_day_on_every_clock(self, db, offset: int) -> None:
        """Midnight UTC stands for the day alone; in New York that instant is still the evening before."""
        zone = timezone(timedelta(hours=offset))
        for day in (3, 4, 5):
            event(db, f"day{day}", f"2026-05-0{day}T00:00:00Z")
        event(db, "early", datetime(2026, 5, 4, 0, 30, tzinfo=zone).isoformat())
        event(db, "late", datetime(2026, 5, 4, 23, 30, tzinfo=zone).isoformat())
        event(db, "before", datetime(2026, 5, 3, 23, 30, tzinfo=zone).isoformat())
        event(db, "after", datetime(2026, 5, 5, 0, 30, tzinfo=zone).isoformat())
        start = datetime(2026, 5, 4, tzinfo=zone)
        end = datetime(2026, 5, 4, 23, 59, 59, 999000, tzinfo=zone)
        assert set(keys(read(db, occurred_from=start, occurred_to=end))) == {"day4", "early", "late"}


class TestTheQueryIsBounded:
    def test_it_has_a_time_limit(self, db) -> None:
        seen: list[dict[str, Any]] = []

        class Aql:
            def execute(self, query: str, **options: Any) -> Any:
                seen.append(options)
                return db.aql.execute(query, **options)

        class Database:
            aql = Aql()

            def __getattr__(self, name: str) -> Any:
                return getattr(db, name)

        repository = ArangoPlantEventRepository(Database())  # type: ignore[arg-type]
        repository.list_timeline("p1", TimelineFilter(), tenant_key=A, limit=1, after=None)
        assert [options.get("max_runtime") for options in seen] == [MAX_STATEMENT_SECONDS]


class TestWhatIsSent:
    def test_no_field_that_stays_internal(self, db) -> None:
        event(db, "f", event_type="fertilized", payload={"total_volume_liters": 2.0, "fertilizer_keys": ["x"]})
        event(
            db,
            "p",
            event_type="phase_changed",
            payload={
                "to_phase_label": "flowering",
                "label": "flowering_started",
                "phase_key": "k",
                "is_premature": True,
            },
        )
        event(db, "h", event_type="harvested", payload={"quantity": 12.0, "unit": "g", "harvest_type": None, "old": 1})
        by_key = {entry.key: entry.payload for entry in read(db).items}
        assert by_key == {
            "f": {},
            "p": {"to_phase_label": "flowering", "label": "flowering_started"},
            "h": {"quantity": 12.0, "unit": "g"},
        }

    def test_the_title_is_read_from_the_diary_entry_and_the_link_only_where_it_leads_somewhere(self, db) -> None:
        put(db, col.PLANT_DIARY_ENTRIES, _key="d1", tenant_key=A, plant_key="p1", title="New leaf", text="secret")
        event(db, "with", event_type="new_leaf", source_ref={"collection": col.PLANT_DIARY_ENTRIES, "key": "d1"})
        event(db, "without")
        rows = {entry.key: entry for entry in read(db).items}
        assert rows["with"].title == "New leaf"
        assert rows["with"].source_ref is not None and rows["with"].source_ref.key == "d1"
        assert (rows["without"].title, rows["without"].source_ref) == (None, None)

    def test_an_unknown_origin_stays_unknown(self, db) -> None:
        event(db, "u", origin="unknown", actor={"kind": "unknown", "user_key": None, "label": None})
        entry = read(db).items[0]
        assert (entry.origin, entry.actor.kind, entry.actor.is_me, entry.actor.name) == (
            EventOrigin.UNKNOWN,
            EventActorKind.UNKNOWN,
            False,
            None,
        )


#: Matrix row P of spec/privacy/05 §3: who reads the name of another active member.
_G, _V, _L = TenantRole.GROWER, TenantRole.VIEWER, TenantRole.LEAD
NAMES = [
    ("personal", None, _V, (), False, True),
    ("personal", None, _G, (), False, True),
    ("organization", "association", _G, (), False, True),
    ("organization", "community", _V, (), False, True),
    ("organization", "other", _V, (), False, True),
    ("organization", "unknown_legacy", _V, (), False, True),
    ("organization", "commercial", _V, (), False, False),
    ("organization", "commercial", _G, (), False, False),
    ("organization", "commercial", _L, (), False, True),
    ("organization", "commercial", _V, (AdminScope.MANAGEMENT,), False, True),
    ("organization", "commercial", _V, (AdminScope.TECHNICAL,), False, False),
    ("organization", None, _G, (), False, False),
    ("organization", None, _L, (), False, True),
    ("personal", None, _G, (), True, False),
]


class TestWhoActed:
    @pytest.mark.parametrize(("tenant_type", "kind", "role", "scopes", "service_account", "named"), NAMES)
    def test_another_member_is_named_as_the_matrix_says(
        self, db, tenant_type, kind, role, scopes, service_account, named
    ) -> None:
        tenant(db, tenant_type, kind)
        event(db, "e", actor={"kind": "user", "user_key": "other", "label": None})
        actor = read(db, role=role, scopes=scopes, service_account=service_account).items[0].actor
        assert (actor.kind, actor.is_me, actor.name) == (EventActorKind.USER, False, "Kai" if named else None)

    @pytest.mark.parametrize("user_key", ["left", "absent", "_anonymized"])
    def test_who_left_or_was_erased_is_never_named(self, db, user_key) -> None:
        event(db, "e", actor={"kind": "user", "user_key": user_key, "label": None})
        actor = read(db, role=TenantRole.LEAD).items[0].actor
        assert (actor.is_me, actor.name) == (False, None)

    def test_the_own_action_is_marked_everywhere(self, db) -> None:
        tenant(db, "organization", "commercial")
        event(db, "e")
        actor = read(db).items[0].actor
        assert (actor.is_me, actor.name) == (True, None)

    def test_the_name_of_a_person_without_an_account_is_shown(self, db) -> None:
        tenant(db, "organization", "commercial")
        event(db, "e", actor={"kind": "user", "user_key": None, "label": "Neighbour Jo"})
        assert read(db).items[0].actor.name == "Neighbour Jo"
