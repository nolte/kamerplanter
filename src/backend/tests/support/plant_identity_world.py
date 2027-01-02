"""A garden with plants and the real profile service over a real ArangoDB (REQ-055 F-39)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from arango.database import StandardDatabase

from app.data_access.arango import collections as col
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.data_access.arango.plan_repository import ArangoPlanRepository
from app.data_access.arango.plant_event_repository import ArangoPlantEventRepository
from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.data_access.arango.tenant_repository import ArangoTenantRepository
from app.domain.engines.public_media_address_engine import PublicMediaAddressEngine
from app.domain.engines.public_text_rules_engine import NameMarks, Phrases
from app.domain.models.user import User
from app.domain.services.entitlement_service import EntitlementService
from app.domain.services.plant_identity_service import PlantIdentityService
from app.domain.services.plant_profile_event_service import PlantProfileEventService
from tests.support.step_up import PassedStepUpVerifier

A, B = "ten_a", "ten_b"
ADDRESSES = PublicMediaAddressEngine("a-secret-of-the-tests")
#: The period of the operator's switch in every test that shows profiles.
#: What the marks of names in stored answers are made with.
MARKS_SECRET = "a-secret-of-the-tests"
PERIOD = "the-period-of-the-tests"
ME = User(_key="me", email="me@example.org", display_name="Lena", locale="de")

_TOUCHED = (
    col.PLANT_IDENTITIES,
    col.SOCIAL_AUDIT_EVENTS,
    col.PLANT_INSTANCES,
    col.SPECIES,
    col.TENANTS,
    col.PLANT_EVENTS,
    col.MEMBERSHIPS,
    col.USERS,
)


def put(db: StandardDatabase, collection: str, **document: Any) -> None:
    db.collection(collection).insert(document)


def plant_row(key: str, tenant_key: str = A, **fields: Any) -> dict[str, Any]:
    return {
        "_key": key,
        "tenant_key": tenant_key,
        "instance_id": key,
        "species_key": "monstera",
        "plant_name": None,
        "planted_on": "2026-03-01",
        **fields,
    }


def lay_out(db: StandardDatabase) -> None:
    """Garden A with ``p1``..``p3`` and the cannabis plant ``c1``, garden B with ``b1``."""
    for name in _TOUCHED:
        db.collection(name).truncate()
    for key in (A, B):
        put(
            db,
            col.TENANTS,
            _key=key,
            name=key,
            slug=key.replace("_", "-"),
            tenant_type="personal",
            owner_user_key="me",
            status="active",
            is_platform=False,
        )
    put(
        db,
        col.SPECIES,
        _key="monstera",
        scientific_name="Monstera deliciosa",
        scientific_name_normalized="monstera deliciosa",
        common_names=["Monstera", "Fensterblatt", "Swiss cheese plant"],
        common_names_i18n={"de": ["Fensterblatt"], "en": ["Swiss cheese plant"]},
    )
    put(
        db,
        col.SPECIES,
        _key="hemp",
        scientific_name="Cannabis sativa",
        scientific_name_normalized="cannabis sativa",
        common_names=["Hanf"],
    )
    for key in ("p1", "p2", "p3"):
        put(db, col.PLANT_INSTANCES, **plant_row(key))
    put(db, col.PLANT_INSTANCES, **plant_row("c1", species_key="hemp"))
    put(db, col.PLANT_INSTANCES, **plant_row("b1", B))


def service_over(
    db: StandardDatabase,
    *,
    public: bool = False,
    regulated: bool = False,
    step_up: Any = None,
    blocked: tuple[str, ...] = (),
    addresses: PublicMediaAddressEngine | None = ADDRESSES,
    period: Callable[[], str | None] | None = None,
) -> PlantIdentityService:
    return PlantIdentityService(
        ArangoPlantIdentityRepository(db),
        ArangoPlantInstanceRepository(db),
        ArangoSpeciesRepository(db),
        ArangoMembershipRepository(db),
        EntitlementService(plan_repo=ArangoPlanRepository(db), tenant_repo=ArangoTenantRepository(db)),
        step_up or PassedStepUpVerifier(),
        blocked_terms=Phrases.of(blocked),
        name_marks=NameMarks(MARKS_SECRET),
        app_base_url="https://kamerplanter.example",
        public_period=period or (lambda: PERIOD if public else None),
        allow_regulated_species=regulated,
        sign_in_required=True,
        image_addresses=addresses,
    )


def events_over(db: StandardDatabase, profiles: PlantIdentityService) -> PlantProfileEventService:
    return PlantProfileEventService(profiles, ArangoPlantEventRepository(db), ArangoPlantInstanceRepository(db))


def profile_of(db: StandardDatabase, plant_key: str) -> dict[str, Any] | None:
    found = db.collection(col.PLANT_IDENTITIES).find({"plant_instance_key": plant_key}, limit=1)
    return next(iter(found), None)


def audit(db: StandardDatabase) -> list[dict[str, Any]]:
    return sorted(db.collection(col.SOCIAL_AUDIT_EVENTS).all(), key=lambda row: row["occurred_at"])
