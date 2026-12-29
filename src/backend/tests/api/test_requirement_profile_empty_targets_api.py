"""A phase without a VPD target or without watering is read and written as ``null`` (#3417, REQ-003).

The response schema required both numbers. It went unnoticed for ``irrigation_frequency_days`` because the store drops a
``null`` and the model read it back as its default: a rest phase nobody waters was shown as "every 1.0 days". The null
handling of the store itself is measured in ``tests/integration/test_requirement_profile_empty_targets.py``.
"""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.common.auth import get_current_user, get_is_platform_admin
from app.common.dependencies import get_phase_service
from app.domain.models.phase import RequirementProfile
from app.domain.models.user import User
from app.domain.services.phase_service import PhaseService

_BASE = "/api/v1/profiles/requirements"


class _ProfileRepo:
    def __init__(self) -> None:
        self.stored = RequirementProfile(
            _key="rp_1", phase_key="ph_dormant", vpd_target_kpa=None, irrigation_frequency_days=None
        )

    def get_requirement_profile(self, phase_key: str) -> RequirementProfile:
        return self.stored

    def create_requirement_profile(self, profile: RequirementProfile) -> RequirementProfile:
        self.stored = profile.model_copy(update={"key": "rp_1"})
        return self.stored

    def update_requirement_profile(self, key: str, profile: RequirementProfile) -> RequirementProfile:
        self.received = profile
        self.stored = profile.model_copy(update={"key": key})
        return self.stored


@pytest.fixture
def repo() -> _ProfileRepo:
    return _ProfileRepo()


@pytest.fixture
def client(repo: _ProfileRepo) -> Iterator[TestClient]:
    from app.main import app

    app.dependency_overrides[get_current_user] = lambda: User(_key="admin", email="admin@example.org", display_name="A")
    app.dependency_overrides[get_is_platform_admin] = lambda: True
    app.dependency_overrides[get_phase_service] = lambda: PhaseService(repo, MagicMock())  # type: ignore[arg-type]
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_a_stored_profile_without_targets_is_readable(client: TestClient) -> None:
    response = client.get(f"{_BASE}/ph_dormant")

    assert response.status_code == 200
    assert (response.json()["vpd_target_kpa"], response.json()["irrigation_frequency_days"]) == (None, None)


def test_an_explicit_null_is_stored(client: TestClient, repo: _ProfileRepo) -> None:
    body = {"phase_key": "ph_dormant", "vpd_target_kpa": None, "irrigation_frequency_days": None}

    assert client.put(f"{_BASE}/rp_1", json=body).status_code == 200
    assert (repo.stored.vpd_target_kpa, repo.stored.irrigation_frequency_days) == (None, None)


def test_a_body_without_the_fields_keeps_the_defaults(client: TestClient, repo: _ProfileRepo) -> None:
    assert client.post(_BASE, json={"phase_key": "ph_dormant"}).status_code == 201
    assert (repo.stored.vpd_target_kpa, repo.stored.irrigation_frequency_days) == (1.0, 1.0)


def test_a_negative_target_is_still_refused(client: TestClient) -> None:
    assert client.post(_BASE, json={"phase_key": "ph_dormant", "vpd_target_kpa": -0.1}).status_code == 422


@pytest.mark.parametrize("field", ["vpd_target_kpa", "co2_ppm", "irrigation_frequency_days"])
def test_the_route_tells_a_sent_null_from_an_omitted_field(client: TestClient, repo: _ProfileRepo, field: str) -> None:
    """The repository clears a field only when it is ``None`` *and* set; the store's answer is an integration test."""
    client.put(f"{_BASE}/rp_1", json={"phase_key": "ph_dormant"})
    omitted = repo.received
    client.put(f"{_BASE}/rp_1", json={"phase_key": "ph_dormant", field: None})
    sent = repo.received

    assert not (field in omitted.model_fields_set and getattr(omitted, field) is None)
    assert field in sent.model_fields_set and getattr(sent, field) is None
