"""#2138 (REQ-056 AK-30, AK-32, AK-33, AK-34) — a tenant archive survives the trip, and an import touches no one else.

Only a real server can say whether the export reads what the tenant-erasure predicate
selects, whether the import's new keys and rewritten references land, and whether a
restore into a database that holds another tenant leaves that tenant alone. Measured
here through :class:`TenantExportService` with the real ArangoDB repositories, a
real local-fs object store and the step-up verifier replaced (the step-up rule is the
unit tier's, ``test_tenant_export_service.py``).

* **Roundtrip (AK-32).** Tenant A is exported from one database, the archive is
  imported through the full request → task path into an empty one (catalogue only),
  the new tenant is exported again. The second archive equals the first once every
  source key is substituted by its new key — the substitution here is a plain
  string replacement over every value, independent of the import's declarations, so
  a reference the import failed to rewrite shows up as a difference. Unmapped
  accounts read ``_anonymized``.
* **Restore beside another tenant (AK-33).** A is exported, then lost, then B keeps
  working; the archive is imported into the *same* database. No document of B
  changes (``_rev``), no pre-existing key is reused.
* **What never leaves (AK-30).** E-mail addresses, password and API-key hashes,
  invitation tokens, integration secrets and B's rows are seeded with markers; none
  is in the archive bytes.
* **Refusals (AK-34).** A missing global catalogue row refuses the import with the
  list and writes nothing; a failure mid-write leaves no tenant and no row behind.
* **A crafted archive (PR #2267 review SEC-001/-002/-003).** Rows without the source
  tenant's key and an edge between two global catalogue rows are refused before a
  single document is written; an archive this installation did not sign imports as
  unverified.
* **Unreachable until done, swept when dead (SEC-007).** The new tenant is
  ``importing`` with inactive memberships while rows are written, ``active`` after;
  an import whose run died is erased through the tenant-erasure inventory by the
  hourly sweep.

Locally::

    docker run -d -p 127.0.0.1:8529:8529 -e ARANGO_ROOT_PASSWORD=rootpassword arangodb:3.12
    pytest tests/integration/test_tenant_export_roundtrip.py -v
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from arango import ArangoClient

from app.common.async_bridge import run_async
from app.common.exceptions import TenantImportRefusedError
from app.config.settings import Settings
from app.data_access.arango.collections import PLANT_EVENT_SOURCE_INDEX_FIELDS
from app.data_access.arango.invitation_repository import ArangoInvitationRepository
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.location_assignment_repository import ArangoLocationAssignmentRepository
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.data_access.arango.security_audit_repository import ArangoSecurityAuditRepository
from app.data_access.arango.tenant_export_store import (
    ArangoTenantDataStore,
    ArangoTenantExportRequestRepository,
    ArangoTenantImportRequestRepository,
)
from app.data_access.arango.tenant_repository import ArangoTenantRepository
from app.data_access.arango.user_repository import ArangoUserRepository
from app.data_access.storage.local_fs_adapter import LocalFsStorageAdapter
from app.data_access.timescale.null_observation_repository import NullObservationRepository
from app.data_access.vectordb.noop_reference_index_store import NoopReferenceIndexStore
from app.domain.engines.invitation_engine import InvitationEngine
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.engines.storage.thumbnail_generator import THUMBNAIL_SIZES, thumbnail_key
from app.domain.engines.tenant_engine import TenantEngine
from app.domain.engines.tenant_export_engine import TenantArchiveWriter, read_tenant_archive
from app.domain.engines.tenant_import_engine import TenantImportEngine
from app.domain.models.phase import PhaseHistory
from app.domain.models.plant_event import PlantEvent
from app.domain.models.site import Location
from app.domain.models.tenant_export import TenantImportMemberGrant, TenantImportRequest
from app.domain.models.user import User
from app.domain.services.attachment_service import imported_object_body
from app.domain.services.entitlement_service import EntitlementService
from app.domain.services.security_audit_service import SecurityAuditService
from app.domain.services.tenant_export_service import StepUpFactors, TenantExportService
from app.domain.services.tenant_service import TenantService
from tests.integration.test_plant_event_backfill import Backfill as PlantEvents
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

SOURCE_DB = run_database_name("tenant_export_source")
TARGET_DB = run_database_name("tenant_export_target")

A, B = "ten-a", "ten-b"
#: The bytes of the seeded photo; the attachment row states their true size and hash (the import recomputes both).
PHOTO = b"JPEG"
LEAD, GROWER, ADMIN = "u-lead", "u-grower", "u-admin"
SECRETS = {
    "email": "lead-secret@example.com",
    "password_hash": "$2b$12$PASSWORDHASHMARKERxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
    "api_key_hash": "APIKEYHASHMARKER0123456789",
    "invitation_token": "INVITATIONTOKENMARKER",
    "provider_secret": "PROVIDERSECRETMARKER",
    "weather_key_ref": "gAAAAAWEATHERKEYREFMARKER",
    "foreign_row": "ROW-OF-TENANT-B-MARKER",
}


# ── databases ─────────────────────────────────────────────────────────


def _database(name: str):
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(name):
        system.delete_database(name)
    system.create_database(name)
    database = client.db(name, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    from app.data_access.arango.collections import ensure_collections

    ensure_collections(database)
    return system, database


@pytest.fixture
def source(tmp_path):
    system, database = _database(SOURCE_DB)
    _seed_catalogue(database)
    yield database
    system.delete_database(SOURCE_DB)


@pytest.fixture
def target():
    system, database = _database(TARGET_DB)
    _seed_catalogue(database)
    yield database
    system.delete_database(TARGET_DB)


def _seed_catalogue(db) -> None:
    db.collection("botanical_families").insert({"_key": "fam-1", "name": "Solanaceae"})
    db.collection("species").insert(
        {"_key": "sp-global", "scientific_name": "Solanum lycopersicum", "tenant_key": "", "family_key": "fam-1"}
    )
    # A growth phase is named through the species of its life cycle (F-56): without one nothing says which it is.
    db.collection("lifecycle_configs").insert({"_key": "lc-global", "species_key": "sp-global"})
    db.collection("growth_phases").insert({"_key": "gp-veg", "name": "vegetative", "lifecycle_key": "lc-global"})
    db.collection("pests").insert({"_key": "pest-1", "scientific_name": "Tetranychus urticae"})
    db.collection("users").insert(
        {"_key": ADMIN, "email": "admin@example.com", "display_name": "Admin", "account_type": "human"}
    )
    db.collection("tenants").insert(
        {"_key": "platform", "name": "Platform", "slug": "platform", "owner_user_key": ADMIN, "is_platform": True}
    )
    db.collection("memberships").insert(
        {"user_key": ADMIN, "tenant_key": "platform", "role": "lead", "admin_scopes": ["management"], "is_active": True}
    )


def _underlay(attachment_key: str) -> dict[str, Any]:
    return {
        "attachment_key": attachment_key,
        "calibration": {"p1_px": [100, 200], "p2_px": [500, 200], "distance_m": 4.0},
        "origin": [1.0, 5.0],
        "rotation_deg": 0.0,
        "opacity": 0.5,
    }


#: A bed's soil hazards as ``BedSoilHazardService`` stores them: key, date and a source category - no person.
_SOIL_HAZARDS = [
    {"hazard": "clubroot", "confirmed_at": "2025-06-01", "source": "lab_test"},
    {"hazard": "juglone", "confirmed_at": "2019-03-01", "source": "clear_symptoms"},
]


def _seed_tenant(db, tenant: str, *, marker: str = "") -> dict[str, str]:
    """A small but connected tenant: places, plants, diary, IPM, a task, a photo and edges."""
    db.collection("tenants").insert(
        {
            "_key": tenant,
            "name": f"Garden {tenant}",
            "slug": f"garden-{tenant}",
            "tenant_type": "organization",
            "owner_user_key": f"{tenant}-{LEAD}",
            "status": "active",
            "max_members": 10,
            "plan_key": "standard",
            # What v0110 stamps on every organisation tenant; the import drops both (DEC-30) and checks the rest.
            "settings": {"record_keeping": "legacy", "organization_kind": "unknown_legacy"},
        }
    )
    for user, email in ((f"{tenant}-{LEAD}", f"{tenant}-{SECRETS['email']}"), (f"{tenant}-{GROWER}", None)):
        db.collection("users").insert(
            {
                "_key": user,
                "email": email or f"{user}@example.com",
                "display_name": f"Name {user}",
                "password_hash": SECRETS["password_hash"],
                "account_type": "human",
            }
        )
    memberships = ArangoMembershipRepository(db)
    from app.domain.models.membership import Membership

    memberships.create(
        Membership(
            user_key=f"{tenant}-{LEAD}",
            tenant_key=tenant,
            role="lead",
            admin_scopes=["management", "technical"],
            joined_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    memberships.create(
        Membership(user_key=f"{tenant}-{GROWER}", tenant_key=tenant, role="grower", joined_at=datetime(2026, 2, 1))
    )
    k = {
        name: f"{tenant}-{name}" for name in ("site", "loc", "slot", "plant", "sp-own", "diary", "insp", "task", "att")
    }
    db.collection("sites").insert(
        {
            "_key": k["site"],
            "tenant_key": tenant,
            "name": f"Site {tenant} {marker}",
            # REQ-053 GP-FR-033: the plan's underlay names the tenant's own attachment (rewritten on import).
            "plan": {
                "plan_revision": 1,
                "north_angle_deg": 0.0,
                "default_grid_m": 0.1,
                "adjacency_factor": 1.5,
                "underlay": _underlay(k["att"]),
            },
        }
    )
    # #2888 F-20 (R19): the bed's soil hazards travel with the tenant archive. F-32 acceptance-3: the lighting is a
    # structure-strict model (``extra="forbid"``, strict numbers) the import's document check must accept as stored.
    db.collection("locations").insert(
        {
            "_key": k["loc"],
            "site_key": k["site"],
            "name": "Bed 1",
            "area_m2": 2.0,
            "soil_hazards": _SOIL_HAZARDS,
            "lighting": {"lamp_height_cm": 180.0, "canopy_distance_cm": 40.0},
        }
    )
    db.collection("slots").insert({"_key": k["slot"], "location_key": k["loc"], "slot_id": "BED1_S1"})
    db.collection("species").insert(
        {
            "_key": k["sp-own"],
            "scientific_name": f"Capsicum {tenant}",
            "scientific_name_normalized": f"capsicum {tenant}",
            "tenant_key": tenant,
            "family_key": "fam-1",
        }
    )
    # REQ-003 §3a (F-58): own phase targets, for a catalogue species and for the tenant's own.
    for species, values in (("sp-global", {"photoperiod_hours": 16.0}), (k["sp-own"], {"no_vpd_target": True})):
        db.collection("garden_phase_targets").insert(
            {"tenant_key": tenant, "species_key": species, "phase_name": "vegetative", **values}
        )
    db.collection("attachments").insert(
        {
            "_key": k["att"],
            "tenant_key": tenant,
            "storage_key": f"t/{tenant}/plant/2026/10/{k['att']}.jpg",
            "created_by": f"{tenant}-{LEAD}",
            "mime_type": "image/jpeg",
            "byte_size": len(PHOTO),
            "sha256": hashlib.sha256(PHOTO).hexdigest(),
            "original_filename": "p.jpg",
            "category": "plant",
        }
    )
    db.collection("plant_instances").insert(
        {
            "_key": k["plant"],
            "tenant_key": tenant,
            "instance_id": "P-1",
            "species_key": "sp-global",
            "planted_on": "2026-03-01",
            "location_key": k["loc"],
            "slot_key": k["slot"],
            "site_key": k["site"],
            "current_phase_key": "gp-veg",
            "photo_refs": [k["att"]],
            "cover_photo_ref": k["att"],
            "mother_key": "dangling-plant-of-nobody",
        }
    )
    db.collection("plant_diary_entries").insert(
        {
            "_key": k["diary"],
            "tenant_key": tenant,
            "plant_key": k["plant"],
            "created_by": f"{tenant}-{LEAD}",
            "entry_type": "observation",
            "text": "First leaves",
        }
    )
    db.collection("inspections").insert(
        {
            "_key": k["insp"],
            "tenant_key": tenant,
            "plant_key": k["plant"],
            "inspected_by_key": f"{tenant}-{GROWER}",
            "findings": [{"pest_key": "pest-1", "severity": "low", "symptom": "leaf spots"}],
        }
    )
    db.collection("tasks").insert(
        {
            "_key": k["task"],
            "tenant_key": tenant,
            "entity_type": "plant_instance",
            "entity_key": k["plant"],
            "assigned_to_user_key": f"{tenant}-{GROWER}",
            "name": f"Water {marker}",
        }
    )
    db.collection("contains").insert({"_from": f"sites/{k['site']}", "_to": f"locations/{k['loc']}"})
    db.collection("incompatible_with").insert({"_from": f"species/{k['sp-own']}", "_to": "species/sp-global"})
    db.collection("belongs_to_family").insert({"_from": f"species/{k['sp-own']}", "_to": "botanical_families/fam-1"})
    # Secrets that must never reach an archive (AK-30).
    db.collection("api_keys").insert(
        {"user_key": f"{tenant}-{LEAD}", "tenant_scope": tenant, "key_hash": f"{SECRETS['api_key_hash']}-{tenant}"}
    )
    db.collection("invitations").insert(
        {"tenant_key": tenant, "token_hash": f"{SECRETS['invitation_token']}-{tenant}", "email": "x@example.com"}
    )
    db.collection("ai_provider_configs").insert({"tenant_key": tenant, "api_key_encrypted": SECRETS["provider_secret"]})
    db.collection("weather_source_configs").insert(
        {
            "tenant_key": tenant,
            "site_key": k["site"],
            "sources": [
                {
                    "source_name": "owm",
                    "kind": "public",
                    "config": {"api_key_ref": SECRETS["weather_key_ref"]},
                }
            ],
        }
    )
    return k


# ── service wiring ────────────────────────────────────────────────────


SIGNING_KEY = b"integration-installation-key-0123456789"
_PHOTO_TYPES = ("image/jpeg", "image/png", "image/webp")
SALT = "tenant-export-salt-not-a-secret-0123456789"


def _service(
    db,
    storage_root: Path,
    *,
    signing_key: bytes | None = SIGNING_KEY,
    readings: Any = None,
    stored_body: Callable[[bytes, str], bytes] | None = None,
    allowed_mime_types: Callable[[str], list[str]] | None = None,
    rebuild_timelines: Callable[[str], None] | None = None,
) -> TenantExportService:
    from app.data_access.arango.tenant_erasure_executor import ArangoTenantErasureExecutor
    from app.data_access.arango.tenant_erasure_repository import ArangoTenantErasureRepository

    tenant_repo = ArangoTenantRepository(db)
    membership_repo = ArangoMembershipRepository(db)
    audit = SecurityAuditService(ArangoSecurityAuditRepository(db))
    entitlements = EntitlementService(plan_repo=None, tenant_repo=tenant_repo)
    step_up = MagicMock()
    storage = LocalFsStorageAdapter(
        str(storage_root), "http://storage.invalid", "test-signing-secret", max_object_size_bytes=50 * 1024 * 1024
    )
    tenant_service = TenantService(
        tenant_repo=tenant_repo,
        membership_repo=membership_repo,
        invitation_repo=ArangoInvitationRepository(db),
        assignment_repo=ArangoLocationAssignmentRepository(db),
        tenant_engine=TenantEngine(),
        membership_engine=MembershipEngine(),
        invitation_engine=InvitationEngine(),
        security_audit=audit,
        step_up_verifier=step_up,
        entitlements=entitlements,
        storage_adapter=storage,
        reference_index_store=NoopReferenceIndexStore(),
        # F-16: with a time-series database the tenant erasure (rollback, sweep) deletes the tenant's readings there.
        observation_repo=readings if readings is not None else NullObservationRepository(),
        tenant_erasure_executor=ArangoTenantErasureExecutor(db),
        tenant_erasure_repo=ArangoTenantErasureRepository(db),
        tombstone_salt=SALT,
    )
    return TenantExportService(
        store=ArangoTenantDataStore(db),
        export_repo=ArangoTenantExportRequestRepository(db),
        import_repo=ArangoTenantImportRequestRepository(db),
        tenant_repo=tenant_repo,
        membership_repo=membership_repo,
        user_repo=ArangoUserRepository(db),
        tenant_service=tenant_service,
        storage=storage,
        step_up_verifier=step_up,
        security_audit=audit,
        entitlements=entitlements,
        signing_key=signing_key,
        allowed_mime_types=allowed_mime_types or (lambda category: list(_PHOTO_TYPES)),
        max_object_bytes=10 * 1024 * 1024,
        readings=readings,
        stored_body=stored_body,
        rebuild_timelines=rebuild_timelines,
    )


def _grant(email: str, role: str = "lead", scopes: tuple[str, ...] = ("management", "technical")) -> dict:
    return {"email": email, "role": role, "admin_scopes": list(scopes)}


async def _put(storage, key: str, data: bytes) -> None:
    async def chunks():
        yield data

    await storage.put_object(key, chunks(), "image/jpeg")


def _person(key: str) -> User:
    return User(key=key, email=f"{key}@example.com", display_name=key)


def _export(service: TenantExportService, db, tenant: str) -> bytes:
    """Request (as the tenant's lead) and run an export; the archive's bytes."""
    request = service.request_export(
        requester=_person(f"{tenant}-{LEAD}"),
        authenticated_with_api_key=False,
        origin="tenant_management",
        factors=StepUpFactors(password="pw"),
        client_ip=None,
        slug=db.collection("tenants").get(tenant)["slug"],
    )
    done = run_async(service.run_export(request.key or ""))
    assert done is not None and done.status == "completed", done
    stream = run_async(service.open_download(done))

    async def read() -> bytes:
        return b"".join([chunk async for chunk in stream])

    return run_async(read())


def _parts(archive: bytes) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for name in z.namelist():
            if name.endswith(".jsonl"):
                out[name] = [json.loads(line) for line in z.read(name).splitlines() if line.strip()]
    return out


def _substitute(value: Any, table: dict[str, str]) -> Any:
    if isinstance(value, str):
        collection, slash, key = value.partition("/")
        if slash and not value.startswith("t/") and key in table:
            return f"{collection}/{table[key]}"  # a document id (_from/_to)
        for old, new in table.items():
            if value == old:
                return new
            if old.startswith("t/") and value.startswith(old):
                return new + value[len(old) :]
        return value
    if isinstance(value, list):
        return [_substitute(item, table) for item in value]
    if isinstance(value, dict):
        return {name: _substitute(inner, table) for name, inner in value.items()}
    return value


# ── tests ─────────────────────────────────────────────────────────────


def test_roundtrip_export_import_export_differs_only_in_keys(source, target, tmp_path) -> None:
    seeded = _seed_tenant(source, A)
    _seed_tenant(source, B, marker=SECRETS["foreign_row"])
    src = _service(source, tmp_path / "src-store")
    run_async(_put(src._storage, f"t/{A}/plant/2026/10/{seeded['att']}.jpg", b"JPEG"))

    first = _export(src, source, A)

    # AK-30 — no secret and no row of B in the bytes (also not compressed: read every part).
    with zipfile.ZipFile(io.BytesIO(first)) as z:
        unpacked = b"".join(z.read(name) for name in z.namelist())
    for name, secret in SECRETS.items():
        assert secret.encode() not in unpacked, name
    assert f"{B}-".encode() not in unpacked

    # Import through the full request → task path into a database that only has the catalogue.
    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "New lead", "account_type": "human"}
    )
    dst = _service(target, tmp_path / "dst-store")
    checked = _prechecked(dst, first)
    # F-17: the pre-check shows the origin and the signature before anything is founded.
    assert (checked.status, checked.verified, checked.target_tenant_key) == ("awaiting_start", True, None)
    assert checked.source_name and [m.user_key for m in checked.member_preview]
    started = _start(dst, checked.key or "", {f"{A}-{LEAD}": _grant("new-lead@example.com")})
    finished = run_async(dst.run_import(started.key or ""))
    assert finished is not None and finished.status == "completed", finished
    new_tenant = finished.target_tenant_key or ""
    assert new_tenant and new_tenant != A
    assert finished.report["plant_instances"] == 1
    assert finished.verified is True  # the same installation key signed it
    # SEC-007 — open only now: the tenant is active and the mapped lead's membership active.
    assert target.collection("tenants").get(new_tenant)["status"] == "active"
    imported_members = list(
        target.aql.execute("FOR m IN memberships FILTER m.tenant_key == @t RETURN m", bind_vars={"t": new_tenant})
    )
    assert [(m["user_key"], m["role"], m["is_active"]) for m in imported_members] == [("new-lead", "lead", True)]
    # #2888 F-20 acceptance-6: the bed's soil hazards arrived and load as the location they belong to.
    (imported_bed,) = list(
        target.aql.execute(
            "FOR s IN sites FILTER s.tenant_key == @t FOR l IN locations FILTER l.site_key == s._key RETURN l",
            bind_vars={"t": new_tenant},
        )
    )
    assert imported_bed["soil_hazards"] == _SOIL_HAZARDS
    assert [entry.hazard for entry in Location.model_validate(imported_bed).soil_hazards] == ["clubroot", "juglone"]

    request = dst.request_export(
        requester=_person("new-lead"),
        authenticated_with_api_key=False,
        origin="tenant_management",
        factors=StepUpFactors(password="pw"),
        client_ip=None,
        slug=target.collection("tenants").get(new_tenant)["slug"],
    )
    done = run_async(dst.run_export(request.key or ""))
    assert done is not None and done.status == "completed"
    stream = run_async(dst.open_download(done))

    async def read() -> bytes:
        return b"".join([chunk async for chunk in stream])

    second = run_async(read())

    # Build the source → target key table from the second archive by content position (one row each).
    one, two = _parts(first), _parts(second)
    table: dict[str, str] = {A: new_tenant, f"t/{A}/": f"t/{new_tenant}/", f"{A}-{LEAD}": "new-lead"}
    for name, rows in one.items():
        if name.startswith("collections/"):
            assert len(rows) == len(two.get(name, [])), name
            for old_row, new_row in zip(sorted(rows, key=lambda r: r["_key"]), two[name], strict=True):
                table[old_row["_key"]] = new_row["_key"]
    table[f"{A}-{GROWER}"] = "_anonymized"

    for name, rows in one.items():
        if name == "members.jsonl":
            continue
        expected = sorted(
            json.dumps(_substitute({k: v for k, v in row.items() if k != "_key"}, table), sort_keys=True)
            for row in rows
        )
        actual = sorted(json.dumps({k: v for k, v in row.items() if k != "_key"}, sort_keys=True) for row in two[name])
        if name == "collections/plant_instances.jsonl":
            # The source's dangling pointer is cleared, never carried (it could name a foreign row).
            expected = [e.replace('"mother_key": "dangling-plant-of-nobody"', '"mother_key": null') for e in expected]
        assert actual == expected, name

    # The object came along under the new tenant's prefix.
    with zipfile.ZipFile(io.BytesIO(second)) as z:
        assert z.read(f"objects/plant/2026/10/{seeded['att']}.jpg") == b"JPEG"
    # The new tenant's members: the mapped lead owns it; the grower was not mapped and is gone.
    members = [m["user_key"] for m in two["members.jsonl"]]
    assert members == ["new-lead"]
    assert target.collection("tenants").get(new_tenant)["owner_user_key"] == "new-lead"


def _timeline(db, tenant: str) -> list[tuple[str, str]]:
    rows = db.collection("plant_events").find({"tenant_key": tenant})
    return sorted((e["event_type"], e["occurred_at"]) for e in rows if e["event_type"] != "moved")


def test_own_targets_of_a_species_the_garden_only_borrowed_do_not_block_its_export(source, target, tmp_path) -> None:
    """REQ-003 §3a (F-58) - before and after the share is revoked, and once the species is gone."""
    _seed_tenant(source, A)
    _seed_tenant(source, B)
    borrowed = f"{B}-sp-own"
    grant = source.collection("tenant_has_access").insert({"_from": f"tenants/{A}", "_to": f"species/{borrowed}"})
    source.collection("garden_phase_targets").insert(
        {"tenant_key": A, "species_key": borrowed, "phase_name": "vegetative", "photoperiod_hours": 14.0}
    )
    src = _service(source, tmp_path / "src")

    def exported() -> tuple[bytes, list[str]]:
        archive = _export(src, source, A)
        return archive, sorted(row["species_key"] for row in _parts(archive)["collections/garden_phase_targets.jsonl"])

    kept = sorted([f"{A}-sp-own", "sp-global"])
    assert exported()[1] == kept
    source.collection("tenant_has_access").delete(grant["_key"])
    archive, keys = exported()
    assert keys == kept
    source.collection("species").delete(borrowed)
    assert exported()[1] == kept

    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "L", "account_type": "human"}
    )
    finished = _request_and_run(
        _service(target, tmp_path / "dst"), archive, {f"{A}-{LEAD}": _grant("new-lead@example.com")}
    )
    assert finished.status == "completed", finished
    assert finished.report["garden_phase_targets"] == 2


def test_both_kinds_of_control_profile_travel(source, target, tmp_path) -> None:
    """F-60 acceptance-6: linked and not linked; one whose species the garden may no longer see is left out."""
    _seed_tenant(source, A)
    _seed_tenant(source, B)
    borrowed = f"{B}-sp-own"
    grant = source.collection("tenant_has_access").insert({"_from": f"tenants/{A}", "_to": f"species/{borrowed}"})
    device = {"transition_days": 7, "is_template": False, "photoperiod_is_critical": True}
    unlinked = {
        "name": "Before",
        "target_photoperiod_hours": 18.0,
        "target_light_ppfd": 600,
        "target_temperature_day_c": 26.0,
        "target_temperature_night_c": 20.0,
        "target_humidity_day_percent": 65,
        "target_humidity_night_percent": 70,
        "target_vpd_kpa": 1.0,
        **device,
    }
    linked = {
        "Shared": {"species_key": "sp-global", "phase_name": "vegetative", **device},
        "Own": {"species_key": f"{A}-sp-own", "phase_name": "vegetative", **device},
        "Borrowed": {"species_key": borrowed, "phase_name": "vegetative", **device},
    }
    profiles = source.collection("phase_control_profiles")
    profiles.insert({"tenant_key": A, **unlinked})
    profiles.insert_many([{"tenant_key": A, "name": name, **fields} for name, fields in linked.items()])
    src = _service(source, tmp_path / "src")

    def exported() -> tuple[bytes, list[str]]:
        archive = _export(src, source, A)
        return archive, sorted(row["name"] for row in _parts(archive)["collections/phase_control_profiles.jsonl"])

    def counted() -> list[int]:
        requests = sorted(source.collection("tenant_export_requests").all(), key=lambda r: r["requested_at"])
        return [r["counts"].get("skipped:phase_control_profiles", 0) for r in requests]

    kept = ["Before", "Own", "Shared"]
    assert exported()[1] == kept
    source.collection("tenant_has_access").delete(grant["_key"])
    archive, names = exported()
    assert names == kept
    source.collection("species").delete(borrowed)
    assert exported()[1] == kept
    assert counted() == [1, 1, 1]

    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "L", "account_type": "human"}
    )
    finished = _request_and_run(
        _service(target, tmp_path / "dst"), archive, {f"{A}-{LEAD}": _grant("new-lead@example.com")}
    )
    assert finished.status == "completed", finished
    assert finished.report["phase_control_profiles"] == 3
    (own_species,) = target.collection("species").find({"tenant_key": finished.target_tenant_key})
    arrived = {row["name"]: row for row in target.collection("phase_control_profiles").all()}
    ignored = {"_key", "_id", "_rev", "tenant_key", "created_at", "updated_at"}
    assert {name: {k: v for k, v in row.items() if k not in ignored} for name, row in arrived.items()} == {
        "Before": unlinked,
        "Shared": {"name": "Shared", **linked["Shared"]},
        "Own": {"name": "Own", **linked["Own"], "species_key": own_species["_key"]},
    }


@pytest.mark.parametrize("grown", [False, True], ids=["nothing grows of it", "a plant of the species"])
def test_a_control_profile_travels_exactly_with_the_own_targets_of_its_species(source, tmp_path, grown) -> None:
    """F-60: both hang on the species alone, so one rule and one moment decide about them.

    A species of another garden goes with them when something else of the garden refers to it (F-56), which is only
    known once every other row is written. A profile left behind alone would be lost without a word.
    """
    _seed_tenant(source, A)
    _seed_tenant(source, B)
    borrowed = f"{B}-sp-own"
    source.collection("tenant_has_access").insert({"_from": f"tenants/{A}", "_to": f"species/{borrowed}"})
    if grown:
        source.collection("plant_instances").insert({"_key": "guest", "tenant_key": A, "species_key": borrowed})
    names = (f"{A}-sp-own", "sp-global", borrowed, "gone")
    source.collection("garden_phase_targets").delete_match({"tenant_key": A})
    for species in names:
        link = {"tenant_key": A, "species_key": species, "phase_name": "vegetative"}
        source.collection("garden_phase_targets").insert({**link, "photoperiod_hours": 14.0})
        source.collection("phase_control_profiles").insert({**link, "name": species})
    target = io.BytesIO()
    tenant = ArangoTenantRepository(source).get_by_key(A)
    assert tenant is not None

    # Not the whole export: on its own, a plant of another garden's species ends it as not importable.
    counts = run_async(_service(source, tmp_path / "src").write_archive(tenant, target, max_bytes=None))

    parts = _parts(target.getvalue())
    targets, profiles = (
        {row["species_key"] for row in parts[f"collections/{name}.jsonl"]}
        for name in ("garden_phase_targets", "phase_control_profiles")
    )
    assert profiles == targets
    assert profiles == {f"{A}-sp-own", "sp-global"} | ({borrowed} if grown else set())
    assert counts["skipped:phase_control_profiles"] == len(set(names) - profiles)


def test_the_timelines_are_told_again_after_an_import(source, target, tmp_path) -> None:
    """REQ-055 PS-EVT-006, F-26 acceptance-4: the archive holds no plant events; the sources in it do."""
    seeded = _seed_tenant(source, A)
    for db in (source, target):
        db.collection("plant_events").add_index(
            {"type": "persistent", "fields": PLANT_EVENT_SOURCE_INDEX_FIELDS, "unique": True}
        )
    (plant,) = source.collection("plant_instances").find({"tenant_key": A})
    source.collection("plant_diary_entries").insert(
        {
            "_key": f"{A}-note",
            "tenant_key": A,
            "plant_key": plant["_key"],
            "entry_type": "observation",
            "text": "a new leaf",
            "created_by": f"{A}-{GROWER}",
            "created_at": "2026-05-04T09:30:00+00:00",
        }
    )
    PlantEvents(source).service.run_plant(plant["_key"], tenant_key=A, token="t")
    before = _timeline(source, A)
    assert {"planted", "journal_entry"} <= {kind for kind, _ in before}
    moved = {"collection": "plant_instances", "key": plant["_key"], "changed_at": "2026-05-01T00:00:00Z"}
    event = {"tenant_key": A, "plant_instance_key": plant["_key"], "event_type": "moved", "source_ref": moved}
    source.collection("plant_events").insert({**event, "occurred_at": moved["changed_at"], "origin": "user"})
    src = _service(source, tmp_path / "src-store")
    run_async(_put(src._storage, f"t/{A}/plant/2026/10/{seeded['att']}.jpg", b"JPEG"))

    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "New lead", "account_type": "human"}
    )
    asked: list[str] = []

    def broker_down(tenant_key: str) -> None:
        asked.append(tenant_key)
        raise ConnectionError("no broker")

    dst = _service(target, tmp_path / "dst-store", rebuild_timelines=broker_down)
    checked = _prechecked(dst, _export(src, source, A))
    started = _start(dst, checked.key or "", {f"{A}-{LEAD}": _grant("new-lead@example.com")})
    finished = run_async(dst.run_import(started.key or ""))
    assert finished is not None and finished.status == "completed", "a broker that is down does not fail the import"
    new_tenant = finished.target_tenant_key or ""
    assert asked == [new_tenant]
    assert _timeline(target, new_tenant) == []

    PlantEvents(target).service.reconcile_tenant(new_tenant)
    assert _timeline(target, new_tenant) == before
    rebuilt = list(target.collection("plant_events").find({"tenant_key": new_tenant}))
    assert {e["origin"] for e in rebuilt} == {"backfill"}
    assert "moved" not in {e["event_type"] for e in rebuilt}
    assert all(PlantEvent(**e).never_posts for e in rebuilt)
    assert f"{A}-{GROWER}" not in str(rebuilt), "an account that did not come along is not named"


def test_restoring_a_beside_b_changes_nothing_of_b(source, tmp_path) -> None:
    _seed_tenant(source, A)
    seeded_b = _seed_tenant(source, B)
    service = _service(source, tmp_path / "store")
    archive = _export(service, source, A)

    # A is lost (its rows removed), B keeps working.
    for name in ("sites", "locations", "slots", "plant_instances", "species", "plant_diary_entries", "inspections"):
        source.aql.execute(
            "FOR d IN @@c FILTER STARTS_WITH(d._key, @p) REMOVE d IN @@c", bind_vars={"@c": name, "p": f"{A}-"}
        )
    source.collection("tasks").update({"_key": seeded_b["task"], "name": "Water after A was lost"})
    source.collection("sites").insert({"_key": "b-site-2", "tenant_key": B, "name": "B grew"})

    def snapshot() -> dict[str, str]:
        out: dict[str, str] = {}
        for info in source.collections():
            if info["system"]:
                continue
            for doc in source.collection(info["name"]).all():
                out[doc["_id"]] = doc["_rev"]
        return out

    before = snapshot()
    finished = run_async(
        service.import_archive(
            read_tenant_archive(io.BytesIO(archive), max_uncompressed_bytes=10**8),
            actor_user_key=ADMIN,
            member_grants={
                f"{A}-{LEAD}": TenantImportMemberGrant(
                    account_key=f"{A}-{LEAD}", role="lead", admin_scopes=["management", "technical"]
                )
            },
            plan_key="standard",
        )
    )
    after = snapshot()

    unchanged = {doc_id: rev for doc_id, rev in before.items() if after.get(doc_id) != rev}
    assert unchanged == {}, "an import changed or removed a document that existed before it"
    new_ids = set(after) - set(before)
    assert new_ids, "the import wrote nothing"
    new_keys = {doc_id.split("/", 1)[1] for doc_id in new_ids}
    assert new_keys.isdisjoint({doc_id.split("/", 1)[1] for doc_id in before})
    restored = list(
        source.aql.execute(
            "FOR p IN plant_instances FILTER p.tenant_key == @t RETURN p", bind_vars={"t": finished.tenant_key}
        )
    )
    assert len(restored) == 1 and restored[0]["species_key"] == "sp-global"
    b_rows = list(source.aql.execute("FOR s IN sites FILTER s.tenant_key == @t RETURN s._key", bind_vars={"t": B}))
    assert sorted(b_rows) == sorted([seeded_b["site"], "b-site-2"])


def test_a_missing_catalogue_entry_fails_the_run_and_writes_nothing(source, target, tmp_path) -> None:
    """AK-34 (REQ-056 v1.9, #3140): the request accepts the archive; the run refuses it, the list is on the record."""
    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    target.collection("pests").delete("pest-1")
    dst = _service(target, tmp_path / "dst")
    tenants_before = target.collection("tenants").count()

    finished = _request_and_run(dst, archive, {})

    assert (finished.status, finished.failure_reason, finished.target_tenant_key) == (
        "failed",
        "IMPORT_MISSING_CATALOG_ENTRIES",
        None,
    )
    stored = target.collection("tenant_import_requests").get(finished.key)
    assert stored["failure_entries"] == stored["missing_catalog_entries"] == ["pests/Tetranychus urticae"]
    assert "upload_storage_key" not in stored  # keepNull: false drops the cleared key
    assert target.collection("tenants").count() == tenants_before
    assert target.collection("tenant_import_requests").count() == 1


def test_a_bed_whose_template_and_substrate_are_gone_imports_with_the_references_cleared(
    source, target, tmp_path, monkeypatch
) -> None:
    """#2528 (REQ-056 §8.4 step 1): a bed's template and substrate are provenance. Gone from both the archive and
    the target's catalogue, they are cleared and counted - not a refusal. A bed naming a system template the target
    has keeps it (the positive control: provenance keys are still resolved against the catalogue). F-56 acceptance-7:
    a substrate the target has under another key is found by its name; one it has twice is cleared, not refused.

    The dangling state is seeded by removing the rows directly - the repository delete would release the bed
    (WP-A) and the archive would carry no dangling key at all."""
    seeded = _seed_tenant(source, A)
    system_template = {"_key": "sys_bed_2x1", "name": "System bed", "location_type_key": "bed"}
    source.collection("bed_templates").insert(system_template)
    target.collection("bed_templates").insert(system_template)
    source.collection("bed_templates").insert({"_key": "tpl-own", "tenant_key": A, "name": "Own"})
    source.collection("substrates").insert({"_key": "sub-own", "tenant_key": A, "name": "Own mix"})
    source.collection("locations").update(
        {"_key": seeded["loc"], "template_key": "tpl-own", "soil_profile": {"substrate_key": "sub-own"}}
    )
    source.collection("locations").insert(
        # F-32 acceptance-3: a bed from before F-20 (no ``soil_hazards``) passes the document check.
        {"_key": "loc-sys", "site_key": seeded["site"], "name": "Bed 2", "area_m2": 1.0, "template_key": "sys_bed_2x1"}
    )
    for number, name in ((3, "Coco"), (4, "Twice")):
        shared = {"type": "coco", "brand": "Acme", "name_de": name}
        source.collection("substrates").insert({"_key": f"src-{name}", **shared})
        for key in (f"dst-{name}", f"dst-{name}-2")[: 2 if name == "Twice" else 1]:
            target.collection("substrates").insert({"_key": key, **shared})
        source.collection("locations").insert(
            {
                "_key": f"loc-{name}",
                "site_key": seeded["site"],
                "name": f"Bed {number}",
                "area_m2": 1.0,
                "soil_profile": {"substrate_key": f"src-{name}"},
            }
        )
    source.collection("bed_templates").delete("tpl-own")
    source.collection("substrates").delete("sub-own")
    archive = _export(_service(source, tmp_path / "src"), source, A)
    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "New lead", "account_type": "human"}
    )
    dst = _service(target, tmp_path / "dst")
    passes = {"needs": 0, "rows": 0}
    real_needs, real_rows = TenantImportEngine._catalogue_needs, TenantExportService._catalogue_rows

    def counted_needs(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        passes["needs"] += 1
        return real_needs(self, *args, **kwargs)

    def counted_rows(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        passes["rows"] += 1
        return real_rows(self, *args, **kwargs)

    monkeypatch.setattr(TenantImportEngine, "_catalogue_needs", counted_needs)
    monkeypatch.setattr(TenantExportService, "_catalogue_rows", counted_rows)

    finished = _request_and_run(dst, archive, {f"{A}-{LEAD}": _grant("new-lead@example.com")})

    assert finished.status == "completed", finished
    # D7: one archive pass per catalogue check. ``_verified_archive`` runs in the pre-check and once more when the
    # started run reads the upload again (F-17), then the run resolves the rows it writes against: three checks.
    assert passes == {"needs": 3, "rows": 3}
    beds = {
        doc["name"]: doc
        for doc in target.aql.execute(
            "FOR s IN sites FILTER s.tenant_key == @t FOR l IN locations FILTER l.site_key == s._key RETURN l",
            bind_vars={"t": finished.target_tenant_key},
        )
    }
    assert beds["Bed 1"].get("template_key") is None
    assert (beds["Bed 1"].get("soil_profile") or {}).get("substrate_key") is None
    assert beds["Bed 2"]["template_key"] == "sys_bed_2x1"
    assert beds["Bed 3"]["soil_profile"]["substrate_key"] == "dst-Coco"
    assert (beds["Bed 4"].get("soil_profile") or {}).get("substrate_key") is None
    # The bed's own template and substrate, the doubled substrate and the mother plant of nobody.
    assert finished.report["nulled_references"] == 4


def test_a_failure_mid_import_leaves_no_tenant_behind(source, target, tmp_path) -> None:
    _seed_tenant(source, A)
    archive = read_tenant_archive(
        io.BytesIO(_export(_service(source, tmp_path / "src"), source, A)), max_uncompressed_bytes=10**8
    )
    dst = _service(target, tmp_path / "dst")
    store = dst._store
    real_insert = store.insert_documents
    calls = {"n": 0}

    def failing_insert(collection: str, documents: list[dict[str, Any]]) -> list[str]:
        calls["n"] += 1
        if calls["n"] == 4:
            raise RuntimeError("disk full")
        return real_insert(collection, documents)

    store.insert_documents = failing_insert  # type: ignore[method-assign]
    counts_before = {
        info["name"]: target.collection(info["name"]).count() for info in target.collections() if not info["system"]
    }

    with pytest.raises(RuntimeError):
        run_async(dst.import_archive(archive, actor_user_key=ADMIN, member_grants={}, plan_key="standard"))

    counts_after = {
        info["name"]: target.collection(info["name"]).count() for info in target.collections() if not info["system"]
    }
    grown = {name: (counts_before[name], n) for name, n in counts_after.items() if n != counts_before[name]}
    # The founding wrote one security-audit row (membership_added) and the rollback's inventory erasure its
    # record (I1 of round 3); both are the proof and stay. No row of the tenant is left.
    assert set(grown) <= {"security_audit_log", "tenant_erasure_records"}, grown


#: The line that names the shared species of :func:`_seed_catalogue`.
_SP_GLOBAL = {"collection": "species", "key": "sp-global", "name": {"scientific_name": "Solanum lycopersicum"}}


def _crafted(
    entries: dict[str, list[dict]],
    edges: dict[str, list[dict]] | None = None,
    catalogue: list[dict[str, Any]] | None = None,
    objects: dict[str, bytes] | None = None,
) -> bytes:
    """An archive written by hand (unsigned), the way an attacker would."""
    buffer = io.BytesIO()
    writer = TenantArchiveWriter(buffer, max_bytes=None)
    writer.write_json("tenant.json", {"name": "Crafted", "slug": "crafted", "settings": {}})
    for name, rows in entries.items():
        writer.write_lines(f"collections/{name}.jsonl", [rows])
    for name, rows in (edges or {}).items():
        writer.write_lines(f"edges/{name}.jsonl", [rows])
    writer.write_lines("catalogue.jsonl", [[_SP_GLOBAL, *(catalogue or [])]])
    writer.write_lines("members.jsonl", [[]])
    for path, data in (objects or {}).items():
        writer.write_object(path, data)
    writer.finish({"format": "kamerplanter-tenant-export/2", "source_tenant_key": "ten-src"})
    return buffer.getvalue()


_PHOTO_PATH = "diary/2026/10/own.jpg"
_RENDITION_PATHS = [thumbnail_key(_PHOTO_PATH, size) for size in THUMBNAIL_SIZES]


@pytest.mark.parametrize(
    ("path", "is_taken"),
    [
        ("diary/2026/10/other.jpg", True),
        ("diary/2026/10/own_t512.jpg", True),
        *((path, False) for path in _RENDITION_PATHS),
        # The same file for a file system without case, and for the local storage (``\\`` is ``/`` there).
        (_RENDITION_PATHS[1].upper(), False),
        (f"{_RENDITION_PATHS[1]}\\", False),
        (f"{_RENDITION_PATHS[1]}\\.", False),
        # Steps the local storage leaves out when it opens the file.
        (f"{_RENDITION_PATHS[1]}/.", False),
        (f"{_RENDITION_PATHS[1]}/./.", False),
        (_RENDITION_PATHS[1].replace("/", "//", 1), False),
        ("diary/2026/./10/other.jpg", False),
    ],
)
def test_an_archive_cannot_put_an_original_where_a_rendition_belongs(target, tmp_path, path, is_taken) -> None:
    """F-41: a rendition is served as free of capture data, to strangers too. An original there would be served."""
    originals = {_PHOTO_PATH: b"own", path: b"original with capture data"}
    attachments = [
        {
            "_key": f"a{number}",
            "tenant_key": "ten-src",
            "storage_key": f"t/ten-src/{name}",
            "mime_type": "image/jpeg",
            "byte_size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "original_filename": "photo.jpg",
            "created_by": "_anonymized",
            "category": "diary",
        }
        for number, (name, data) in enumerate(originals.items())
    ]
    archive = _crafted({"attachments": attachments}, objects=originals)
    finished = _request_and_run(_service(target, tmp_path / "dst"), archive, {})
    stored = {file.read_bytes() for file in (tmp_path / "dst").rglob("*") if file.is_file()}
    if is_taken:
        assert finished.status == "completed", finished
        assert set(originals.values()) <= stored
        return
    assert (finished.status, finished.failure_reason) == ("failed", "IMPORT_FORMAT_UNSUPPORTED")
    named = ("attachments/a1: no place for an original", f"object path not allowed: objects/{path}")
    assert set(finished.failure_entries) & set(named), finished.failure_entries
    assert not set(originals.values()) & stored


@pytest.mark.parametrize(
    ("entries", "edges"),
    [
        # SEC-001 — a "tenant" species with no tenant key would become a global catalogue row.
        ({"species": [{"_key": "evil", "scientific_name": "Evilus globalis", "tenant_key": ""}]}, None),
        ({"species": [{"_key": "evil", "scientific_name": "Evilus globalis"}]}, None),
        # SEC-002 — an edge between two global rows rewrites the catalogue for everybody.
        (
            {"sites": [{"_key": "s1", "tenant_key": "ten-src", "name": "Site"}]},
            {"belongs_to_family": [{"_from": "species/sp-global", "_to": "botanical_families/fam-1"}]},
        ),
        # SEC-002 — an access grant is never imported.
        (
            {"sites": [{"_key": "s1", "tenant_key": "ten-src", "name": "Site"}]},
            {"tenant_has_access": [{"_from": "tenants/ten-src", "_to": "species/sp-global"}]},
        ),
    ],
)
def test_a_crafted_archive_is_refused_before_anything_is_written(target, tmp_path, entries, edges) -> None:
    data = _crafted(entries, edges)
    dst = _service(target, tmp_path / "dst")

    def counts() -> dict[str, int]:
        return {
            info["name"]: target.collection(info["name"]).count() for info in target.collections() if not info["system"]
        }

    before = counts()
    finished = _request_and_run(dst, data, {})
    assert (finished.status, finished.failure_reason, finished.target_tenant_key) == (
        "failed",
        "IMPORT_FORMAT_UNSUPPORTED",
        None,
    )
    after = counts()
    # REQ-056 v1.9 (#3140): the request is accepted and its record kept, the run refuses before the founding.
    # Nothing else is written; both outcomes are audited (I9) with the archive's hash.
    assert {name: n for name, n in after.items() if n != before[name]} == {
        "security_audit_log": before["security_audit_log"] + 2,
        "tenant_import_requests": before["tenant_import_requests"] + 1,
    }
    rows = list(target.aql.execute("FOR r IN security_audit_log SORT r.created_at DESC LIMIT 2 RETURN r"))
    assert {row["action"] for row in rows} == {"tenant_import_requested"}
    assert {row["outcome"] for row in rows} == {"accepted", "failed:IMPORT_FORMAT_UNSUPPORTED"}
    assert {row["archive_sha256"] for row in rows} == {hashlib.sha256(data).hexdigest()}


def test_a_value_the_data_model_does_not_know_is_refused_and_writes_nothing(target, tmp_path) -> None:
    """F-32 acceptance-1 — a manipulated enum (top level and nested) ends ``IMPORT_DOCUMENT_INVALID`` before the
    founding; no tenant and no row exist afterwards, and the record names the fields, never the value."""
    forged = "forged-value-xyz"
    data = _crafted(
        {
            "sites": [{"_key": "s1", "tenant_key": "ten-src", "name": "Site"}],
            "locations": [
                {
                    "_key": "l1",
                    "site_key": "s1",
                    "name": "Bed",
                    "area_m2": 2.0,
                    "soil_hazards": [{"hazard": forged, "confirmed_at": "2026-01-01", "source": "lab_test"}],
                }
            ],
            "plant_instances": [
                {
                    "_key": "p1",
                    "tenant_key": "ten-src",
                    "instance_id": "P-1",
                    "species_key": "sp-global",
                    "planted_on": "2026-03-01",
                    "failure_cause_class": forged,
                }
            ],
        }
    )
    dst = _service(target, tmp_path / "dst")

    def counts() -> dict[str, int]:
        return {
            info["name"]: target.collection(info["name"]).count() for info in target.collections() if not info["system"]
        }

    before = counts()
    finished = _request_and_run(dst, data, {})

    assert (finished.status, finished.failure_reason, finished.target_tenant_key) == (
        "failed",
        "IMPORT_DOCUMENT_INVALID",
        None,
    )
    assert finished.failure_entries == [
        "locations/l1: soil_hazards[0].hazard",
        "plant_instances/p1: failure_cause_class",
    ]
    assert {name: n for name, n in counts().items() if n != before[name]} == {
        "security_audit_log": before["security_audit_log"] + 2,
        "tenant_import_requests": before["tenant_import_requests"] + 1,
    }
    stored = json.dumps(
        list(target.aql.execute("FOR r IN tenant_import_requests RETURN r"))
        + list(target.aql.execute("FOR r IN security_audit_log RETURN r")),
        default=str,
    )
    assert forged not in stored


def test_a_foreign_archive_imports_unverified(source, target, tmp_path) -> None:
    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src", signing_key=b"another-installation-key-xxxxxxx"), source, A)
    dst = _service(target, tmp_path / "dst")
    finished = _request_and_run(dst, archive, {})
    assert finished.verified is False  # REQ-056 v1.9: recorded by the run once it read the archive


def test_the_tenant_is_unreachable_while_importing_and_a_dead_import_is_swept(source, target, tmp_path) -> None:
    _seed_tenant(source, A)
    archive = read_tenant_archive(
        io.BytesIO(_export(_service(source, tmp_path / "src"), source, A)), max_uncompressed_bytes=10**8
    )
    dst = _service(target, tmp_path / "dst")
    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "L", "account_type": "human"}
    )
    seen: dict[str, Any] = {}
    real_insert = dst._store.insert_documents

    def observing_insert(collection: str, documents: list[dict[str, Any]]) -> list[str]:
        tenant_key = documents[0].get("tenant_key") if documents else None
        if tenant_key and "status" not in seen:
            seen["status"] = target.collection("tenants").get(tenant_key)["status"]
            seen["active_members"] = list(
                target.aql.execute(
                    "FOR m IN memberships FILTER m.tenant_key == @t AND m.is_active RETURN m",
                    bind_vars={"t": tenant_key},
                )
            )
        return real_insert(collection, documents)

    dst._store.insert_documents = observing_insert  # type: ignore[method-assign]
    grants = {f"{A}-{LEAD}": TenantImportMemberGrant(account_key="new-lead", role="lead", admin_scopes=["management"])}
    run_async(dst.import_archive(archive, actor_user_key=ADMIN, member_grants=grants, plan_key="standard"))
    assert seen == {"status": "importing", "active_members": []}

    # A run that died after founding: the tenant stays ``importing`` with rows in it.
    dst._store.insert_documents = real_insert  # type: ignore[method-assign]
    half = dst._tenant_service.found_imported_tenant(
        actor_user_key=ADMIN,
        name="Half",
        slug_hint="half",
        description=None,
        settings={},
        plan_key="standard",
        owner_user_key=ADMIN,
        members=[],
    )
    half_key = half.key or ""
    target.collection("sites").insert({"_key": "half-site", "tenant_key": half_key, "name": "half"})
    long_ago = datetime(2026, 1, 1, tzinfo=UTC)
    stale = dst._imports.create(
        TenantImportRequest(
            requested_by_user_key=ADMIN,
            status="running",
            source_format="kamerplanter-tenant-export/2",
            target_tenant_key=half_key,
            requested_at=long_ago,
            updated_at=long_ago,
        )
    )

    # The repository stamps ``updated_at`` on create; the run's last heartbeat was long ago.
    dst._imports.update_fields(stale.key or "", {"updated_at": long_ago})

    result = run_async(dst.expire())

    assert result["abandoned_imports"] == 1
    assert target.collection("sites").get("half-site") is None
    assert target.collection("tenants").get(half_key) is None


# ── PR #2267 security review, round 2 ────────────────────────────────


def _prechecked(dst: TenantExportService, archive: bytes) -> TenantImportRequest:
    """The upload (its step-up is the uploader's confirmation) and the worker's pre-check (F-17)."""
    accepted = dst.request_import(
        io.BytesIO(archive),
        size_bytes=len(archive),
        requester=_person(ADMIN),
        authenticated_with_api_key=False,
        factors=StepUpFactors(password="pw"),
        client_ip=None,
    ).request
    checked = run_async(dst.run_import(accepted.key or ""))
    assert checked is not None
    return checked


def _start(
    dst: TenantExportService, import_key: str, mapping: dict[str, dict], plan_key: str | None = None
) -> TenantImportRequest:
    return dst.start_tenant_import(
        import_key,
        requester=_person(ADMIN),
        authenticated_with_api_key=False,
        member_mapping=mapping,
        plan_key=plan_key,
    ).request


def _request_and_run(
    dst: TenantExportService, archive: bytes, mapping: dict[str, dict], plan_key: str | None = None
) -> TenantImportRequest:
    """Upload, pre-check and — when the record waits for its start — start and run: the record the last step left."""
    checked = _prechecked(dst, archive)
    if checked.status != "awaiting_start":
        return checked
    started = _start(dst, checked.key or "", mapping, plan_key)
    finished = run_async(dst.run_import(started.key or ""))
    assert finished is not None
    return finished


def test_the_owner_gets_the_scopes_the_admin_confirmed_and_the_admin_is_the_actor(source, target, tmp_path) -> None:
    """SEC-R2-02 — the founder's membership carries the confirmed scopes, not a fixed management + technical."""
    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "L", "account_type": "human"}
    )
    dst = _service(target, tmp_path / "dst")

    finished = _request_and_run(dst, archive, {f"{A}-{LEAD}": _grant("new-lead@example.com", scopes=("management",))})

    assert finished.status == "completed", finished
    tenant = finished.target_tenant_key
    owner = next(
        iter(
            target.aql.execute(
                "FOR m IN memberships FILTER m.tenant_key == @t AND m.user_key == 'new-lead' RETURN m",
                bind_vars={"t": tenant},
            )
        )
    )
    assert owner["role"] == "lead" and owner["admin_scopes"] == ["management"]
    founding = list(
        target.aql.execute(
            "FOR r IN security_audit_log FILTER r.tenant_key == @t AND r.action == 'membership_added' RETURN r",
            bind_vars={"t": tenant},
        )
    )
    assert [(r["actor_user_key"], r["target_user_key"], r["new_scopes"]) for r in founding] == [
        (ADMIN, "new-lead", ["management"])
    ]


def test_without_a_confirmed_lead_the_admin_owns_the_import_with_both_scopes(source, target, tmp_path) -> None:
    """The documented fallback of SEC-R2-02: a tenant is never founded without a member who can manage it."""
    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    dst = _service(target, tmp_path / "dst")

    finished = _request_and_run(dst, archive, {})

    assert finished.status == "completed", finished
    owner = next(
        iter(
            target.aql.execute(
                "FOR m IN memberships FILTER m.tenant_key == @t RETURN m", bind_vars={"t": finished.target_tenant_key}
            )
        )
    )
    assert (owner["user_key"], owner["role"], sorted(owner["admin_scopes"])) == (
        ADMIN,
        "lead",
        ["management", "technical"],
    )


def test_an_import_never_inherits_the_record_keeping_declaration(source, target, tmp_path) -> None:
    """PRIV-409 / DEC-30 — the imported tenant starts undeclared; an archive's ``none`` or ``legacy`` is dropped."""
    _seed_tenant(source, A)
    source.collection("tenants").update(
        {"_key": A, "settings": {"record_keeping": "none", "organization_kind": "unknown_legacy", "keep": 1}}
    )
    archive = _export(_service(source, tmp_path / "src"), source, A)
    dst = _service(target, tmp_path / "dst")

    finished = _request_and_run(dst, archive, {})

    assert finished.status == "completed", finished
    settings = target.collection("tenants").get(finished.target_tenant_key).get("settings") or {}
    assert "record_keeping" not in settings or settings["record_keeping"] is None
    assert "organization_kind" not in settings or settings["organization_kind"] is None


def test_the_request_names_the_tenant_before_it_exists(source, target, tmp_path) -> None:
    """I3 — no moment in which a founded tenant is named by no request the sweep reads."""
    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    dst = _service(target, tmp_path / "dst")
    seen: dict[str, Any] = {}
    real_found = dst._tenant_service.found_imported_tenant

    def observing_found(**kwargs: Any):
        recorded = list(target.aql.execute("FOR r IN tenant_import_requests RETURN r.target_tenant_key"))
        seen["recorded"] = recorded
        seen["tenant_exists"] = bool(recorded[0]) and target.collection("tenants").has(recorded[0])
        return real_found(**kwargs)

    dst._tenant_service.found_imported_tenant = observing_found  # type: ignore[method-assign]
    finished = _request_and_run(dst, archive, {})

    assert finished.status == "completed", finished
    assert seen == {"recorded": [finished.target_tenant_key], "tenant_exists": False}


def test_a_rollback_that_leaves_rows_keeps_the_tenant_for_the_sweep(source, target, tmp_path) -> None:
    """SEC-R2-03 — rows the rollback could not remove stay findable: tenant ``importing``, request names it."""
    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    dst = _service(target, tmp_path / "dst")
    store = dst._store
    real_insert = store.insert_documents
    calls = {"n": 0}

    def failing_insert(collection: str, documents: list[dict[str, Any]]) -> list[str]:
        calls["n"] += 1
        if calls["n"] == 4:
            raise RuntimeError("disk full")
        return real_insert(collection, documents)

    real_remove = store.remove_documents

    def failing_remove(collection: str, keys: list[str]) -> int:
        # Only the rows the run wrote: the tenant shell itself (memberships, tenant) would still be removable,
        # so the test measures the decision not to remove it, not a second failure.
        if collection == "sites":
            raise RuntimeError("connection lost")
        return real_remove(collection, keys)

    store.insert_documents = failing_insert  # type: ignore[method-assign]
    store.remove_documents = failing_remove  # type: ignore[method-assign]
    # The database is unreachable for the inventory erasure of the rollback too (I1 of round 3).
    real_erase = dst._tenant_service.erase_abandoned_import

    def unreachable_erase(tenant_key: str, *, now: datetime) -> bool:
        raise RuntimeError("connection lost")

    dst._tenant_service.erase_abandoned_import = unreachable_erase  # type: ignore[method-assign]

    finished = _request_and_run(dst, archive, {})
    dst._tenant_service.erase_abandoned_import = real_erase  # type: ignore[method-assign]

    assert finished.status == "cleanup_pending", finished
    assert finished.failure_reason == "IMPORT_FAILED"
    half = finished.target_tenant_key or ""
    assert half and target.collection("tenants").get(half)["status"] == "importing"
    left = list(target.aql.execute("FOR s IN sites FILTER s.tenant_key == @t RETURN s._key", bind_vars={"t": half}))
    assert left, "the rows the rollback could not remove are still there"
    audited = list(
        target.aql.execute("FOR r IN security_audit_log FILTER r.outcome != null SORT r.created_at RETURN r.outcome")
    )
    assert audited[-1] == "cleanup_pending:IMPORT_FAILED"

    # The next hourly sweep erases the half tenant through the tenant-erasure inventory, whatever its age.
    store.remove_documents = real_remove  # type: ignore[method-assign]
    result = run_async(dst.expire())

    assert result["abandoned_imports"] == 1
    assert list(target.aql.execute("FOR s IN sites FILTER s.tenant_key == @t RETURN s", bind_vars={"t": half})) == []
    assert target.collection("tenants").get(half) is None
    ended = dst._imports.get(finished.key or "")
    # F-17 acceptance-6: once no half tenant is left, the started import waits for its start again, upload kept.
    assert ended is not None and (ended.status, ended.target_tenant_key, ended.failure_reason) == (
        "awaiting_start",
        None,
        "IMPORT_FAILED",
    )
    assert ended.upload_storage_key


def test_an_attachments_size_and_hash_come_from_its_object(target, tmp_path) -> None:
    """I7 — the quota counts ``byte_size``, a re-upload deduplicates on ``sha256``: neither is the archive's word."""
    from app.domain.models.tenant_export import TenantArchive

    photo = b"\xff\xd8 the real photo bytes"
    archive = TenantArchive(
        format="kamerplanter-tenant-export/2",
        source_tenant_key="ten-src",
        tenant={"name": "Liar", "slug": "liar", "settings": {}},
        collections={
            "attachments": [
                {
                    "_key": "a1",
                    "tenant_key": "ten-src",
                    "storage_key": "t/ten-src/plant/2026/10/a1.jpg",
                    "mime_type": "image/jpeg",
                    "byte_size": 1,
                    "sha256": "0" * 64,
                    "original_filename": "a1.jpg",
                    "created_by": "_anonymized",
                    "category": "plant",
                }
            ]
        },
        objects={"plant/2026/10/a1.jpg": photo},
    )
    dst = _service(target, tmp_path / "dst")

    outcome = run_async(dst.import_archive(archive, actor_user_key=ADMIN, member_grants={}, plan_key="standard"))

    row = target.collection("attachments").get(outcome.key_mapping["attachments"]["a1"])
    assert (row["byte_size"], row["sha256"]) == (len(photo), hashlib.sha256(photo).hexdigest())


def _photo_with_gps(size: tuple[int, int] = (32, 24), mode: str = "RGB") -> bytes:
    """A real JPEG carrying an EXIF block with a GPS latitude - what a phone writes into an aerial photo."""
    from PIL import Image

    image = Image.new(mode, size, 90)
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"  # Make
    exif.get_ifd(0x8825)[2] = (52.0, 31.0, 12.0)  # GPSLatitude
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif.tobytes())
    return buffer.getvalue()


def _object_archive(data: bytes, *, mime_type: str = "image/jpeg", extension: str = "jpg") -> bytes:
    """An unsigned archive with one garden-plan underlay and its object, written the way the export writes it."""
    path = f"garden_plan_underlay/2026/10/u1.{extension}"
    row = {
        "_key": "u1",
        "tenant_key": "ten-src",
        "storage_key": f"t/ten-src/{path}",
        "mime_type": mime_type,
        "byte_size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "original_filename": f"u1.{extension}",
        "created_by": "_anonymized",
        "category": "garden_plan_underlay",
    }
    buffer = io.BytesIO()
    writer = TenantArchiveWriter(buffer, max_bytes=None)
    writer.write_json("tenant.json", {"name": "Aerial", "slug": "aerial", "settings": {}})
    writer.write_lines("collections/attachments.jsonl", [[row]])
    writer.write_lines("members.jsonl", [[]])
    writer.write_object(path, data)
    writer.finish({"format": "kamerplanter-tenant-export/2", "source_tenant_key": "ten-src"})
    return buffer.getvalue()


def _stored_object(service: TenantExportService, storage_key: str) -> bytes:
    async def read() -> bytes:
        stream = await service._storage.get_object(storage_key)  # type: ignore[union-attr]
        return b"".join([chunk async for chunk in stream])

    return run_async(read())


def _imported_underlay(db, service: TenantExportService, archive: bytes) -> tuple[dict[str, Any], bytes]:
    finished = _request_and_run(service, archive, {})
    assert finished.status == "completed", finished
    rows = list(
        db.aql.execute(
            "FOR a IN attachments FILTER a.tenant_key == @t RETURN a", bind_vars={"t": finished.target_tenant_key}
        )
    )
    (row,) = rows
    return row, _stored_object(service, row["storage_key"])


def _importing(db, tmp_path: Path, *, strip: bool = True, types: tuple[str, ...] = _PHOTO_TYPES) -> TenantExportService:
    return _service(
        db,
        tmp_path / "dst",
        stored_body=partial(imported_object_body, Settings(storage_strip_exif=strip)),
        allowed_mime_types=lambda category: list(types),
    )


def test_an_imported_photo_loses_its_exif_like_an_uploaded_one(target, tmp_path) -> None:
    """#2715 item 3 - the import stores the bytes the upload pipeline would: no EXIF/GPS block, and the row's size
    and hash are those of the stored bytes (the quota and the dedup read them)."""
    from PIL import Image

    photo = _photo_with_gps()
    assert Image.open(io.BytesIO(photo)).getexif().get_ifd(0x8825), "the fixture must carry GPS to prove anything"

    row, stored = _imported_underlay(target, _importing(target, tmp_path), _object_archive(photo))

    assert stored != photo
    assert not Image.open(io.BytesIO(stored)).getexif(), "EXIF survived the import"
    assert (row["byte_size"], row["sha256"]) == (len(stored), hashlib.sha256(stored).hexdigest())


def test_with_the_strip_switched_off_the_import_keeps_the_bytes(target, tmp_path) -> None:
    """``STORAGE_STRIP_EXIF=false`` is the operator's switch for both paths: the import does not strip either."""
    photo = _photo_with_gps()

    _row, stored = _imported_underlay(target, _importing(target, tmp_path, strip=False), _object_archive(photo))

    assert stored == photo


def test_a_truncated_photo_with_gps_is_refused_in_the_verification_not_stored_unstripped(target, tmp_path) -> None:
    """#2715 review D/E: the strip fails closed for a strippable type, and the refusal comes with the verification,
    before anything is stored. Since REQ-056 v1.9 (#3140) the run verifies: it ends ``failed``, no tenant."""
    photo = _photo_with_gps()
    truncated = photo[: len(photo) // 2]
    assert b"Exif" in truncated, "the GPS APP1 block must survive the cut to prove anything"
    service = _importing(target, tmp_path)
    archive = _object_archive(truncated)

    finished = _request_and_run(service, archive, {})

    assert (finished.status, finished.failure_reason, finished.target_tenant_key) == (
        "failed",
        "IMPORT_FORMAT_UNSUPPORTED",
        None,
    )
    assert any("not a readable image" in entry for entry in finished.failure_entries)
    assert _importing_tenants(target) == []


def test_bytes_that_are_no_image_of_the_stated_type_are_refused(target, tmp_path) -> None:
    service = _importing(target, tmp_path)
    archive = _object_archive(b"%PDF-1.7 not a photo at all")

    with pytest.raises(TenantImportRefusedError) as refused:
        service._verified_archive(io.BytesIO(archive))

    assert refused.value.error_code == "IMPORT_FORMAT_UNSUPPORTED"


def test_a_stored_image_above_the_upload_ceiling_but_within_the_stored_one_imports(target, tmp_path) -> None:
    """#2715 review B: objects stored before #2108 may hold up to 80 MPx; an old tenant's export re-imports."""
    from PIL import Image

    big = _photo_with_gps(size=(7100, 7100), mode="L")  # 50.4 MPx: above the 40 MPx upload ceiling

    _row, stored = _imported_underlay(target, _importing(target, tmp_path), _object_archive(big))

    reopened = Image.open(io.BytesIO(stored))
    assert reopened.size == (7100, 7100) and not reopened.getexif()


def test_an_unstrippable_type_the_category_admits_is_kept_unchanged(target, tmp_path) -> None:
    """#2715 review C: a HEIC stored before #2139 is not refused; it is kept as it is (the strip cannot touch it)."""
    heic = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00heicmif1 stored before 2139"
    service = _importing(target, tmp_path, types=(*_PHOTO_TYPES, "image/heic"))

    _row, stored = _imported_underlay(target, service, _object_archive(heic, mime_type="image/heic", extension="heic"))

    assert stored == heic


def test_a_legacy_stamped_catalogue_row_counts_as_present(target, tmp_path) -> None:
    """I10 — a harvest indicator still carrying the v0004 stamp is a catalogue row, not a missing one."""
    target.collection("harvest_indicators").insert(
        {"_key": "hi-1", "indicator_type": "trichome", "measurement_unit": "%", "tenant_key": "default"}
    )
    data = _crafted(
        {
            "plant_instances": [
                {
                    "_key": "p1",
                    "tenant_key": "ten-src",
                    "instance_id": "P-1",
                    "species_key": "sp-global",
                    "planted_on": "2026-03-01",
                }
            ],
            "harvest_observations": [{"_key": "h1", "plant_key": "p1", "indicator_key": "hi-src"}],
        },
        catalogue=[
            {
                "collection": "harvest_indicators",
                "key": "hi-src",
                "name": {"species_key": "", "indicator_type": "trichome", "measurement_unit": "%"},
            }
        ],
    )
    dst = _service(target, tmp_path / "dst")

    finished = _request_and_run(dst, data, {})

    assert finished.status == "completed", finished
    written = list(
        target.aql.execute("FOR h IN harvest_observations FILTER h.indicator_key == 'hi-1' RETURN h", bind_vars={})
    )
    assert len(written) == 1


# ── PR #2267 security review, round 3 ────────────────────────────────


def _importing_tenants(db) -> list[str]:
    return list(db.aql.execute("FOR t IN tenants FILTER t.status == 'importing' RETURN t._key"))


def _two_members(target) -> dict[str, dict]:
    for key in ("new-lead", "new-grower"):
        target.collection("users").insert(
            {"_key": key, "email": f"{key}@example.com", "display_name": key, "account_type": "human"}
        )
    return {
        f"{A}-{LEAD}": _grant("new-lead@example.com"),
        f"{A}-{GROWER}": _grant("new-grower@example.com", role="grower", scopes=()),
    }


def test_a_failure_while_founding_leaves_no_tenant_behind(source, target, tmp_path) -> None:
    """R3-01 — the second membership fails after the tenant was written: the rollback takes the tenant too."""
    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    mapping = _two_members(target)
    dst = _service(target, tmp_path / "dst")

    def failing_membership(membership: Any) -> Any:
        raise RuntimeError("connection lost")

    dst._tenant_service._create_membership_unless_erasing = failing_membership  # type: ignore[method-assign]

    finished = _request_and_run(dst, archive, mapping)

    # F-17 acceptance-6: nothing founded, the record startable again with the upload kept.
    assert (finished.status, finished.failure_reason, finished.target_tenant_key) == (
        "awaiting_start",
        "IMPORT_FAILED",
        None,
    )
    assert finished.upload_storage_key
    assert _importing_tenants(target) == []


def test_a_request_never_lets_go_of_a_tenant_that_is_still_importing(source, target, tmp_path) -> None:
    """R3-01 — whatever path a failure took, an ``importing`` tenant stays named for the sweep."""
    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    dst = _service(target, tmp_path / "dst")
    real_insert = dst._store.insert_documents

    def failing_insert(collection: str, documents: list[dict[str, Any]]) -> list[str]:
        raise RuntimeError("disk full")

    async def broken_rollback(tenant_key: str, written: Any, objects: Any) -> bool:
        raise RuntimeError("the rollback itself died")

    dst._store.insert_documents = failing_insert  # type: ignore[method-assign]
    dst._rollback = broken_rollback  # type: ignore[method-assign]

    finished = _request_and_run(dst, archive, {})

    half = finished.target_tenant_key or ""
    assert (finished.status, bool(half)) == ("cleanup_pending", True), finished
    assert _importing_tenants(target) == [half]

    dst._store.insert_documents = real_insert  # type: ignore[method-assign]
    run_async(dst.expire())
    assert _importing_tenants(target) == []
    ended = dst._imports.get(finished.key or "")
    assert ended is not None and (ended.status, ended.target_tenant_key) == ("awaiting_start", None)


def test_the_rollback_also_removes_what_its_lists_do_not_know(source, target, tmp_path) -> None:
    """I1 of round 3 — a write whose outcome the run never learned is erased through the inventory and prefix."""
    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    dst = _service(target, tmp_path / "dst")
    real_insert = dst._store.insert_documents
    seen: dict[str, str] = {}

    def committed_then_failed(collection: str, documents: list[dict[str, Any]]) -> list[str]:
        if collection == "sites":
            real_insert(collection, documents)  # committed, but the client sees an error
            seen["tenant"] = str(documents[0]["tenant_key"])
            run_async(_put(dst._storage, f"t/{seen['tenant']}/plant/orphan.jpg", b"JPEG"))
            raise RuntimeError("connection reset after commit")
        return real_insert(collection, documents)

    dst._store.insert_documents = committed_then_failed  # type: ignore[method-assign]

    finished = _request_and_run(dst, archive, {})

    assert finished.status == "awaiting_start", finished  # F-17: a failed run returns to its start
    tenant = seen["tenant"]
    assert list(target.aql.execute("FOR s IN sites FILTER s.tenant_key == @t RETURN s", bind_vars={"t": tenant})) == []
    assert not (tmp_path / "dst" / "t" / tenant).exists() or not any((tmp_path / "dst" / "t" / tenant).rglob("*.jpg"))
    assert target.collection("tenants").get(tenant) is None


def _plan_bound_service(target, tmp_path):
    from app.data_access.arango.plan_repository import ArangoPlanRepository
    from app.data_access.arango.tenant_repository import ArangoTenantRepository as _Tenants

    dst = _service(target, tmp_path / "dst")
    entitlements = EntitlementService(plan_repo=ArangoPlanRepository(target), tenant_repo=_Tenants(target))
    dst._entitlements = entitlements
    dst._tenant_service._entitlements = entitlements
    return dst


def test_the_target_plans_member_limit_refuses_the_start_before_anything_is_written(source, target, tmp_path) -> None:
    """REQ-056 §8.4 step 6 (AK-46), F-17 acceptance-6 — mapping and plan settle it at the start, synchronously."""
    from app.common.exceptions import MemberLimitReachedError

    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    mapping = _two_members(target)
    target.collection("plans").insert({"_key": "tiny", "name": "Tiny", "limits": {"members": 1}})
    dst = _plan_bound_service(target, tmp_path)
    checked = _prechecked(dst, archive)

    with pytest.raises(MemberLimitReachedError):
        _start(dst, checked.key or "", mapping, "tiny")

    kept = dst._imports.get(checked.key or "")
    assert kept is not None and (kept.status, kept.target_tenant_key) == ("awaiting_start", None)
    assert _importing_tenants(target) == []


def test_the_target_plans_member_limit_counts_the_inactive_imported_members(source, target, tmp_path) -> None:
    """I3 of round 3 and §8.4 step 6 — a plan lowered after the start ends the run before the founding."""
    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    mapping = _two_members(target)
    target.collection("plans").insert({"_key": "tiny", "name": "Tiny", "limits": {"members": 5}})
    dst = _plan_bound_service(target, tmp_path)
    started = _start(dst, _prechecked(dst, archive).key or "", mapping, "tiny")
    target.collection("plans").update({"_key": "tiny", "limits": {"members": 1}})

    finished = run_async(dst.run_import(started.key or ""))

    assert finished is not None and (finished.status, finished.failure_reason) == (
        "awaiting_start",
        "MEMBER_LIMIT_REACHED",
    )
    assert finished.target_tenant_key is None
    assert _importing_tenants(target) == []


def test_the_sweep_takes_the_oldest_stale_imports_first(target) -> None:
    """I2 of round 3 — with more than 100 stale requests, the ones longest without a heartbeat are not starved."""
    imports = ArangoTenantImportRequestRepository(target)
    recent, oldest = datetime(2026, 3, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        {
            "requested_by_user_key": ADMIN,
            "status": "running",
            "source_format": "kamerplanter-tenant-export/2",
            "requested_at": (oldest if i == 100 else recent).isoformat(),
            "updated_at": (oldest if i == 100 else recent).isoformat(),
            "_key": f"imp-{i:04d}",
        }
        for i in range(101)
    ]
    target.collection("tenant_import_requests").insert_many(rows)

    stale = imports.list_stale_active(datetime(2026, 6, 1, tzinfo=UTC))

    assert len(stale) == 100
    assert "imp-0100" in {request.key for request in stale}


def test_an_underlay_whose_attachment_is_not_in_the_archive_is_dropped_and_the_sites_stay_readable(
    source, target, tmp_path
) -> None:
    """REQ-053 GP-FR-033: an unresolvable attachment key must not leave a half underlay that no model can read."""
    from app.data_access.arango.site_repository import ArangoSiteRepository

    seeded = _seed_tenant(source, A)
    source.collection("sites").update(
        {"_key": seeded["site"], "plan": {"underlay": _underlay("an-attachment-the-archive-lacks")}},
        merge=True,
    )
    archive = _export(_service(source, tmp_path / "src"), source, A)
    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "New lead", "account_type": "human"}
    )
    dst = _service(target, tmp_path / "dst")
    finished = _request_and_run(dst, archive, {f"{A}-{LEAD}": _grant("new-lead@example.com")})

    assert finished.status == "completed", finished
    new_tenant = finished.target_tenant_key or ""
    imported = list(
        target.aql.execute("FOR s IN sites FILTER s.tenant_key == @t RETURN s", bind_vars={"t": new_tenant})
    )
    assert len(imported) == 1 and "underlay" not in imported[0]["plan"], imported
    # every read of the tenant's sites goes through the model: it must not raise
    sites, total = ArangoSiteRepository(target).get_all_sites(tenant_key=new_tenant)
    assert total == 1 and sites[0].plan is not None and sites[0].plan.underlay is None


# ── F-17 review SCR-006 (#3140) — the import record's conditional writes, on a real server ─────────

_CONFIRMED_AT = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)


def _waiting_record(db, key: str, *, updated_at: str, confirmations: list[dict[str, Any]] | None = None) -> None:
    """One import record waiting for its start, its timestamps spelled as the repository writes them."""
    db.collection("tenant_import_requests").insert(
        {
            "_key": key,
            "requested_by_user_key": ADMIN,
            "status": "awaiting_start",
            "source_format": "kamerplanter-tenant-export/2",
            "upload_storage_key": f"tenant-imports/{key}.zip",
            "requested_at": "2026-12-01T08:00:00+00:00",
            "updated_at": updated_at,
            "confirmations": confirmations or [],
        }
    )


def test_a_confirmation_replaces_the_own_keeps_the_foreign_and_drops_the_expired(target) -> None:
    """``add_confirmation``: one entry per admin, the expired ones go, and the record's activity stays (SEC-005)."""
    imports = ArangoTenantImportRequestRepository(target)
    valid_after = _CONFIRMED_AT.replace(hour=11)
    _waiting_record(
        target,
        "imp-confirm",
        updated_at="2026-12-06T09:00:00+00:00",
        confirmations=[
            # The admin's own earlier confirmation, still valid: replaced, never doubled.
            {"confirmed_by_user_key": ADMIN, "confirmed_at": "2026-12-06T11:30:00+00:00"},
            # Another admin's valid one (half a second past the cutoff, spelled with a fraction): kept.
            {"confirmed_by_user_key": "u-admin-b", "confirmed_at": "2026-12-06T11:00:00.500000Z"},
            # A third admin's expired one (spelled without a fraction): dropped.
            {"confirmed_by_user_key": "u-admin-c", "confirmed_at": "2026-12-06T10:59:59Z"},
        ],
    )
    before = target.collection("tenant_import_requests").get("imp-confirm")

    confirmed = imports.add_confirmation(
        "imp-confirm",
        user_key=ADMIN,
        confirmed_at=_CONFIRMED_AT,
        valid_after=valid_after,
        statuses={"pending", "validating", "awaiting_start"},
    )

    assert confirmed is not None
    assert [(c.confirmed_by_user_key, c.confirmed_at) for c in confirmed.confirmations] == [
        ("u-admin-b", datetime(2026, 12, 6, 11, 0, 0, 500000, tzinfo=UTC)),
        (ADMIN, _CONFIRMED_AT),
    ]
    after = target.collection("tenant_import_requests").get("imp-confirm")
    assert (after["updated_at"], after["status"]) == (before["updated_at"], "awaiting_start")


def test_a_confirmation_of_a_record_in_another_state_writes_nothing(target) -> None:
    imports = ArangoTenantImportRequestRepository(target)
    _waiting_record(target, "imp-ended", updated_at="2026-12-06T09:00:00+00:00")
    target.collection("tenant_import_requests").update({"_key": "imp-ended", "status": "failed"})
    before = target.collection("tenant_import_requests").get("imp-ended")

    assert (
        imports.add_confirmation(
            "imp-ended",
            user_key=ADMIN,
            confirmed_at=_CONFIRMED_AT,
            valid_after=_CONFIRMED_AT.replace(hour=11),
            statuses={"pending", "validating", "awaiting_start"},
        )
        is None
    )
    assert target.collection("tenant_import_requests").get("imp-ended") == before


def test_a_stale_transition_takes_the_stale_record_and_leaves_the_refreshed_one(target) -> None:
    """``transition(stale_before=…)`` both ways: the sweep's claim lands on a record without activity since the
    cutoff and never on one whose activity is half a second later (instants, not strings, are compared)."""
    imports = ArangoTenantImportRequestRepository(target)
    cutoff = datetime(2026, 12, 6, 6, 0, tzinfo=UTC)
    _waiting_record(target, "imp-stale", updated_at="2026-12-06T05:59:59.5Z")
    _waiting_record(target, "imp-fresh", updated_at="2026-12-06T06:00:00.500000Z")
    fresh_before = target.collection("tenant_import_requests").get("imp-fresh")
    claim = {"status": "cleanup_pending", "failure_reason": "IMPORT_ABANDONED", "updated_at": cutoff}

    taken = imports.transition("imp-stale", from_statuses={"awaiting_start"}, stale_before=cutoff, fields=claim)
    left = imports.transition("imp-fresh", from_statuses={"awaiting_start"}, stale_before=cutoff, fields=claim)

    assert taken is not None and (taken.status, taken.failure_reason) == ("cleanup_pending", "IMPORT_ABANDONED")
    assert left is None
    assert target.collection("tenant_import_requests").get("imp-fresh") == fresh_before
    # Without a cutoff the same write is a plain compare-and-set on the state.
    assert imports.transition("imp-fresh", from_statuses={"queued"}, fields=claim) is None
    assert imports.transition("imp-fresh", from_statuses={"awaiting_start"}, fields=claim) is not None


def test_a_run_whose_mapped_account_was_erased_is_refused_as_member_not_found(source, target, tmp_path) -> None:
    """#3229 — the erasure writes the marker into the started grant; the run reads it back through the real users
    repository (``get_by_key("_anonymized")`` answers ``None`` on ArangoDB, no error) and returns the record to its
    start with ``IMPORT_MEMBER_NOT_FOUND`` naming the archive key — not ``IMPORT_FAILED``.
    """
    from app.data_access.arango.erasure_executor import ArangoErasureExecutor
    from app.domain.engines.erasure_engine import ANONYMIZED_MARKER, ErasureEngine

    _seed_tenant(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "L", "account_type": "human"}
    )
    dst = _service(target, tmp_path / "dst")
    checked = _prechecked(dst, archive)
    started = _start(dst, checked.key or "", {f"{A}-{LEAD}": _grant("new-lead@example.com")})
    assert started.status == "queued"

    ArangoErasureExecutor(target).run_erasure_plan(
        ErasureEngine().build_erasure_plan("new-lead"),
        tombstone=ErasureEngine.compute_tombstone_hash("new-lead", SALT),
    )
    erased = dst._imports.get(started.key or "")
    assert erased is not None
    assert [(g.archive_key, g.account_key) for g in erased.member_grants] == [(f"{A}-{LEAD}", ANONYMIZED_MARKER)]
    assert ArangoUserRepository(target).get_by_key(ANONYMIZED_MARKER) is None

    finished = run_async(dst.run_import(started.key or ""))

    assert finished is not None
    assert (finished.status, finished.failure_reason, finished.failure_entries, finished.member_grants) == (
        "awaiting_start",
        "IMPORT_MEMBER_NOT_FOUND",
        [f"{A}-{LEAD}"],
        [],
    )
    assert finished.target_tenant_key is None


def _run_history(db: Any, run_key: str) -> list[tuple[Any, ...]]:
    entries = ArangoLifecycleRepository(db).get_phase_history(run_key, include_undone=True)
    return [(e.phase_name, e.entered_at, e.exited_at, e.undone_at, e.transition_reason) for e in entries]


def test_the_history_of_a_planting_run_survives_the_trip(source, target, tmp_path) -> None:
    """#3420: the history hangs off ``plant_instances/<run key>``, an end that names the run and no plant."""
    seeded = _seed_tenant(source, A)
    source.collection("planting_runs").insert(
        {"_key": f"{A}-run", "tenant_key": A, "name": "Run", "run_type": "monoculture", "status": "active"}
    )
    lifecycle = ArangoLifecycleRepository(source)
    start = datetime(2026, 5, 1, tzinfo=UTC)
    for name, days in (("vegetative", 0), ("ripening", 30)):
        undone = {"exited_at": start, "undone_at": start, "undone_by_user_key": f"{A}-{LEAD}"} if days else {}
        lifecycle.create_phase_history(
            PhaseHistory(plant_instance_key=f"{A}-run", phase_name=name, entered_at=start, **undone)
        )
    expected = _run_history(source, f"{A}-run")
    assert len(expected) == 2
    src = _service(source, tmp_path / "src-store")
    run_async(_put(src._storage, f"t/{A}/plant/2026/10/{seeded['att']}.jpg", PHOTO))
    archive = _export(src, source, A)

    finished = _request_and_run(_service(target, tmp_path / "dst-store"), archive, {})
    assert finished.status == "completed", finished
    (run,) = target.collection("planting_runs").all()
    assert run["tenant_key"] == finished.target_tenant_key and run["_key"] != f"{A}-run"
    assert _run_history(target, run["_key"]) == expected
    rows = list(target.collection("phase_histories").all())
    assert {row["plant_instance_key"] for row in rows} == {run["_key"]}
    # The account of the source installation is not carried into the target.
    assert {row.get("undone_by_user_key") for row in rows} == {None, "_anonymized"}


# ── F-61 (#3393): every reference is declared ────────────────────────


def _travelled(source, target, tmp_path) -> tuple[TenantImportRequest, Callable[[str], list[dict[str, Any]]]]:
    """Export A from *source*, import it into *target*: the finished request and a reader of the new garden's rows."""
    archive = _export(_service(source, tmp_path / "src"), source, A)
    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "New lead", "account_type": "human"}
    )
    finished = _request_and_run(
        _service(target, tmp_path / "dst"), archive, {f"{A}-{LEAD}": _grant("new-lead@example.com")}
    )
    assert finished.status == "completed", finished

    def rows(collection: str) -> list[dict[str, Any]]:
        return list(
            target.aql.execute(
                "FOR d IN @@c FILTER d.tenant_key == @t SORT d.summary, d.name RETURN d",
                bind_vars={"@c": collection, "t": finished.target_tenant_key},
            )
        )

    return finished, rows


def test_the_care_log_still_names_its_fertilizer_and_its_documents(source, target, tmp_path) -> None:
    """F-61 acceptance-1 and acceptance-2: own and shared product, every mirrored collection, one document gone."""
    from app.domain.engines.care_event_backfill_mapper import SOURCE_COLLECTIONS

    seeded = _seed_tenant(source, A)
    for db in (source, target):
        db.collection("fertilizers").insert({"_key": "fert-shared", "product_name": "Shared", "brand": "S"})
    source.collection("fertilizers").insert(
        {"_key": "fert-own", "product_name": "Own", "brand": "O", "tenant_key": A, "fertilizer_type": "base"}
    )
    documents: dict[str, dict[str, Any]] = {
        "watering_events": {
            "watered_at": "2026-05-01T08:00:00+00:00",
            "application_method": "drench",
            "volume_liters": 2.0,
            "plant_keys": [seeded["plant"]],
        },
        "feeding_events": {
            "plant_key": seeded["plant"],
            "timestamp": "2026-05-01T08:00:00+00:00",
            "application_method": "drench",
        },
        "treatment_applications": {
            "plant_key": seeded["plant"],
            "treatment_key": "treat-1",
            "applied_at": "2026-05-01T08:00:00+00:00",
        },
        "harvest_batches": {
            "plant_key": seeded["plant"],
            "harvest_date": "2026-05-01T08:00:00+00:00",
            "harvest_type": "partial",
        },
        "care_confirmations": {
            "plant_key": seeded["plant"],
            "care_profile_key": "care-1",
            "reminder_type": "watering",
            "action": "confirmed",
            "confirmed_at": "2026-05-01T08:00:00+00:00",
        },
    }
    assert set(documents) == set(SOURCE_COLLECTIONS)
    source.collection("care_profiles").insert({"_key": "care-1", "plant_key": seeded["plant"], "tenant_key": A})
    for db in (source, target):
        db.collection("treatments").insert({"_key": "treat-1", "name": "Soap"})
    event = {
        "tenant_key": A,
        "site_key": seeded["site"],
        "location_key": seeded["loc"],
        "category": "feeding",
        "performed_at": "2026-05-01T08:00:00+00:00",
        "trigger": "backfill",
    }
    for name, document in documents.items():
        source.collection(name).insert({"_key": f"src-{name}", "tenant_key": A, **document})
        reference = {"collection": name, "key": f"src-{name}"}
        source.collection("care_events").insert({**event, "summary": f"1 {name}", "source_ref": reference})
    for summary, fields in {
        "2 own": {"product_ref": {"kind": "fertilizer", "key": "fert-own"}},
        "2 shared": {"product_ref": {"kind": "fertilizer", "key": "fert-shared"}},
        "3 gone": {"source_ref": {"collection": "feeding_events", "key": "gone"}},
        # Two lines whose document is gone: emptied as a whole they do not collide in the unique index on source_ref.
        "3 gone too": {"source_ref": {"collection": "feeding_events", "key": "gone-too"}},
    }.items():
        source.collection("care_events").insert({**event, "summary": summary, **fields})

    finished, rows = _travelled(source, target, tmp_path)

    log = {row["summary"]: row for row in rows("care_events")}
    assert len(log) == 9
    for name in documents:
        (imported,) = rows(name) if name != "care_confirmations" else list(target.collection(name).all())
        assert log[f"1 {name}"]["source_ref"] == {"collection": name, "key": imported["_key"]}
        assert imported["_key"] != f"src-{name}"
    (own,) = rows("fertilizers")
    assert log["2 own"]["product_ref"] == {"kind": "fertilizer", "key": own["_key"]}
    assert log["2 shared"]["product_ref"] == {"kind": "fertilizer", "key": "fert-shared"}
    assert log["3 gone"]["source_ref"] is None and log["3 gone too"]["source_ref"] is None
    # The two documents and the plant's dangling mother of the seed.
    assert finished.report["nulled_references"] == 3


def test_an_own_pest_photo_points_at_its_travelled_picture(source, target, tmp_path) -> None:
    """F-61 acceptance-1, the pest photo."""
    seeded = _seed_tenant(source, A)
    source.collection("pest_image_contributions").insert(
        {
            "tenant_key": A,
            "pest_key": "pest-1",
            "attachment_id": seeded["att"],
            "contributed_by": f"{A}-{LEAD}",
        }
    )

    _, rows = _travelled(source, target, tmp_path)

    (photo,), (picture,) = rows("pest_image_contributions"), rows("attachments")
    assert photo["attachment_id"] == picture["_key"] != seeded["att"]


def _sequenced_species(db) -> None:
    """The shared tomato on a phase sequence, as a seeded installation has it."""
    db.collection("phase_definitions").insert({"_key": "def-veg", "name": "vegetative", "typical_duration_days": 30})
    db.collection("phase_sequences").insert({"_key": "seq-tomato", "name": "tomato", "species_key": "sp-global"})
    db.collection("phase_sequence_entries").insert(
        {
            "_key": "entry-veg",
            "phase_sequence_key": "seq-tomato",
            "phase_definition_key": "def-veg",
            "sequence_order": 0,
            "is_terminal": True,
        }
    )
    db.collection("seq_has_entry").insert(
        {"_from": "phase_sequences/seq-tomato", "_to": "phase_sequence_entries/entry-veg"}
    )
    db.collection("has_phase_sequence").insert({"_from": "species/sp-global", "_to": "phase_sequences/seq-tomato"})


@pytest.mark.parametrize("unstamped", [False, True])
def test_a_garden_with_its_own_copy_of_a_generated_plan_travels(source, target, tmp_path, unstamped: bool) -> None:
    """F-61 acceptance-3 and acceptance-4: the services write the plan and its copy; the target never generated one."""
    from app.data_access.arango.activity_repository import ArangoActivityRepository
    from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
    from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
    from app.data_access.arango.species_repository import ArangoSpeciesRepository
    from app.data_access.arango.task_completion_repository import ArangoTaskCompletionRepository
    from app.data_access.arango.task_repository import ArangoTaskRepository
    from app.domain.engines.activity_plan_engine import ActivityPlanEngine
    from app.domain.engines.dependency_resolver import DependencyResolver
    from app.domain.engines.hst_validator import HSTValidator
    from app.domain.services.activity_plan_service import ActivityPlanService
    from app.domain.services.task_service import TaskService

    _seed_tenant(source, A)
    for db in (source, target):
        _sequenced_species(db)
    source.collection("activities").insert({"_key": "act-1", "name": "Tie up", "category": "general"})
    target.collection("activities").insert({"_key": "act-1", "name": "Tie up", "category": "general"})
    tasks = ArangoTaskRepository(source)
    shared = ActivityPlanService(
        ActivityPlanEngine(),
        ArangoActivityRepository(source),
        ArangoLifecycleRepository(source),
        tasks,
        ArangoPlantingRunRepository(source),
        species_repo=ArangoSpeciesRepository(source),
        phase_seq_repo=ArangoPhaseSequenceRepository(source),
    ).get_or_generate_for_species("sp-global", tenant_key=A)
    assert (shared.tenant_key, shared.lifecycle_key) == ("", "seq-tomato")
    own = TaskService(
        tasks, HSTValidator(), DependencyResolver(), completion=ArangoTaskCompletionRepository(source)
    ).update_workflow_template(shared.key or "", {"description": "Mine"}, tenant_key=A)
    assert (own.tenant_key, own.source_workflow_key) == (A, shared.key)

    # The copies made before F-61 have steps without an owner; the plan they hang on says whose they are.
    copied = tasks.get_task_templates_for_workflow(own.key or "")
    assert copied and {step.tenant_key for step in copied} == {A}
    if unstamped:
        for step in copied:
            source.collection("task_templates").update({"_key": step.key, "tenant_key": ""})

    finished, rows = _travelled(source, target, tmp_path)

    (plan,) = rows("workflow_templates")
    assert (plan["description"], plan["lifecycle_key"], plan["species_key"]) == ("Mine", "seq-tomato", "sp-global")
    assert plan["source_workflow_key"] is None
    steps = list(
        target.aql.execute(
            "FOR t IN task_templates FILTER t.workflow_template_key == @w RETURN t", bind_vars={"w": plan["_key"]}
        )
    )
    assert len(steps) == len(copied) and {step["tenant_key"] for step in steps} == {finished.target_tenant_key}
    assert all(step["source_template_key"] is None for step in steps)
    # The plan's origin, one per step, and the plant's dangling mother of the seed.
    assert finished.report["nulled_references"] == len(steps) + 2


def test_a_copied_nutrient_plan_travels_without_the_plan_it_was_copied_from(source, target, tmp_path) -> None:
    """F-61 acceptance-4: the key *and* the ``cloned_from`` edge name the origin; neither may refuse the import."""
    _seed_tenant(source, A)
    source.collection("nutrient_plans").insert({"_key": "np-shared", "name": "Shared plan"})
    source.collection("nutrient_plans").insert(
        {"_key": "np-own", "name": "My plan", "tenant_key": A, "cloned_from_key": "np-shared"}
    )
    source.collection("cloned_from").insert({"_from": "nutrient_plans/np-own", "_to": "nutrient_plans/np-shared"})

    _, rows = _travelled(source, target, tmp_path)

    (plan,) = rows("nutrient_plans")
    assert (plan["name"], plan["cloned_from_key"]) == ("My plan", None)
    assert target.collection("cloned_from").count() == 0


def test_a_garden_with_a_propagated_plant_travels(source, target, tmp_path) -> None:
    """The lineage edge names its event (#3468); the archive's structure check refused exactly that."""
    seeded = _seed_tenant(source, A)
    source.collection("plant_instances").insert(
        {"_key": "child", "tenant_key": A, "instance_id": "P-2", "species_key": "sp-global", "planted_on": "2026-04-01"}
    )
    source.collection("propagation_events").insert(
        {
            "_key": "prop-1",
            "tenant_key": A,
            "method": "cutting",
            "parent_plant_keys": [seeded["plant"]],
            "child_plant_keys": ["child"],
        }
    )
    source.collection("descended_from").insert(
        {
            "_from": "plant_instances/child",
            "_to": f"plant_instances/{seeded['plant']}",
            "relationship": "clone",
            "propagation_event_key": "prop-1",
        }
    )

    _, rows = _travelled(source, target, tmp_path)

    (event,) = rows("propagation_events")
    (edge,) = list(target.collection("descended_from").all())
    assert edge["propagation_event_key"] == event["_key"] != "prop-1"


def test_a_deleted_own_fertilizer_leaves_the_history_in_the_archive(source, target, tmp_path) -> None:
    """F-61: the delete keeps the feeding history, so its lines name a fertilizer that is gone. Their doses travel."""
    from app.common.enums import TenantRole
    from app.data_access.arango.fertilizer_repository import ArangoFertilizerRepository
    from app.domain.services.fertilizer_service import FertilizerService

    seeded = _seed_tenant(source, A)
    source.collection("fertilizers").insert(
        {"_key": "fert-gone", "product_name": "Own", "brand": "O", "tenant_key": A, "fertilizer_type": "base"}
    )
    source.collection("feeding_events").insert(
        {
            "tenant_key": A,
            "plant_key": seeded["plant"],
            "application_method": "drench",
            "product_key": "fert-gone",
            "product_label": "Own",
            "notes": "F-61",
            "fertilizers_used": [{"fertilizer_key": "fert-gone", "ml_applied": 4.0}],
        }
    )
    source.collection("watering_logs").insert(
        {
            "tenant_key": A,
            "volume_liters": 2.0,
            "plant_keys": [seeded["plant"]],
            "notes": "F-61",
            "fertilizers_used": [{"fertilizer_key": "fert-gone", "ml_per_liter": 1.5}],
        }
    )
    source.collection("watering_events").insert(
        {
            "tenant_key": A,
            "watered_at": "2026-05-01T08:00:00+00:00",
            "application_method": "drench",
            "volume_liters": 2.0,
            "plant_keys": [seeded["plant"]],
            "notes": "F-61",
            "fertilizers_used": [{"product_key": "fert-gone", "product_name": "Own", "ml_per_liter": 1.5}],
        }
    )
    FertilizerService(ArangoFertilizerRepository(source)).delete_fertilizer(
        "fert-gone", tenant_key=A, caller_role=TenantRole.LEAD, is_platform_admin=False
    )

    finished, rows = _travelled(source, target, tmp_path)

    def line(collection: str) -> tuple[dict[str, Any], dict[str, Any]]:
        (row,) = [r for r in rows(collection) if r.get("notes") == "F-61"]
        return row, row["fertilizers_used"][0]

    feeding, dose = line("feeding_events")
    assert (feeding["product_key"], feeding["product_label"], dose["ml_applied"]) == (None, "Own", 4.0)
    _, logged = line("watering_logs")
    assert logged["ml_per_liter"] == 1.5
    _, poured = line("watering_events")
    assert (poured["product_key"], poured["product_name"]) == (None, "Own")
    assert (dose["fertilizer_key"], logged["fertilizer_key"]) == ("", "")
    # The source knew the product was gone: its archive says so, and the export counts it.
    (request,) = source.collection("tenant_export_requests").all()
    assert request["counts"]["nulled_references"] == 4


def test_a_shared_fertilizer_the_target_lacks_refuses_and_is_named(source, target, tmp_path) -> None:
    """Operator decision 2026-12-31 (#3393): what the source has and the target lacks refuses, history included."""
    seeded = _seed_tenant(source, A)
    source.collection("fertilizers").insert({"_key": "fert-shared", "product_name": "Shared", "brand": "S"})
    source.collection("feeding_events").insert(
        {
            "tenant_key": A,
            "plant_key": seeded["plant"],
            "application_method": "drench",
            "product_key": "fert-shared",
            "fertilizers_used": [{"fertilizer_key": "fert-shared", "ml_applied": 4.0}],
        }
    )
    archive = _export(_service(source, tmp_path / "src"), source, A)

    refused = _request_and_run(_service(target, tmp_path / "dst"), archive, {})

    assert (refused.status, refused.failure_reason) == ("failed", "IMPORT_MISSING_CATALOG_ENTRIES")
    assert refused.failure_entries == ["fertilizers/Shared / S"]
    assert not target.collection("feeding_events").count()
