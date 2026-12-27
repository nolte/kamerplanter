"""``premature_bolting_from_phases`` through the species HTTP boundary (REQ-003 E6, F-35 acceptance-2)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.species.router import router as species_router
from app.common.auth import (
    get_active_tenant_context,
    get_active_tenant_key,
    get_creating_tenant_key,
    get_current_user,
    get_is_platform_admin,
)
from app.common.dependencies import get_family_repo, get_species_service
from app.common.enums import TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.domain.models.phase_sequence import PhaseDefinition, PhaseSequence, PhaseSequenceEntry
from app.domain.models.species import Species
from app.domain.models.tenant_context import TenantContext
from app.domain.services.phase_sequence_binder import PhaseSequenceBinder
from app.domain.services.species_service import SpeciesService
from tests.api.test_species_kc_plant_type_api import _MergingRepo

_FIELD = "premature_bolting_from_phases"
_BODY: dict[str, Any] = {"scientific_name": "Lactuca sativa", "common_names": ["Salat"]}


def _binder() -> PhaseSequenceBinder:
    sequence = PhaseSequence(_key="seq", name="annual_harvest")
    names = ("vegetative", "ripening", "bolting")
    repo = MagicMock()
    repo.get_sequence_by_species.return_value = None
    repo.get_all_sequences.return_value = ([sequence], 1)
    repo.get_entries_for_sequence.return_value = [
        PhaseSequenceEntry(
            _key=f"e-{n}",
            phase_sequence_key="seq",
            phase_definition_key=n,
            sequence_order=i,
            is_off_path=n == "bolting",
        )
        for i, n in enumerate(names)
    ]
    repo.get_definition_by_key.side_effect = lambda key: PhaseDefinition(_key=key, name=key)
    return PhaseSequenceBinder(repo)


@pytest.fixture
def client() -> TestClient:
    stored = Species(
        _key="own",
        scientific_name="Lactuca sativa",
        common_names=["Salat"],
        premature_bolting_from_phases=["vegetative"],
        tenant_key="t1",
    )
    service = SpeciesService(_MergingRepo([stored]), None, _binder())  # type: ignore[arg-type]
    app = FastAPI()
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.include_router(species_router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(key="user_1")
    app.dependency_overrides[get_species_service] = lambda: service
    app.dependency_overrides[get_family_repo] = lambda: SimpleNamespace(get_by_key=lambda _key: None)
    app.dependency_overrides[get_active_tenant_key] = lambda: "t1"
    app.dependency_overrides[get_creating_tenant_key] = lambda: "t1"
    app.dependency_overrides[get_active_tenant_context] = lambda: TenantContext(
        tenant_key="t1", tenant_slug="t", user_key="user_1", role=TenantRole.GROWER
    )
    app.dependency_overrides[get_is_platform_admin] = lambda: False
    return TestClient(app)


def _read(client: TestClient) -> list[str]:
    return client.get("/api/v1/species/own").json()[_FIELD]


def test_the_field_is_readable(client: TestClient) -> None:
    assert _read(client) == ["vegetative"]


@pytest.mark.parametrize(
    ("sent", "stored"),
    [
        ({}, ["vegetative"]),
        ({_FIELD: None}, ["vegetative"]),
        ({_FIELD: []}, []),
        ({_FIELD: ["vegetative", "ripening"]}, ["vegetative", "ripening"]),
    ],
)
def test_an_edit_keeps_clears_or_sets_the_list(client: TestClient, sent: dict[str, Any], stored: list[str]) -> None:
    response = client.put("/api/v1/species/own", json=_BODY | sent)
    assert response.status_code == 200, response.text
    assert _read(client) == stored


@pytest.mark.parametrize("phases", [["dormancy"], ["bolting"], ["flowering"], ["vegetative", "vegetative"]])
@pytest.mark.parametrize("method", ["put", "post"])
def test_a_phase_that_cannot_be_a_start_is_a_422_and_writes_nothing(
    client: TestClient, method: str, phases: list[str]
) -> None:
    path = "/api/v1/species" + ("/own" if method == "put" else "")
    response = client.request(method, path, json=_BODY | {_FIELD: phases})
    assert response.status_code == 422, response.text
    assert _read(client) == ["vegetative"]


def test_a_create_stores_the_list(client: TestClient) -> None:
    response = client.post("/api/v1/species", json=_BODY | {_FIELD: ["ripening"]})
    assert response.status_code == 201, response.text
    assert response.json()[_FIELD] == ["ripening"]
