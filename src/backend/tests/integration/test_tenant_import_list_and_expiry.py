"""F-33 (#3140, REQ-056 §13.5) — the import list and the 24-hour expiry, against a real ArangoDB.

The unit tier drives ``TenantExportService.expire`` and ``list_imports`` over an in-memory double whose reads mirror
the AQL filters of :class:`ArangoTenantImportRequestRepository`. Here the real queries meet the same rows, so a
filter that drifts from the double goes red:

* ``list_stale_active`` no longer takes a waiting pre-check (``awaiting_start``), whatever its age (acceptance-4);
* ``list_expiry_due`` takes ``awaiting_start`` by its upload time (not its activity) and an ``expired`` record whose
  upload is not deleted yet — nothing else (acceptance-4);
* ``delete_finished_before`` removes ``completed``, ``failed`` and ``expired`` records 30 days after their end, but
  keeps an expired record that still names a stored upload (acceptance-5);
* ``list_recent`` pages newest upload first (acceptance-1).

The timestamp spellings are ``test_retention_instant_comparisons.py``'s. No personal data: every value is synthetic.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from arango import ArangoClient
from arango.database import StandardDatabase

from app.data_access.arango import collections as col
from app.data_access.arango.tenant_export_store import ArangoTenantImportRequestRepository
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

TEST_DATABASE = run_database_name("tenant_import_list_and_expiry")

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    db.create_collection(col.TENANT_IMPORT_REQUESTS)
    yield db
    system.delete_database(TEST_DATABASE)


@pytest.fixture
def repo(database: StandardDatabase) -> ArangoTenantImportRequestRepository:
    database.collection(col.TENANT_IMPORT_REQUESTS).truncate()
    return ArangoTenantImportRequestRepository(database)


def _seed(
    db: StandardDatabase, key: str, status: str, *, uploaded: datetime, touched: datetime, **extra: object
) -> None:
    db.collection(col.TENANT_IMPORT_REQUESTS).insert(
        {
            "_key": key,
            "requested_by_user_key": "admin-probe",
            "status": status,
            "source_format": "kamerplanter-tenant-export/1",
            "requested_at": uploaded.isoformat(),
            "updated_at": touched.isoformat(),
            **extra,
        }
    )


def test_the_stale_sweep_never_takes_a_waiting_precheck(repo, database) -> None:
    long_ago = NOW - timedelta(days=2)
    _seed(database, "waiting", "awaiting_start", uploaded=long_ago, touched=long_ago)
    _seed(database, "dead-run", "running", uploaded=long_ago, touched=long_ago)

    stale = {r.key for r in repo.list_stale_active(NOW - timedelta(hours=6))}

    assert stale == {"dead-run"}


def test_the_expiry_takes_a_waiting_precheck_by_its_upload_and_a_pending_deletion(repo, database) -> None:
    cutoff = NOW - timedelta(hours=24)
    # Uploaded 25 h ago, its failed run returned it to the start an hour ago: due — activity does not move it.
    _seed(database, "due", "awaiting_start", uploaded=NOW - timedelta(hours=25), touched=NOW - timedelta(hours=1))
    _seed(database, "young", "awaiting_start", uploaded=NOW - timedelta(hours=23), touched=NOW - timedelta(hours=23))
    _seed(
        database,
        "undeleted",
        "expired",
        uploaded=NOW - timedelta(days=2),
        touched=NOW - timedelta(days=1),
        upload_storage_key="tenant-imports/undeleted.zip",
    )
    _seed(database, "done", "expired", uploaded=NOW - timedelta(days=2), touched=NOW - timedelta(days=1))
    for status in ("queued", "running", "failed", "completed", "cleanup_pending"):
        _seed(database, status, status, uploaded=NOW - timedelta(days=2), touched=NOW - timedelta(days=2))

    due = {r.key for r in repo.list_expiry_due(cutoff)}

    assert due == {"due", "undeleted"}


def test_the_purge_takes_every_ended_record_30_days_after_its_end(repo, database) -> None:
    cutoff = NOW - timedelta(days=30)
    old, recent = NOW - timedelta(days=31), NOW - timedelta(days=29)
    for status in ("completed", "failed", "expired"):
        _seed(database, f"{status}-old", status, uploaded=old, touched=old)
        _seed(database, f"{status}-recent", status, uploaded=old, touched=recent)
    _seed(
        database, "expired-undeleted", "expired", uploaded=old, touched=old, upload_storage_key="tenant-imports/x.zip"
    )
    _seed(database, "waiting-old", "awaiting_start", uploaded=old, touched=old)

    removed = repo.delete_finished_before(cutoff)

    left = {doc["_key"] for doc in database.collection(col.TENANT_IMPORT_REQUESTS).all()}
    assert removed == 3
    assert left == {"completed-recent", "failed-recent", "expired-recent", "expired-undeleted", "waiting-old"}


def test_the_list_pages_newest_upload_first(repo, database) -> None:
    for hours, key in ((3, "oldest"), (2, "middle"), (1, "newest")):
        at = NOW - timedelta(hours=hours)
        _seed(database, key, "failed", uploaded=at, touched=at)

    assert [r.key for r in repo.list_recent(offset=0, limit=50)] == ["newest", "middle", "oldest"]
    assert [r.key for r in repo.list_recent(offset=1, limit=1)] == ["middle"]
