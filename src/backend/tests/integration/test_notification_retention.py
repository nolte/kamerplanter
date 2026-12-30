"""#3426 — which notifications NFR-011 R-48 deletes, against a real ArangoDB.

The statement decides alone what goes for good, so every case of ``tests/support/notification_retention_cases.py`` is
seeded as a stored document and asked; the unit fake answers the same table. No personal data.
"""

from __future__ import annotations

import pytest
from arango import ArangoClient
from arango.database import StandardDatabase

from app.data_access.arango import collections as col
from app.data_access.arango.notification_repository import ArangoNotificationRepository
from app.domain.services.notification_retention_service import NotificationRetentionService
from app.domain.services.retention_service import RetentionService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name
from tests.support.notification_retention_cases import (
    CASES,
    NOW,
    PLANTS,
    READ_BEFORE,
    TASKS,
    UNREAD_BEFORE,
    Case,
    document,
)

TEST_DATABASE = run_database_name("notification_retention")

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    for name in (col.NOTIFICATIONS, col.TASKS, col.PLANT_INSTANCES):
        db.create_collection(name)
    db.collection(col.TASKS).insert_many([{"_key": key, "status": status} for key, status in TASKS.items()])
    db.collection(col.PLANT_INSTANCES).insert_many(
        [{"_key": key, "removed_on": removed_on} for key, removed_on in PLANTS.items()]
    )
    yield db
    system.delete_database(TEST_DATABASE)


@pytest.fixture
def db(database: StandardDatabase) -> StandardDatabase:
    database.collection(col.NOTIFICATIONS).truncate()
    return database


def _keys(db: StandardDatabase) -> set[str]:
    return {doc["_key"] for doc in db.collection(col.NOTIFICATIONS).all()}


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_one_notification(db: StandardDatabase, case: Case) -> None:
    db.collection(col.NOTIFICATIONS).insert(document(case))
    repo = ArangoNotificationRepository(db)

    assert repo.count_undated() == int(case.undated)
    removed = repo.purge_expired(read_before=READ_BEFORE, unread_before=UNREAD_BEFORE, batch=10)

    assert (removed, _keys(db)) == ((1, set()) if case.deleted else (0, {case.name})), case.why


def test_a_run_deletes_exactly_the_expired_rows_and_a_second_one_nothing(db: StandardDatabase) -> None:
    db.collection(col.NOTIFICATIONS).insert_many([document(case) for case in CASES])
    service = NotificationRetentionService(ArangoNotificationRepository(db), RetentionService())
    expired = sum(case.deleted for case in CASES)
    undated = sum(case.undated for case in CASES)

    assert service.purge_notifications(NOW) == {"purged": expired, "held_undated": undated}
    assert _keys(db) == {case.name for case in CASES if not case.deleted}
    assert service.purge_notifications(NOW) == {"purged": 0, "held_undated": undated}


def test_a_batch_is_bounded_and_held_rows_do_not_use_it_up(db: StandardDatabase) -> None:
    db.collection(col.NOTIFICATIONS).insert_many([document(case) for case in CASES])
    repo = ArangoNotificationRepository(db)
    expired = sum(case.deleted for case in CASES)

    removed = [repo.purge_expired(read_before=READ_BEFORE, unread_before=UNREAD_BEFORE, batch=3) for _ in range(20)]

    assert max(removed) == 3
    assert sum(removed) == expired
