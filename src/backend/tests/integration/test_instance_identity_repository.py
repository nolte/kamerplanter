"""The stored instance id against a real server: one winner, kept for good (#3400)."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from arango import ArangoClient

from app.data_access.arango import collections as col
from app.data_access.arango.instance_identity_repository import ArangoInstanceIdentityRepository
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the insert race on the fixed key is the SUT"),
]

_DB_NAME = run_database_name("instance_identity")
_PROCESSES = 12


def _connect():
    # A client per caller, as every backend process has its own.
    return ArangoClient(hosts=ARANGO_URL).db(_DB_NAME, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)


@pytest.fixture
def db():
    system = ArangoClient(hosts=ARANGO_URL).db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(_DB_NAME):
        system.delete_database(_DB_NAME)
    system.create_database(_DB_NAME)
    database = _connect()
    database.create_collection(col.SYSTEM_META)
    yield database
    system.delete_database(_DB_NAME)


def test_the_first_id_is_kept(db) -> None:
    assert ArangoInstanceIdentityRepository(db).get_or_create("kp-first") == "kp-first"
    assert ArangoInstanceIdentityRepository(_connect()).get_or_create("kp-second") == "kp-first"
    assert db.collection(col.SYSTEM_META).get("instance_id")["instance_id"] == "kp-first"


def test_processes_starting_at_once_agree_on_one_id(db) -> None:
    for _ in range(10):
        db.collection(col.SYSTEM_META).truncate()
        barrier = threading.Barrier(_PROCESSES)

        def start(number: int, barrier: threading.Barrier = barrier) -> str:
            repo = ArangoInstanceIdentityRepository(_connect())
            barrier.wait()
            return repo.get_or_create(f"kp-{number}")

        with ThreadPoolExecutor(_PROCESSES) as pool:
            ids = set(pool.map(start, range(_PROCESSES)))

        assert len(ids) == 1
        assert ids == {db.collection(col.SYSTEM_META).get("instance_id")["instance_id"]}
