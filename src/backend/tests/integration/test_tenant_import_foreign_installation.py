"""#3393 (REQ-056 §8.4) - a tenant archive imported into an installation other than the one that wrote it.

Every other export/import test writes the catalogue by hand, with the same ``_key`` on both sides. Here two databases
are migrated and seeded independently through the real startup path, as two installations are. The garden is made
through the real routers, exported and imported through :class:`TenantExportService` with the real repositories;
replaced are the authentication, the step-up (``_service``) and the Celery dispatch (the worker's step is called).

What is measured:

* the premise: the seeded species, phase sequence entry, pest and disease are the same rows under other keys;
* the control: the archive imports into the installation that wrote it, so the garden itself is importable;
* the other installation finds every row by its name, for each catalogue of ``CATALOGUE_KEYS`` and through fields,
  nested values and edges (F-56 acceptance-1);
* a key another row holds there never leads to that row (acceptance-2). ArangoDB draws keys from a counter of the
  server, so two databases of one server never share one, but two servers do: seeded twice on fresh ``arangodb:3.12``
  servers, 26 of 41 pest keys of one named another pest in the other. The fixtures put such rows there.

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
from app.data_access.arango.collections import GRAPH_EDGE_DEFINITIONS
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.domain.engines.catalogue_identity import CATALOGUE_KEYS
from app.domain.engines.tenant_export_engine import TenantExportEngine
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
    """The fixture is what the issue is about; the rows hold keys, and ``catalogue.jsonl`` says what they mean."""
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
    named = {(line["collection"], line["key"]): line for line in parts["catalogue.jsonl"]}
    assert named.keys() >= set(references.items())
    assert named["species", references["species"]]["name"] == {"scientific_name": _SPECIES}
    assert not [line for line in named.values() if line["ambiguous"]]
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


def test_the_archive_imports_into_another_installation(installations: _Installations, tmp_path: Any) -> None:
    finished = _import(installations.other, installations.archive, tmp_path)
    assert finished.status == "completed", finished
    imported = _references(installations.other, finished.target_tenant_key or "")
    assert _identities(installations.other, imported) == _identities(installations.source, installations.references)


@pytest.mark.usefixtures("foreign_keys_taken")
def test_an_import_never_resolves_a_reference_to_another_row(installations: _Installations, tmp_path: Any) -> None:
    """Refusing is right here as well; completing with a different species, phase, pest or disease is not."""
    finished = _import(installations.other, installations.archive, tmp_path)
    if finished.status == "completed":
        imported = _references(installations.other, finished.target_tenant_key or "")
        assert _identities(installations.other, imported) == _identities(installations.source, installations.references)


# ── F-56: every catalogue an archive may refer to ─────────────────────


#: What a row of each catalogue is, written down here and not taken from the code under test.
_EVERY_IDENTITY = _IDENTITY | {
    "botanical_families": "d.name",
    "treatments": "d.name",
    "beneficials": "d.slug",
    "phase_definitions": "d.name",
    "phase_sequences": "d.name",
    "activities": "d.name",
    "workflow_templates": "d.name",
    "nutrient_plans": "d.name",
    "location_types": "d.name",
    "fertilizers": "CONCAT_SEPARATOR('/', d.product_name, d.brand)",
    "substrates": "CONCAT_SEPARATOR('/', d.type, d.brand, d.name_de)",
    "cultivars": "CONCAT(DOCUMENT('species', d.species_key).scientific_name, '/', d.name)",
    "lifecycle_configs": "DOCUMENT('species', d.species_key).scientific_name",
    "growth_phases": (
        "CONCAT(DOCUMENT('species', DOCUMENT('lifecycle_configs', d.lifecycle_key).species_key).scientific_name, "
        "'/', d.name)"
    ),
    "workflow_phases": "CONCAT(DOCUMENT('workflow_templates', d.workflow_template_key).name, '/', d.name)",
    "task_templates": (
        "CONCAT(DOCUMENT('workflow_templates', d.workflow_template_key).name, '/', "
        "DOCUMENT('workflow_phases', d.workflow_phase_key).name, '/', d.name)"
    ),
    "harvest_indicators": (
        "CONCAT(DOCUMENT('species', d.species_key).scientific_name, '/', d.indicator_type, '/', d.measurement_unit)"
    ),
    "starter_kits": "d.kit_id",
    "external_sources": "d.source_key",
    "bed_templates": "d._key",
    "fish_species": "d._key",
    "hardiness_zones": "d._key",
    "overwintering_profile_templates": "d._key",
}
#: These are the same row under the same key in every installation.
_FIXED_KEYS = {"bed_templates", "fish_species", "hardiness_zones", "overwintering_profile_templates"}

#: Shared rows no seed brings, so both installations get them, under different keys.
_ADDED = {
    "cultivars": {"name": "F-56 Matina", "tenant_key": ""},
    "external_sources": {"source_key": "f56-source"},
    "harvest_indicators": {"indicator_type": "color", "measurement_unit": "f56"},
    "lifecycle_configs": {},
    "growth_phases": {"name": "f56-phase"},
}

_GARDEN = "ten-every"


class _Everything(NamedTuple):
    archive: bytes
    #: ``collection -> key`` of the row the garden refers to, in the source.
    keys: dict[str, str]
    #: ``collection -> (field of a site, edge collection)``; ``None`` where the catalogue has no such reference.
    carriers: dict[str, tuple[str | None, str | None]]


def _every_identity(db: Any, collection: str, key: str) -> str | None:
    query = f"FOR d IN {collection} FILTER d._key == @key RETURN {_EVERY_IDENTITY[collection]}"
    return next(iter(db.aql.execute(query, bind_vars={"key": key})), None)


def _add_rows(db: Any, prefix: str) -> None:
    """A species of its own for the added rows, so none of them meets a seeded one."""
    species = f"{prefix}-species"
    db.collection("species").insert(
        {"_key": species, "scientific_name": "Plantago fiftysixi", "scientific_name_normalized": "plantago fiftysixi"}
    )
    for collection, fields in _ADDED.items():
        parent = {"lifecycle_key": f"{prefix}-lifecycle_configs"} if collection == "growth_phases" else {}
        if collection in ("cultivars", "harvest_indicators", "lifecycle_configs"):
            parent = {"species_key": species}
        db.collection(collection).insert({"_key": f"{prefix}-{collection}", **fields, **parent})


def _a_row(db: Any, collection: str) -> str:
    """A shared row nobody else shares the identity with, seeded or added."""
    if collection in _ADDED:
        return f"src-{collection}"
    rows = list(
        db.aql.execute(
            f"FOR d IN {collection} FILTER NOT d.tenant_key LET name = {_EVERY_IDENTITY[collection]} "
            "FILTER name != null AND name != '' SORT name COLLECT n = name INTO g = d._key "
            "FILTER LENGTH(g) == 1 RETURN g[0]"
        )
    )
    assert rows, f"{collection}: neither seeded nor added"
    return str(rows[0])


#: A garden's row an edge can start at: ``collection -> what its model requires``.
_STARTS: dict[str, dict[str, Any]] = {
    "sites": {},
    "species": {},
    "plant_instances": {"species_key": "src-species", "planted_on": "2026-03-01"},
    "substrate_batches": {"batch_id": "start", "volume_liters": 10.0, "mixed_on": "2026-03-01"},
    "tasks": {"name": "Start"},
    "inspections": {},
    "treatment_applications": {},
    "watering_logs": {"volume_liters": 1.0, "plant_keys": ["start-growth_phases"]},
    "harvest_observations": {},
    "fish_stocks": {
        "name": "Start",
        "count": 1,
        "initial_count": 1,
        "avg_weight_g": 50.0,
        "stocking_date": "2026-03-01",
    },
}


def _carriers(collection: str) -> tuple[str | None, str | None]:
    """A declared field of a site and an importable edge that lead into the catalogue, as the named graph has it.

    Not an edge between an own species and what it grows by: it never leads into the catalogue (F-62).
    """
    not_carriers = TenantExportEngine.PROVENANCE_EDGES | set(TenantExportEngine.OWN_SPECIES_EDGES)
    fields = [
        path
        for path, reference in TenantExportEngine.references_of("sites").items()
        if collection in reference.targets and not reference.provenance and "." not in path and path.endswith("_key")
    ]
    edges = sorted(
        str(edge["edge_collection"])
        for edge in GRAPH_EDGE_DEFINITIONS
        if edge["edge_collection"] in TenantExportEngine.IMPORTABLE_EDGES - not_carriers
        and collection in edge["to_vertex_collections"]
        and _start_of(edge["edge_collection"]) is not None
    )
    return (fields[0] if fields else None), (edges[0] if edges else None)


def _start_of(edge_collection: str) -> str | None:
    """The garden's row the edge starts at; ``None`` where none of its starts is in :data:`_STARTS`."""
    (definition,) = [edge for edge in GRAPH_EDGE_DEFINITIONS if edge["edge_collection"] == edge_collection]
    return next((name for name in definition["from_vertex_collections"] if name in _STARTS), None)


@pytest.fixture(scope="module")
def everything(installations: _Installations, tmp_path_factory: pytest.TempPathFactory) -> _Everything:
    """A garden with a field and an edge into every catalogue there is, a bed on a shared substrate and template."""
    source, other = installations.source, installations.other
    _add_rows(source, "src")
    _add_rows(other, "oth")
    lead = f"{_GARDEN}-{LEAD}"
    source.collection("users").insert({"_key": lead, "email": "every@example.com", "display_name": "Lead"})
    source.collection("tenants").insert(
        {
            "_key": _GARDEN,
            "name": "Every",
            "slug": "every",
            "tenant_type": "organization",
            "status": "active",
            "max_members": 10,
            "plan_key": "standard",
            "settings": {},
            "owner_user_key": lead,
        }
    )
    ArangoMembershipRepository(source).create(
        Membership(user_key=lead, tenant_key=_GARDEN, role=TenantRole.LEAD, admin_scopes=[AdminScope.MANAGEMENT])
    )
    keys, carriers = {}, {}
    for collection in CATALOGUE_KEYS:
        keys[collection] = _a_row(source, collection)
        field, edge = carriers[collection] = _carriers(collection)
        site = {"_key": f"site-{collection}", "tenant_key": _GARDEN, "name": collection}
        source.collection("sites").insert(site | ({field: keys[collection]} if field else {}))
        if edge:
            start = _start_of(edge) or ""
            row = {"_key": f"start-{collection}", "tenant_key": _GARDEN, **_STARTS[start]}
            if start == "species":
                name = f"Plantago start {collection}"
                row |= {"scientific_name": name, "scientific_name_normalized": name.lower()}
            if start == "plant_instances":
                row |= {"instance_id": f"START-{collection}"}
            if start == "fish_stocks":
                row |= {"species_key": keys[collection]}
            if start == "sites":
                row = site
            else:
                source.collection(start).insert(row)
            source.collection(edge).insert(
                {"_from": f"{start}/{row['_key']}", "_to": f"{collection}/{keys[collection]}"}
            )
    source.collection("locations").insert(
        {
            "_key": "bed-every",
            "site_key": "site-species",
            "name": "Bed",
            "area_m2": 1.0,
            "template_key": keys["bed_templates"],
            "soil_profile": {"substrate_key": keys["substrates"]},
        }
    )
    archive = _export(_service(source, tmp_path_factory.mktemp("every")), source, _GARDEN)
    return _Everything(archive, keys, carriers)


@pytest.fixture
def own_species_gone(installations: _Installations) -> Iterator[None]:
    """The names of the garden's own species are free again for the next import of the same archive."""
    yield
    other = installations.other
    other.aql.execute("FOR s IN species FILTER s.tenant_key != null AND s.tenant_key != '' REMOVE s IN species")


@pytest.fixture
def every_key_taken(installations: _Installations, everything: _Everything) -> Iterator[None]:
    """The other installation holds every key of the garden for a different row of the same catalogue."""
    other, texts = installations.other, ("name", "scientific_name", "slug", "product_name", "name_de", "kit_id")
    taken = {name: key for name, key in everything.keys.items() if name not in _FIXED_KEYS and name != "location_types"}
    for collection, key in taken.items():
        decoy = {text: f"decoy {collection}" for text in (*texts, "source_key", "indicator_type", "type")}
        decoy["scientific_name_normalized"] = decoy["scientific_name"]
        other.collection(collection).insert({"_key": key, "tenant_key": "", **decoy})
    yield
    for collection, key in taken.items():
        other.collection(collection).delete(key)


def _assert_every_reference(installations: _Installations, everything: _Everything, tenant_key: str) -> None:
    other = installations.other
    wanted = {name: _every_identity(installations.source, name, key) for name, key in everything.keys.items()}
    sites = {row["name"]: row for row in other.collection("sites").find({"tenant_key": tenant_key})}
    assert sites.keys() == wanted.keys()
    for collection, (field, edge) in everything.carriers.items():
        if field:
            assert _every_identity(other, collection, sites[collection][field]) == wanted[collection], collection
        if edge:
            query = f"FOR e IN {edge} FILTER DOCUMENT(e._from).tenant_key == @tenant RETURN SPLIT(e._to, '/')"
            ends = list(other.aql.execute(query, bind_vars={"tenant": tenant_key}))
            assert [name for name, _ in ends] == [collection], f"{collection}: {edge}"
            assert _every_identity(other, collection, ends[0][1]) == wanted[collection], f"{collection}: {edge}"
    (bed,) = other.collection("locations").find({"site_key": sites["species"]["_key"]})
    assert _every_identity(other, "bed_templates", bed["template_key"]) == wanted["bed_templates"]
    substrate = bed["soil_profile"]["substrate_key"]
    assert _every_identity(other, "substrates", substrate) == wanted["substrates"]


@pytest.mark.usefixtures("own_species_gone")
def test_every_catalogue_is_reached_and_keeps_its_meaning(
    installations: _Installations, everything: _Everything, tmp_path: Any
) -> None:
    """Acceptance-1 over the whole identity table: a new catalogue without a carrier here turns this red."""
    assert everything.keys.keys() == CATALOGUE_KEYS.keys() == _EVERY_IDENTITY.keys()
    unreached = {name for name, carrier in everything.carriers.items() if carrier == (None, None)}
    # The template through the bed's provenance reference; no row of a garden refers to a starter kit.
    assert unreached <= {"bed_templates", "starter_kits"}
    before = _shared_catalogue(installations.other)

    finished = _import(installations.other, everything.archive, tmp_path)

    assert finished.status == "completed", finished
    assert "nulled_references" not in finished.report
    _assert_every_reference(installations, everything, finished.target_tenant_key or "")
    assert _shared_catalogue(installations.other) == before


@pytest.mark.usefixtures("every_key_taken", "own_species_gone")
def test_no_reference_follows_its_old_key_to_another_row(
    installations: _Installations, everything: _Everything, tmp_path: Any
) -> None:
    """Acceptance-2 for every catalogue, in fields, in edges and in ``soil_profile.substrate_key``."""
    finished = _import(installations.other, everything.archive, tmp_path)
    assert finished.status == "completed", finished
    _assert_every_reference(installations, everything, finished.target_tenant_key or "")


def _shared_catalogue(db: Any) -> dict[str, dict[str, Any]]:
    """Every shared row of every catalogue, as stored."""
    return {
        name: {row["_key"]: row["_rev"] for row in db.collection(name) if not row.get("tenant_key")}
        for name in CATALOGUE_KEYS
    }
