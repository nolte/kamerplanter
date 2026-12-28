"""#3393 (REQ-056 §8.4) - a tenant archive imported into an installation other than the one that wrote it.

Every other export/import test writes the catalogue by hand, with the same ``_key`` on both sides. Here two databases
are migrated and seeded independently through the real startup path, as two installations are. The garden is made
through the real routers, exported and imported through :class:`TenantExportService` with the real repositories;
replaced are the authentication, the step-up (``_service``) and the Celery dispatch (the worker's step is called).

What is measured:

* the premise: the seeded species, phase sequence entry, pest and disease are the same rows under other keys;
* the control: the archive imports into the installation that wrote it, so the garden itself is importable;
* today the other installation refuses it (``IMPORT_MISSING_CATALOG_ENTRIES``) - the desired import is a strict xfail;
* the refusal rests on the keys being *absent*. ArangoDB draws them from a counter of the server, so two databases of
  one server never share one, but two servers do: seeded twice on fresh ``arangodb:3.12`` servers, 26 of 41 pest keys
  of one named another pest in the other. Such a key passes the check - the second strict xfail.

Locally it needs a database::

    docker run -d --rm -p 127.0.0.1:8529:8529 -e ARANGO_ROOT_PASSWORD=rootpassword arangodb:3.12
    pytest tests/integration/test_tenant_import_foreign_installation.py -v
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, NamedTuple

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.ipm.tenant_router import router as ipm_router
from app.api.v1.locations.tenant_router import router as locations_router
from app.api.v1.plant_instances.tenant_router import router as plants_router
from app.api.v1.sites.tenant_router import router as sites_router
from app.common.auth import ACTIVE_TENANT_HEADER, get_current_user
from app.common.enums import AdminScope, TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.domain.models.membership import Membership
from app.domain.models.tenant_export import TenantImportRequest
from app.migrations.framework.runner import run_pending_migrations
from app.migrations.seeds.registry import run_seeds
from tests.integration.test_tenant_export_roundtrip import (
    ADMIN,
    LEAD,
    _export,
    _parts,
    _person,
    _request_and_run,
    _service,
)
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("two seeded installations live on a real server"),
]

_TENANT, _SLUG = "ten-move", "moving-garden"
_LEAD = f"{_TENANT}-{LEAD}"
_SPECIES, _PEST, _DISEASE = "Solanum lycopersicum", "Tetranychus urticae", "Botrytis cinerea"

#: What a catalogue row is, whatever its key: ``collection -> AQL expression over the row ``d``.
_IDENTITY = {
    "species": "d.scientific_name",
    "pests": "d.scientific_name",
    "diseases": "d.scientific_name",
    "phase_sequence_entries": (
        "CONCAT(DOCUMENT('phase_sequences', d.phase_sequence_key).name, '/', "
        "DOCUMENT('phase_definitions', d.phase_definition_key).name)"
    ),
}


class _Installations(NamedTuple):
    source: Any
    other: Any
    archive: bytes
    #: ``collection -> key`` of the catalogue rows the garden points at, in the source.
    references: dict[str, str]


def _install(patch: pytest.MonkeyPatch, name: str) -> tuple[Any, Any]:
    """A fresh installation as the first boot leaves it, plus the platform admin who imports."""
    system, database = create_database(name)
    bind_database(patch, database)
    run_pending_migrations(database)
    run_seeds(database)
    database.collection("users").insert({"_key": ADMIN, "email": "admin@example.com", "display_name": "Admin"})
    platform = {"_key": "platform", "name": "Platform", "slug": "platform", "is_platform": True, "status": "active"}
    database.collection("tenants").insert({**platform, "owner_user_key": ADMIN})
    ArangoMembershipRepository(database).create(
        Membership(user_key=ADMIN, tenant_key="platform", role=TenantRole.LEAD, admin_scopes=[AdminScope.MANAGEMENT])
    )
    return system, database


def _post(client: TestClient, path: str, body: dict[str, Any]) -> dict[str, Any]:
    response = client.post(f"/api/v1/t/{_SLUG}{path}", json=body)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def _key_of(db: Any, collection: str, scientific_name: str) -> str:
    (row,) = list(db.collection(collection).find({"scientific_name": scientific_name}))
    return str(row["_key"])


def _identity(db: Any, collection: str, key: str) -> str | None:
    """What the row ``key`` of a catalogue *is*; ``None`` when the installation has no such key."""
    query = f"FOR d IN {collection} FILTER d._key == @key RETURN {_IDENTITY[collection]}"
    return next(iter(db.aql.execute(query, bind_vars={"key": key})), None)


def _keys_by_identity(db: Any, collection: str) -> dict[str, str]:
    rows = list(db.aql.execute(f"FOR d IN {collection} RETURN [{_IDENTITY[collection]}, d._key]"))
    keys = dict(rows)
    assert len(keys) == len(rows) > 0, f"{collection}: the identity is not unique"
    return keys


def _plant_a_garden(db: Any) -> None:
    """A bed with a tomato on the phase the service gives it and an inspection that found a pest and a disease."""
    db.collection("users").insert({"_key": _LEAD, "email": "lead@example.com", "display_name": "Lead"})
    tenant = {"_key": _TENANT, "name": "Garden", "slug": _SLUG, "tenant_type": "organization", "status": "active"}
    limits = {"max_members": 10, "plan_key": "standard", "settings": {}}
    db.collection("tenants").insert({**tenant, **limits, "owner_user_key": _LEAD})
    scopes = [AdminScope.MANAGEMENT, AdminScope.TECHNICAL]
    ArangoMembershipRepository(db).create(
        Membership(user_key=_LEAD, tenant_key=_TENANT, role=TenantRole.LEAD, admin_scopes=scopes)
    )
    app = FastAPI()
    for router in (sites_router, locations_router, plants_router, ipm_router):
        app.include_router(router, prefix="/api/v1/t/{tenant_slug}")
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: _person(_LEAD)
    client = TestClient(app, headers={ACTIVE_TENANT_HEADER: _SLUG})

    site = _post(client, "/sites", {"name": "Plot"})["key"]
    bed = _post(client, "/locations", {"name": "Bed", "site_key": site, "location_type_key": "bed", "area_m2": 2.0})
    plant = _post(
        client,
        "/plant-instances",
        {
            "instance_id": "TOMATO-1",
            "species_key": _key_of(db, "species", _SPECIES),
            "planted_on": "2026-05-01",
            "location_key": bed["key"],
        },
    )
    findings = {
        "detected_pest_keys": [_key_of(db, "pests", _PEST)],
        "detected_disease_keys": [_key_of(db, "diseases", _DISEASE)],
    }
    _post(client, f"/ipm/plants/{plant['key']}/inspections", {"pressure_level": "low", **findings})


def _references(db: Any, tenant_key: str) -> dict[str, str]:
    """The catalogue keys the tenant's one plant and its one inspection hold."""
    (plant,) = list(db.collection("plant_instances").find({"tenant_key": tenant_key}))
    (inspection,) = list(db.collection("inspections").find({"tenant_key": tenant_key}))
    (pest,), (disease,) = inspection["detected_pest_keys"], inspection["detected_disease_keys"]
    return {
        "species": plant["species_key"],
        "phase_sequence_entries": plant["current_phase_key"],
        "pests": pest,
        "diseases": disease,
    }


def _identities(db: Any, references: dict[str, str]) -> dict[str, str | None]:
    return {collection: _identity(db, collection, key) for collection, key in references.items()}


@pytest.fixture(scope="module")
def installations(tmp_path_factory: pytest.TempPathFactory) -> Iterator[_Installations]:
    names = run_database_name("import_foreign_source"), run_database_name("import_foreign_other")
    with pytest.MonkeyPatch.context() as patch:
        _, other = _install(patch, names[1])
        system, source = _install(patch, names[0])  # last, so the routers below run against it
        _plant_a_garden(source)
        archive = _export(_service(source, tmp_path_factory.mktemp("export")), source, _TENANT)
        yield _Installations(source, other, archive, _references(source, _TENANT))
        for name in names:
            system.delete_database(name)


@pytest.fixture
def foreign_keys_taken(installations: _Installations) -> Iterator[None]:
    """The other installation holds every key the garden points at - for a different row of the same catalogue."""
    database, moved = installations.other, []
    for collection, key in installations.references.items():
        rows = database.collection(collection)
        original = next(row for row in rows.all() if _differs(installations, collection, row["_key"]))
        rows.delete(original["_key"])
        rows.insert({**{k: v for k, v in original.items() if k[:1] != "_"}, "_key": key})
        moved.append((rows, key, original))
    yield
    for rows, key, original in moved:
        rows.delete(key)
        rows.insert({k: v for k, v in original.items() if k not in ("_id", "_rev")})


def _differs(installations: _Installations, collection: str, key: str) -> bool:
    wanted = _identity(installations.source, collection, installations.references[collection])
    return _identity(installations.other, collection, key) != wanted


def _import(db: Any, archive: bytes, store: Any) -> TenantImportRequest:
    return _request_and_run(_service(db, store), archive, {})


def test_the_garden_points_at_seeded_rows_by_their_key(installations: _Installations) -> None:
    """The fixture is what the issue is about, and the archive names those rows by nothing but the key."""
    references = installations.references
    assert _identities(installations.source, references) == {
        "species": _SPECIES,
        "phase_sequence_entries": _identity(
            installations.source, "phase_sequence_entries", references["phase_sequence_entries"]
        ),
        "pests": _PEST,
        "diseases": _DISEASE,
    }
    assert _identity(installations.source, "phase_sequence_entries", references["phase_sequence_entries"])
    parts = _parts(installations.archive)
    assert not [name for name in parts if name.split("/")[-1].removesuffix(".jsonl") in _IDENTITY]
    (plant,) = parts["collections/plant_instances.jsonl"]
    assert (plant["species_key"], plant["current_phase_key"]) == (
        references["species"],
        references["phase_sequence_entries"],
    )


@pytest.mark.parametrize("collection", sorted(_IDENTITY))
def test_two_installations_seed_the_same_rows_under_other_keys(installations: _Installations, collection: str) -> None:
    source = _keys_by_identity(installations.source, collection)
    other = _keys_by_identity(installations.other, collection)
    assert source.keys() == other.keys()
    assert not set(source.values()) & set(other.values())


def test_the_archive_imports_into_the_installation_that_wrote_it(installations: _Installations, tmp_path: Any) -> None:
    """The control: with the same garden and the same path, only the installation differs from the tests below."""
    finished = _import(installations.source, installations.archive, tmp_path)
    assert finished.status == "completed", finished
    assert finished.target_tenant_key and finished.target_tenant_key != _TENANT
    assert _references(installations.source, finished.target_tenant_key) == installations.references


def test_another_installation_refuses_the_archive_today(installations: _Installations, tmp_path: Any) -> None:
    """The defect as it is: goes with the xfail below. Every reference is refused, and nothing is written."""
    tenants = installations.other.collection("tenants").count()
    finished = _import(installations.other, installations.archive, tmp_path)
    assert (finished.status, finished.failure_reason) == ("failed", "IMPORT_MISSING_CATALOG_ENTRIES")
    assert finished.failure_entries == sorted(f"{name}/{key}" for name, key in installations.references.items())
    assert finished.target_tenant_key is None
    assert installations.other.collection("tenants").count() == tenants


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="#3393: catalogue references travel by installation-local _key; the other installation refuses the archive",
)
def test_the_archive_imports_into_another_installation(installations: _Installations, tmp_path: Any) -> None:
    finished = _import(installations.other, installations.archive, tmp_path)
    assert finished.status == "completed", finished
    imported = _references(installations.other, finished.target_tenant_key or "")
    assert _identities(installations.other, imported) == _identities(installations.source, installations.references)


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="#3393: a key the other installation uses for another row passes the check; the garden changes its meaning",
)
@pytest.mark.usefixtures("foreign_keys_taken")
def test_an_import_never_resolves_a_reference_to_another_row(installations: _Installations, tmp_path: Any) -> None:
    """Refusing is right here as well; completing with a different species, phase, pest or disease is not."""
    finished = _import(installations.other, installations.archive, tmp_path)
    if finished.status == "completed":
        imported = _references(installations.other, finished.target_tenant_key or "")
        assert _identities(installations.other, imported) == _identities(installations.source, installations.references)
