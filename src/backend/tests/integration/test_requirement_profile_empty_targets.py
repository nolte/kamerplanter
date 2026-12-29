"""An empty target of a requirement profile survives the store (#3417, REQ-003).

``create`` drops a ``None`` and the merge-mode ``update`` ignores one, so an empty VPD target read back as the model
default ``1.0`` and an old ``0`` could never be cleared. That is driver/server null handling, which only a real
ArangoDB can answer (see ``test_merge_mode_null_clearing.py``).
"""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.common.auth import get_current_user, get_is_platform_admin
from app.common.dependencies import get_phase_service
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.domain.models.lifecycle import GrowthPhase
from app.domain.models.phase import RequirementProfile
from app.domain.models.user import User
from app.domain.services.phase_service import PhaseService
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("#3417 is a driver/server null-handling contract; no double may answer it"),
]

_DB_NAME = run_database_name("requirement_null")
_CLEARABLE = ("vpd_target_kpa", "co2_ppm", "irrigation_frequency_days")


@pytest.fixture
def repo() -> Iterator[ArangoLifecycleRepository]:
    system, database = create_database(_DB_NAME)
    try:
        yield ArangoLifecycleRepository(database)
    finally:
        system.delete_database(_DB_NAME)


def _stored(repo: ArangoLifecycleRepository, **values: float | str | None) -> RequirementProfile:
    phase = repo.create_phase(
        GrowthPhase(name="dormancy", lifecycle_key="lc", typical_duration_days=90, sequence_order=1)
    )
    repo.create_requirement_profile(RequirementProfile(phase_key=phase.key or "", **values))  # type: ignore[arg-type]
    return _read(repo, phase.key or "")


def _read(repo: ArangoLifecycleRepository, phase_key: str) -> RequirementProfile:
    profile = repo.get_requirement_profile(phase_key)
    assert profile is not None
    return profile


def test_a_profile_created_without_targets_reads_back_without_them(repo: ArangoLifecycleRepository) -> None:
    profile = _stored(repo, vpd_target_kpa=None, irrigation_frequency_days=None)

    assert [getattr(profile, name) for name in _CLEARABLE] == [None, None, None]


def test_an_update_clears_the_targets_and_nothing_else(repo: ArangoLifecycleRepository) -> None:
    profile = _stored(repo, vpd_target_kpa=0.0, co2_ppm=400, irrigation_frequency_days=7.0, vpd_threshold_kpa=1.6)

    # What ``PUT /profiles/requirements/{key}`` hands over: its body has no ``vpd_threshold_kpa``.
    emptied = RequirementProfile(phase_key=profile.phase_key, **dict.fromkeys(_CLEARABLE))
    repo.update_requirement_profile(profile.key or "", emptied)

    after = _read(repo, profile.phase_key)
    assert [getattr(after, name) for name in _CLEARABLE] == [None, None, None]
    assert after.vpd_threshold_kpa == 1.6
    assert after.created_at == profile.created_at


def test_an_update_writes_a_stated_target(repo: ArangoLifecycleRepository) -> None:
    profile = _stored(repo, vpd_target_kpa=None)

    repo.update_requirement_profile(profile.key or "", profile.model_copy(update={"vpd_target_kpa": 0.6}))

    assert _read(repo, profile.phase_key).vpd_target_kpa == 0.6


@pytest.fixture
def client(repo: ArangoLifecycleRepository) -> Iterator[TestClient]:
    from app.main import app

    app.dependency_overrides[get_current_user] = lambda: User(_key="admin", email="admin@example.org", display_name="A")
    app.dependency_overrides[get_is_platform_admin] = lambda: True
    app.dependency_overrides[get_phase_service] = lambda: PhaseService(repo, MagicMock())
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


#: What a ``PUT`` that leaves the field out stores over ``_STORED``: as before #3417.
_STORED = {"vpd_target_kpa": 0.6, "co2_ppm": 400, "irrigation_frequency_days": 7.0}
_AFTER_OMISSION = {"vpd_target_kpa": 1.0, "co2_ppm": 400, "irrigation_frequency_days": 1.0}


@pytest.mark.parametrize("field", _CLEARABLE)
def test_put_clears_a_field_only_on_an_explicit_null(
    client: TestClient, repo: ArangoLifecycleRepository, field: str
) -> None:
    profile = _stored(repo, **_STORED)
    url = f"/api/v1/profiles/requirements/{profile.key}"
    others = {name: value for name, value in _STORED.items() if name != field}

    omitted = client.put(url, json={"phase_key": profile.phase_key, **others})
    assert (omitted.status_code, omitted.json()[field]) == (200, _AFTER_OMISSION[field])
    assert getattr(_read(repo, profile.phase_key), field) == _AFTER_OMISSION[field]

    cleared = client.put(url, json={"phase_key": profile.phase_key, **others, field: None})
    assert (cleared.status_code, cleared.json()[field]) == (200, None)
    after = _read(repo, profile.phase_key)
    assert {name: getattr(after, name) for name in _CLEARABLE} == {**others, field: None}
