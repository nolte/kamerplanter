"""``kc_plant_type`` through the species HTTP boundary (REQ-037 §2.1, F-36 acceptance-2).

* read: the response carries the stored plant type;
* set: a value from ``KcPlantType`` is stored and echoed;
* explicit clear: a body with ``"kc_plant_type": null`` removes the type - gone on the next read;
* omitted: a body that does not name the field leaves the stored type;
* an unknown value is a 422 and writes nothing.

The real :class:`SpeciesService` runs behind a repository double that **merges like the Arango repository**:
a ``None`` on the written model is dropped and the stored value survives, unless the field is named in
``cleared``. A double that simply replaced the record would pass the clear case for the wrong reason - the
production repository would keep the type.
"""

from __future__ import annotations

from types import SimpleNamespace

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
from app.common.enums import KcPlantType, TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError, NotFoundError
from app.domain.models.species import Species
from app.domain.models.tenant_context import TenantContext
from app.domain.services.species_service import SpeciesService
from tests.support.grant_fakes import NoGrantsMixin

_TENANT = "t1"
_BODY = {"scientific_name": "Ribes rubrum", "common_names": ["Red currant"]}


class _MergingRepo(NoGrantsMixin):
    """Stores documents and merges an update the way ``BaseArangoRepository`` does."""

    def __init__(self, species: list[Species]) -> None:
        self.docs: dict[str, dict] = {s.key or "": s.model_dump(by_alias=True, exclude_none=True) for s in species}
        self.cleared_calls: list[tuple[str, ...]] = []

    def get_or_raise(self, key: str) -> Species:
        if key not in self.docs:
            raise NotFoundError("Species", key)
        return Species(**self.docs[key])

    def get_by_normalized_scientific_name(self, name: str) -> Species | None:
        return None

    def get_by_normalized_scientific_name_for_tenant(self, name: str, tenant_key: str) -> Species | None:
        return None

    def find_synonym_match_candidates(self, species: Species, *, tenant_key: str) -> list[Species]:
        return []

    def upsert_by_normalized_scientific_name(self, species: Species) -> Species:
        species.key = "sp_new"
        self.docs["sp_new"] = species.model_dump(by_alias=True, exclude_none=True)
        return species

    def update(self, key: str, species: Species, *, cleared: tuple[str, ...] = ()) -> Species:
        self.cleared_calls.append(tuple(cleared))
        merged = self.docs[key] | species.model_dump(by_alias=True, exclude_none=True) | {"_key": key}
        for name in cleared:
            assert getattr(species, name) is None
            merged.pop(name, None)
        self.docs[key] = merged
        return Species(**merged)


def _species(kc_plant_type: KcPlantType | None, *, tenant_key: str = _TENANT) -> Species:
    return Species(
        _key="own",
        scientific_name="Ribes rubrum",
        common_names=["Red currant"],
        kc_plant_type=kc_plant_type,
        tenant_key=tenant_key,
    )


def _client(repo: _MergingRepo, *, platform_admin: bool = False) -> TestClient:
    app = FastAPI()
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.include_router(species_router, prefix="/api/v1")
    service = SpeciesService(repo, graph_repo=None)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(key="user_1")
    app.dependency_overrides[get_species_service] = lambda: service
    app.dependency_overrides[get_family_repo] = lambda: SimpleNamespace(get_by_key=lambda _key: None)
    app.dependency_overrides[get_active_tenant_key] = lambda: _TENANT
    app.dependency_overrides[get_creating_tenant_key] = lambda: _TENANT
    app.dependency_overrides[get_active_tenant_context] = lambda: TenantContext(
        tenant_key=_TENANT, tenant_slug="t", user_key="user_1", role=TenantRole.GROWER
    )
    app.dependency_overrides[get_is_platform_admin] = lambda: platform_admin
    return TestClient(app)


def _read(client: TestClient) -> dict:
    resp = client.get("/api/v1/species/own")
    assert resp.status_code == 200, resp.text
    return resp.json()


class TestRead:
    def test_the_response_carries_the_stored_type(self) -> None:
        assert _read(_client(_MergingRepo([_species(KcPlantType.BERRY)])))["kc_plant_type"] == "berry"

    def test_a_species_without_a_type_reads_null(self) -> None:
        body = _read(_client(_MergingRepo([_species(None)])))
        assert "kc_plant_type" in body
        assert body["kc_plant_type"] is None


class TestSet:
    @pytest.mark.parametrize("value", [member.value for member in KcPlantType])
    def test_every_plant_type_can_be_set(self, value: str) -> None:
        repo = _MergingRepo([_species(None)])
        client = _client(repo)
        resp = client.put("/api/v1/species/own", json=_BODY | {"kc_plant_type": value})
        assert resp.status_code == 200, resp.text
        assert resp.json()["kc_plant_type"] == value
        assert _read(client)["kc_plant_type"] == value

    def test_a_create_stores_the_type(self) -> None:
        repo = _MergingRepo([])
        resp = _client(repo).post("/api/v1/species", json=_BODY | {"kc_plant_type": "legumes"})
        assert resp.status_code == 201, resp.text
        assert repo.docs["sp_new"]["kc_plant_type"] == "legumes"

    def test_an_unknown_value_is_a_422_and_writes_nothing(self) -> None:
        repo = _MergingRepo([_species(KcPlantType.BERRY)])
        client = _client(repo)
        resp = client.put("/api/v1/species/own", json=_BODY | {"kc_plant_type": "palm"})
        assert resp.status_code == 422, resp.text
        assert repo.cleared_calls == []
        assert _read(client)["kc_plant_type"] == "berry"


class TestClearAndKeep:
    def test_an_explicit_null_clears_the_type(self) -> None:
        repo = _MergingRepo([_species(KcPlantType.BERRY)])
        client = _client(repo)
        resp = client.put("/api/v1/species/own", json=_BODY | {"kc_plant_type": None})
        assert resp.status_code == 200, resp.text
        assert resp.json()["kc_plant_type"] is None
        # Gone on the next read - although the repository drops a ``None`` on a plain merge.
        assert _read(client)["kc_plant_type"] is None
        assert "kc_plant_type" not in repo.docs["own"]

    def test_a_body_that_omits_the_field_leaves_the_type(self) -> None:
        repo = _MergingRepo([_species(KcPlantType.BERRY)])
        client = _client(repo)
        resp = client.put("/api/v1/species/own", json=_BODY)
        assert resp.status_code == 200, resp.text
        assert resp.json()["kc_plant_type"] == "berry"
        assert _read(client)["kc_plant_type"] == "berry"
        assert repo.cleared_calls == [()]

    def test_the_plain_merge_alone_would_keep_the_type(self) -> None:
        # The double's own falsification: without ``cleared`` a ``None`` does not remove the stored value,
        # which is the repository behaviour the clear path has to get past.
        repo = _MergingRepo([_species(KcPlantType.BERRY)])
        repo.update("own", _species(None))
        assert repo.docs["own"]["kc_plant_type"] == "berry"

    def test_clearing_an_already_empty_type_is_a_plain_edit(self) -> None:
        repo = _MergingRepo([_species(None)])
        resp = _client(repo).put("/api/v1/species/own", json=_BODY | {"kc_plant_type": None})
        assert resp.status_code == 200, resp.text
        assert repo.cleared_calls == [()]


class TestWriteRules:
    def test_a_global_seed_species_is_not_writable_by_a_tenant_member(self) -> None:
        repo = _MergingRepo([_species(KcPlantType.BERRY, tenant_key="")])
        resp = _client(repo).put("/api/v1/species/own", json=_BODY | {"kc_plant_type": None})
        assert resp.status_code in (403, 404), resp.text
        assert repo.docs["own"]["kc_plant_type"] == "berry"

    def test_a_platform_admin_clears_the_type_of_a_global_seed_species(self) -> None:
        repo = _MergingRepo([_species(KcPlantType.BERRY, tenant_key="")])
        client = _client(repo, platform_admin=True)
        resp = client.put("/api/v1/species/own", json=_BODY | {"kc_plant_type": None})
        assert resp.status_code == 200, resp.text
        assert "kc_plant_type" not in repo.docs["own"]
