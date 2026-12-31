"""REQ-018 §1 (#3471): the emergency-stop lock against a **real** ArangoDB.

* Two people triggering at once leave two active stops; neither overwrites the other.
* A release lifts only the named stops of its own tenant, keeps who lifted first, and leaves a stop
  triggered meanwhile active.
* Recording the outcome of a stop does not undo a release that came in between.

Runs in CI against the service container; it skips without one.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from arango import ArangoClient

from app.common.enums import EmergencyStopScenario
from app.data_access.arango import collections as col
from app.data_access.arango.actuator_repository import ArangoActuatorRepository
from app.domain.models.actuator import EmergencyStop
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

TEST_DATABASE = run_database_name("emergency_stops")
_NOW = "2026-12-31T12:00:00+00:00"

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    col.ensure_collections(db)
    yield db
    system.delete_database(TEST_DATABASE)


@pytest.fixture
def repo(database) -> ArangoActuatorRepository:
    database.collection(col.EMERGENCY_STOPS).truncate()
    return ArangoActuatorRepository(database)


def _stop(tenant: str = "t1", user: str = "u1") -> EmergencyStop:
    return EmergencyStop(
        tenant_key=tenant,
        scenario=EmergencyStopScenario.WATER_LEAK,
        triggered_by=user,
        triggered_at=datetime.now(UTC),
    )


def _active(repo: ArangoActuatorRepository, tenant: str = "t1") -> set[str]:
    return {stop.key or "" for stop in repo.list_active_emergency_stops(tenant_key=tenant)}


def test_concurrent_triggers_are_all_kept(repo) -> None:
    with ThreadPoolExecutor(max_workers=8) as pool:
        stored = list(pool.map(lambda n: repo.create_emergency_stop(_stop(user=f"u{n}")).key, range(8)))

    assert _active(repo) == set(stored)


def test_a_release_lifts_only_the_named_stops_of_its_tenant(repo) -> None:
    seen = repo.create_emergency_stop(_stop()).key
    meanwhile = repo.create_emergency_stop(_stop()).key
    foreign = repo.create_emergency_stop(_stop(tenant="t2")).key

    assert repo.lift_emergency_stops([seen, foreign], tenant_key="t1", user_key="u2", now_iso=_NOW) == 1

    assert _active(repo) == {meanwhile}
    assert _active(repo, "t2") == {foreign}


def test_a_second_release_keeps_who_lifted_first(repo) -> None:
    key = repo.create_emergency_stop(_stop()).key
    repo.lift_emergency_stops([key], tenant_key="t1", user_key="u2", now_iso=_NOW)

    assert repo.lift_emergency_stops([key], tenant_key="t1", user_key="u3", now_iso=_NOW) == 0
    assert repo.get_emergency_stop_or_raise(key).lifted_by == "u2"


def test_the_outcome_does_not_undo_a_release(repo) -> None:
    key = repo.create_emergency_stop(_stop()).key
    repo.lift_emergency_stops([key], tenant_key="t1", user_key="u2", now_iso=_NOW)

    repo.complete_emergency_stop(
        key, {"actuator_keys": ["d"], "failed_actuator_keys": [], "completed_at": datetime.now(UTC).isoformat()}
    )

    stop = repo.get_emergency_stop_or_raise(key)
    assert (stop.actuator_keys, stop.lifted_by, stop.lifted_at is not None) == (["d"], "u2", True)
    assert _active(repo) == set()
