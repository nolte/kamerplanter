"""Tests for REQ-025 privacy engines: DataExport / Erasure / Consent."""

import re
from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from pydantic import BaseModel, ValidationError

from app.data_access.arango import collections as col
from app.domain.engines.consent_engine import DIARY_AI_ANALYSIS, ConsentEngine
from app.domain.engines.data_export_engine import DataExportEngine
from app.domain.engines.erasure_engine import ANONYMIZED_MARKER, ErasureEngine
from app.domain.interfaces.favorites_repository import IFavoritesRepository
from app.domain.models.actuator import EmergencyStop, ManualOverride
from app.domain.models.ai_assistant import AiAuditLogEntry, AiConversation, AiTipCard
from app.domain.models.attachment import Attachment
from app.domain.models.auth import ApiKey, AuthProvider, RefreshToken
from app.domain.models.bed_template import BedTemplate
from app.domain.models.calendar import CalendarFeed
from app.domain.models.care_event import ACCOUNT_FIELDS, CareEvent
from app.domain.models.feeding_event import FeedingEvent
from app.domain.models.garden_object import GardenObject
from app.domain.models.garden_plan import PlanAuditRecord
from app.domain.models.harvest import HarvestBatch, QualityAssessment, YieldMetric
from app.domain.models.identification import IdentificationRequest
from app.domain.models.import_job import ImportJob
from app.domain.models.invitation import Invitation
from app.domain.models.ipm import Inspection, TreatmentApplication
from app.domain.models.location_assignment import LocationAssignment
from app.domain.models.mcp import McpAuditLog, McpIdempotencyRecord
from app.domain.models.membership import Membership
from app.domain.models.notification import Notification, NotificationPreferences
from app.domain.models.observation import AggregatedReading, SensorReading
from app.domain.models.onboarding import OnboardingState
from app.domain.models.pest_detection import PestDetection
from app.domain.models.pest_image import PestImageContribution
from app.domain.models.phase import PhaseHistory
from app.domain.models.plant_diagnosis_request import PlantDiagnosisRequest
from app.domain.models.plant_diary_entry import PlantDiaryEntry
from app.domain.models.plant_event import PlantEvent
from app.domain.models.plant_identity import PlantIdentity, SocialAuditEvent
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.planting_run import PlantingRun
from app.domain.models.privacy import (
    AnonymizationRule,
    ConsentRecord,
    DataExportRequest,
    EmailChangeRequest,
    ErasurePlan,
    ErasureRequest,
    ErasureStep,
    ProcessingRestriction,
    PseudonymizationRule,
)
from app.domain.models.propagation import RootingProtocol
from app.domain.models.security_audit import SecurityAuditEntry
from app.domain.models.sensor import Sensor
from app.domain.models.site import Location, Site, Slot
from app.domain.models.social_connection import SocialConnection
from app.domain.models.tank import MaintenanceLog, Tank, TankFillEvent, TankState
from app.domain.models.task import Task, TaskComment
from app.domain.models.tenant import Tenant
from app.domain.models.tenant_export import TenantExportRequest, TenantImportRequest
from app.domain.models.user import User
from app.domain.models.user_dashboard import UserDashboard
from app.domain.models.user_preference import UserPreference
from app.domain.models.watering_event import WateringEvent
from app.domain.models.watering_log import WateringLog
from app.domain.models.weather import WeatherSourceConfig
from app.domain.services.favorites_service import FavoritesService

#: Which domain model backs each collection of the export manifest / the
#: anonymisation rules. Used to check declared field names against reality —
#: see :func:`_model_field_names`.
COLLECTION_MODELS: dict[str, type[BaseModel]] = {
    "users": User,
    "garden_plan_audit": PlanAuditRecord,
    "auth_providers": AuthProvider,
    "refresh_tokens": RefreshToken,
    "memberships": Membership,
    "consent_records": ConsentRecord,
    "processing_restrictions": ProcessingRestriction,
    "erasure_requests": ErasureRequest,
    "email_change_requests": EmailChangeRequest,
    "data_export_requests": DataExportRequest,
    "tasks": Task,
    "harvest_batches": HarvestBatch,
    "quality_assessments": QualityAssessment,
    "inspections": Inspection,
    "treatment_applications": TreatmentApplication,
    "plant_diary_entries": PlantDiaryEntry,
    "phase_histories": PhaseHistory,
    "rooting_protocols": RootingProtocol,
    "identification_requests": IdentificationRequest,
    # #1700 — categories the erasure inventory reaches since #1700, disclosed too.
    "ai_conversations": AiConversation,
    "ai_tip_cache": AiTipCard,
    "ai_audit_log": AiAuditLogEntry,
    "notifications": Notification,
    "notification_preferences": NotificationPreferences,
    "calendar_feeds": CalendarFeed,
    "plant_diagnosis_requests": PlantDiagnosisRequest,
    "task_comments": TaskComment,
    "invitations": Invitation,
    "location_assignments": LocationAssignment,
    "attachments": Attachment,
    "pest_image_contributions": PestImageContribution,
    "import_jobs": ImportJob,
    "weather_source_configs": WeatherSourceConfig,
    "manual_overrides": ManualOverride,
    "emergency_stops": EmergencyStop,
    "tenants": Tenant,
    "mcp_audit_log": McpAuditLog,
    "security_audit_log": SecurityAuditEntry,
    "mcp_idempotency_record": McpIdempotencyRecord,
    # #1719 — erased as the subject's data, so disclosed as well.
    "api_keys": ApiKey,
    "user_preferences": UserPreference,
    # REQ-045 v2.0 (F-22) — the subject's dashboards in every tenant.
    "dashboards": UserDashboard,
    "onboarding_states": OnboardingState,
    "pest_detections": PestDetection,
    "plant_events": PlantEvent,
    "plant_identities": PlantIdentity,
    "social_audit_events": SocialAuditEvent,
    "social_connections": SocialConnection,
    # #2135 (MT-039) — the subject's personal garden, disclosed whole (``personal_tenant_scope``).
    "sites": Site,
    "locations": Location,
    "slots": Slot,
    "garden_objects": GardenObject,
    # REQ-053 WP 7.8 (#2474): the subject's own bed templates (``created_by``), Art. 15 and the account erasure.
    "bed_templates": BedTemplate,
    "care_events": CareEvent,
    "plant_instances": PlantInstance,
    "planting_runs": PlantingRun,
    # #2165 — tanks, watering and feeding logs, sensors (ArangoDB) and their readings (TimescaleDB).
    "tanks": Tank,
    "tank_states": TankState,
    "tank_fill_events": TankFillEvent,
    "maintenance_logs": MaintenanceLog,
    "watering_events": WateringEvent,
    "watering_logs": WateringLog,
    "feeding_events": FeedingEvent,
    "sensors": Sensor,
    "sensor_readings": SensorReading,
    "sensor_hourly": AggregatedReading,
    "sensor_daily": AggregatedReading,
    # REQ-056 §12.3 (#2138) — the tenant export and import requests a subject asked for.
    "tenant_export_requests": TenantExportRequest,
    "tenant_import_requests": TenantImportRequest,
}


class _CapturingFavoritesRepo(IFavoritesRepository):
    """Records the edge ``FavoritesService`` stores; resolves one global species.

    Every method the favourite-creation path does not need raises, so the
    measurement cannot silently depend on a plausible default.
    """

    def __init__(self) -> None:
        self.inserted: list[dict] = []

    def find_edge(self, from_id: str, to_id: str) -> dict | None:
        return None

    def insert_edge(self, edge_data: dict) -> dict:
        self.inserted.append(dict(edge_data))
        return {**edge_data, "_key": "e1"}

    def get_catalogue_row(self, collection_name: str, key: str) -> dict | None:
        return {"_key": key, "tenant_key": ""} if collection_name == col.SPECIES else None

    def is_granted(self, collection_name: str, key: str, tenant_key: str) -> bool:
        return False

    def promote_to_manual(self, edge_key: str) -> None:
        raise AssertionError("not on the creation path")

    def remove_edges_to_key(self, from_id: str, target_key: str) -> int:
        raise AssertionError("not on the creation path")

    def remove_cascade_edges(self, from_id: str, cascade_from_key: str) -> int:
        raise AssertionError("not on the creation path")

    def list_edges(self, from_id: str, target_type: str | None = None) -> list[dict]:
        raise AssertionError("not on the creation path")


def _stored_favorite_edge_fields() -> set[str]:
    """The attributes of a ``user_favorites`` edge, measured off the one writer.

    ``user_favorites`` has no domain model — it is a raw edge document — so the
    field-existence check reads the shape ``FavoritesService`` actually stores
    instead of a hand-kept list that could drift from it (#1719).
    """
    repo = _CapturingFavoritesRepo()
    FavoritesService(repo, MagicMock()).add_favorite("u1", "species-1", tenant_key="t1")
    assert len(repo.inserted) == 1, "precondition: exactly one edge was written"
    return set(repo.inserted[0])


#: Manifest sources that are raw edge collections without a domain model: the
#: stored attributes, measured off the production writer.
EDGE_SOURCE_FIELDS: dict[str, set[str]] = {"user_favorites": _stored_favorite_edge_fields()}


#: The erasure inventory reaches the same document collections the manifest
#: discloses (#1719). Built explicitly rather than derived from a registry: a
#: document step whose collection is missing here fails the field-existence test
#: by name instead of being skipped (#1663).
ERASURE_COLLECTION_MODELS: dict[str, type[BaseModel]] = {**COLLECTION_MODELS}


def _has_field(model: type[BaseModel], path: str) -> bool:
    """Whether *path* (``a`` or ``a.b``: a field, or a field one object down) exists on *model*."""
    head, _, rest = path.partition(".")
    if head not in _model_field_names(model):
        return False
    if not rest:
        return True
    annotation = model.model_fields[head].annotation
    candidates = [arg for arg in getattr(annotation, "__args__", ()) if isinstance(arg, type)] or [annotation]
    return any(isinstance(c, type) and issubclass(c, BaseModel) and _has_field(c, rest) for c in candidates)


def _rule_paths(rule: AnonymizationRule | PseudonymizationRule) -> list[str]:
    """A rule's ``user_field`` and ``clear_fields`` as paths from the document.

    A list rule's (``in_list``, F-17) clear fields are fields of the list's elements: they are addressed below the
    list, so a rule clearing a field the elements do not have is caught like any other.
    """
    if isinstance(rule, AnonymizationRule) and rule.in_list:
        head = rule.user_field.split(".")[0]
        return [rule.user_field, *(f"{head}.{field}" for field in rule.clear_fields)]
    return [rule.user_field, *rule.clear_fields]


def _model_field_names(model: type[BaseModel]) -> set[str]:
    """Field names of a model, including their aliases (``_key``)."""
    names = set(model.model_fields)
    names |= {field.alias for field in model.model_fields.values() if field.alias}
    return names


class TestDataExportEngine:
    def test_manifest_contains_user_collection(self):
        engine = DataExportEngine()
        manifest = engine.build_export_manifest("u1")
        collections = {entry.collection for entry in manifest}
        assert "users" in collections
        assert "consent_records" in collections
        assert "memberships" in collections

    def test_validate_blocks_when_active_pending(self):
        engine = DataExportEngine()
        existing = [
            DataExportRequest(_key="x", user_key="u1", status="pending"),
        ]
        errors = engine.validate_export_request("u1", existing)
        assert errors

    def test_validate_passes_when_no_active(self):
        engine = DataExportEngine()
        errors = engine.validate_export_request("u1", [])
        assert errors == []

    def test_manifest_includes_identification_requests(self):
        """GDPR-002: Art. 15/20 export must cover plant identification requests."""
        engine = DataExportEngine()
        manifest = engine.build_export_manifest("u1")
        entry = next((e for e in manifest if e.collection == "identification_requests"), None)
        assert entry is not None
        assert entry.filter_field == "user_key"
        assert {"adapter_key", "image_organ", "status", "results", "selected_result_rank", "created_at"} <= set(
            entry.fields
        )
        # image_hash is an internal dedup/audit value and must NOT be exported.
        assert "image_hash" not in entry.fields

    def test_diary_entries_are_exported_with_real_text_and_date(self):
        """REQ-050 AK-24 — Art. 15 disclosure of a diary entry incl. AI result.

        This is the test the old manifest failed: it projected ``body`` and
        ``logged_at``, neither of which exists on ``PlantDiaryEntry``. A wrong
        field name is invisible in an export — an entry with an empty text reads
        exactly like an entry the user never wrote.
        """
        engine = DataExportEngine()
        entry = next(e for e in engine.build_export_manifest("u1") if e.collection == "plant_diary_entries")

        assert entry.filter_field == "created_by"
        # The free text and the date, under the names the model actually uses.
        assert "text" in entry.fields
        assert "created_at" in entry.fields
        assert "body" not in entry.fields
        assert "logged_at" not in entry.fields
        # AK-24: the AI analysis is part of the entry and part of the disclosure.
        assert "analysis" in entry.fields

        # And the projection really produces values on a populated entry.
        diary = PlantDiaryEntry(
            _key="d1",
            plant_key="p1",
            entry_type="observation",
            title="Braune Flecken",
            text="Untere Blätter zeigen braune Flecken.",
            created_by="u1",
            created_at=datetime(2026, 8, 4, 9, 0, tzinfo=UTC),
        )
        projected = {field: getattr(diary, field) for field in entry.fields}
        assert projected["text"] == "Untere Blätter zeigen braune Flecken."
        assert projected["created_at"] == datetime(2026, 8, 4, 9, 0, tzinfo=UTC)

    def test_a_profile_is_disclosed_with_the_photos_it_names(self):
        """REQ-055 F-41 - which photo a profile shows is what the subject chose, like its texts."""
        (entry,) = [s for s in DataExportEngine.USER_DATA_MANIFEST if s.collection == "plant_identities"]
        assert {"avatar_attachment_id", "header_attachment_id"} <= {*entry.fields}

    def test_dashboards_are_disclosed_regardless_of_a_membership(self):
        """REQ-045 §4.1 (#2502) - a leftover in a garden the subject has left is still the subject's data."""
        (entry,) = [source for source in DataExportEngine.USER_DATA_MANIFEST if source.collection == "dashboards"]
        assert entry.filter_field == "user_key"
        assert entry.tenant_scoped is False

    def test_the_three_retained_categories_are_keyed_on_the_server_set_account_field(self):
        """#1669 — disclosed by key, with the pre-attribution rows stated as a gap.

        Before #1669 these three carried a ``disclosure_gap`` and were keyed on
        the free-text name (``harvester`` …), which no writer fills from an
        account. The key field is server-set on every create path; the gap
        that remains is the rows written before it existed, and the manifest
        must say so rather than presenting the section as complete.
        """
        engine = DataExportEngine()
        by_collection = {e.collection: e for e in engine.build_export_manifest("u1")}
        expected = {
            "harvest_batches": "harvested_by_key",
            "quality_assessments": "assessed_by_key",
            "inspections": "inspected_by_key",
            "treatment_applications": "applied_by_key",
        }
        for collection, key_field in expected.items():
            entry = by_collection[collection]
            assert entry.filter_field == key_field, collection
            assert entry.disclosure_gap is None, collection
            assert entry.attribution_gap, f"{collection}: the legacy null rows must be stated"
            # ``quality_assessments`` carries no ``tenant_key`` (it hangs off its
            # batch), so a tenant clause would match nothing (#1663).
            assert entry.tenant_scoped is (collection != "quality_assessments"), collection
            # The display name is not what the walk keys on, and it is not
            # delivered as if it were an attribution.
            assert entry.filter_field not in ("harvester", "inspector", "applied_by", "assessed_by")
        assert "v0057" in by_collection["quality_assessments"].attribution_gap
        # The one undisclosable source is #1700's ``location_assignments``: it
        # carries the membership key, not the account key, and the walk follows
        # a field or one edge from ``users``. Any other gap is new and must say so.
        assert [e.collection for e in DataExportEngine.USER_DATA_MANIFEST if e.disclosure_gap] == [
            "location_assignments"
        ]

    def test_the_bundle_states_the_attribution_gap_beside_the_delivered_rows(self):
        engine = DataExportEngine()
        source = next(e for e in engine.USER_DATA_MANIFEST if e.collection == "harvest_batches")

        bundle = engine.build_bundle(
            "u1",
            datetime(2026, 9, 23, tzinfo=UTC),
            [(source, [{"batch_id": "HB-1"}])],
            controller_name="c",
            controller_email="c@example.invalid",
        )

        section = bundle["sections"][0]
        assert section["disclosed"] is True
        assert section["not_disclosed_reason"] is None
        assert section["attribution_gap"] == source.attribution_gap
        assert section["record_count"] == 1

    def test_every_manifest_field_exists_on_its_model(self):
        """Guard for the whole manifest, not just the entry REQ-050 touched.

        Four sources carried names that no model has (``tasks.title``,
        ``harvest_batches.name/status/started_at/completed_at``,
        ``inspections.performed_at/findings``,
        ``treatment_applications.dose``) plus two filter fields that matched
        nothing at all (``assigned_to``, ``applicator``). None of that shows up
        at runtime, so it needs a test rather than a reviewer.
        """
        engine = DataExportEngine()
        manifest = engine.build_export_manifest("u1")

        # A new source must extend the mapping — otherwise it escapes the check.
        assert {entry.collection for entry in manifest} == set(COLLECTION_MODELS) | set(EDGE_SOURCE_FIELDS)

        unknown: list[str] = []
        for entry in manifest:
            if entry.collection in EDGE_SOURCE_FIELDS:
                allowed = EDGE_SOURCE_FIELDS[entry.collection]
            else:
                allowed = _model_field_names(COLLECTION_MODELS[entry.collection])
            unknown += [f"{entry.collection}.{field}" for field in entry.fields if field not in allowed]
            if entry.filter_field and entry.filter_field.partition(".")[0] not in allowed:
                unknown.append(f"{entry.collection}.[filter]{entry.filter_field}")
        assert unknown == []


class TestArt15DisclosesWhatArt17Erases:
    """#1719 — the reverse of R2: what the erasure removes as the subject's is disclosed.

    ``user_favorites`` was deleted on erasure and absent from the bundle. The
    source-tree gate (``scripts/check_privacy_inventory.py``) enforces the rule
    by collection name; these tests pin what the names cannot say.
    """

    @staticmethod
    def _manifest() -> dict[str, list]:
        by_collection: dict[str, list] = {}
        for entry in DataExportEngine.USER_DATA_MANIFEST:
            by_collection.setdefault(entry.collection, []).append(entry)
        return by_collection

    def test_favourites_are_disclosed_as_their_edge_rows(self):
        entry = self._manifest()["user_favorites"][0]
        assert entry.filter_field == "_from"
        assert entry.edge_collection is None, "the edge row is the data, not the catalogue entry it points at"
        assert {"_to", "target_type", "favorited_at"} <= set(entry.fields)
        assert entry.disclosure_gap is None

    def test_no_credential_or_internal_hash_is_exported(self):
        by_collection = self._manifest()
        assert "key_hash" not in by_collection["api_keys"][0].fields
        assert "image_hash" not in by_collection["pest_detections"][0].fields

    def test_every_erasure_target_is_disclosed_or_excluded_with_a_reason(self):
        """The rule itself, over the imported engines (the gate reads the AST)."""
        disclosed = {e.collection for e in DataExportEngine.USER_DATA_MANIFEST} | {
            e.edge_collection for e in DataExportEngine.USER_DATA_MANIFEST if e.edge_collection
        }
        excluded = {e.collection for e in DataExportEngine.EXCLUDED_FROM_DISCLOSURE}
        targets = {s.collection for s in ErasureEngine.DELETE_STEPS if s.kind != "phase"}
        targets |= {r.collection for r in ErasureEngine.ANONYMIZE_COLLECTIONS}
        targets |= {r.collection for r in ErasureEngine.PSEUDONYMIZE_AUDIT_COLLECTIONS}
        assert sorted(targets - disclosed - excluded) == []
        assert sorted(excluded - targets) == [], "a stale exclusion hides the next collection of that name"
        assert sorted(excluded & disclosed) == []

    def test_every_excluded_edge_belongs_to_a_disclosed_document(self):
        """The exclusion principle, checked rather than trusted.

        An excluded collection must be an edge step whose own document — the
        ``via`` collection, or the non-user end of a ``users -> x`` edge per the
        named graph — is a manifest source. An edge that belongs to nothing the
        bundle shows would be undisclosed data under a technical label.
        """
        manifest = {e.collection for e in DataExportEngine.USER_DATA_MANIFEST}
        definitions = {d["edge_collection"]: d for d in col.GRAPH_EDGE_DEFINITIONS}
        steps = {s.collection: s for s in ErasureEngine.DELETE_STEPS}
        orphaned: list[str] = []
        for exclusion in DataExportEngine.EXCLUDED_FROM_DISCLOSURE:
            step = steps.get(exclusion.collection)
            assert step is not None and step.kind == "edge", f"{exclusion.collection}: only edges are excluded"
            if step.via:
                owners = {step.via}
            else:
                definition = definitions[exclusion.collection]
                assert col.USERS in definition["from_vertex_collections"], exclusion.collection
                owners = set(definition["to_vertex_collections"])
            if not owners & manifest:
                orphaned.append(exclusion.collection)
        assert orphaned == []


class TestErasureEngine:
    def test_build_plan_contains_all_phases(self):
        engine = ErasureEngine()
        plan = engine.build_erasure_plan("u1")

        assert plan.user_key == "u1"
        assert plan.soft_delete_immediate is True
        assert plan.hard_delete_after_days == 90
        assert plan.storage_cleanup
        assert plan.reference_index_cleanup
        assert plan.anonymize
        assert plan.pseudonymize_audit
        assert "users" in plan.delete

    def test_reference_index_cleanup_runs_before_arango_delete(self):
        """REQ-034 SR-003: Phase 0.5 must precede edge/document/user deletion."""
        engine = ErasureEngine()
        plan = engine.build_erasure_plan("u1")

        order = plan.delete
        assert "_reference_index_cleanup" in order
        # Phase 0.5 sits right after Phase 0 storage cleanup and before users.
        assert order.index("_storage_cleanup") < order.index("_reference_index_cleanup")
        assert order.index("_reference_index_cleanup") < order.index("users")

        rule = plan.reference_index_cleanup[0]
        assert rule.store == "pgvector"
        assert rule.collection == "species_embeddings"
        assert "user_contributed" in rule.filter

    def test_tombstone_hash_deterministic(self):
        salt = "x" * 32
        h1 = ErasureEngine.compute_tombstone_hash("u1", salt)
        h2 = ErasureEngine.compute_tombstone_hash("u1", salt)
        assert h1 == h2
        assert h1.startswith("anon_")

    def test_tombstone_hash_rejects_short_salt(self):
        with pytest.raises(ValueError):
            ErasureEngine.compute_tombstone_hash("u1", "short")

    def test_tombstone_hash_distinct_users(self):
        salt = "x" * 32
        assert ErasureEngine.compute_tombstone_hash("u1", salt) != ErasureEngine.compute_tombstone_hash("u2", salt)

    def test_the_log_subject_is_purpose_separated_from_the_tombstone_and_the_request_key(self):
        """GDPR-003 (#1773 review): a log reference must not join a pseudonymised audit row.

        The tombstone is what ``erasure_requests.user_key`` and the CanG/PflSchG
        rows keep after the erasure. A log line equal to it, next to an unsalted
        e-mail digest or an IP on a live account's line, would re-identify those
        retained rows without anyone knowing the salt.
        """
        salt = "x" * 32
        subject = ErasureEngine.log_subject("u1", salt)

        assert subject != ErasureEngine.compute_tombstone_hash("u1", salt)
        assert subject != ErasureEngine.compute_request_key("u1", salt)
        assert not ErasureEngine.is_tombstone(subject)
        assert re.fullmatch(r"sub_[0-9a-f]{16}", subject), subject
        assert subject == ErasureEngine.log_subject("u1", salt), "must stay correlatable across lines"
        assert subject != ErasureEngine.log_subject("u2", salt)
        assert subject != ErasureEngine.log_subject("u1", "y" * 32), "keyed with the salt"

    def test_the_log_subject_without_a_usable_salt_is_a_constant(self):
        assert ErasureEngine.log_subject("u1", "short") == "anon_unavailable"
        assert ErasureEngine.log_subject("u1", "") == "anon_unavailable"

    def test_delete_order_includes_identification_requests(self):
        """GDPR-001: Art. 17 erasure must hard-delete plant identification requests.

        identification_requests carries user_key/tenant_key but has no legal
        retention basis, so it must be hard-deleted (in DELETE_ORDER), not
        anonymised.
        """
        engine = ErasureEngine()
        plan = engine.build_erasure_plan("u1")
        assert "identification_requests" in plan.delete
        # Must be deleted before the user document is removed (no orphan refs).
        assert plan.delete.index("identification_requests") < plan.delete.index("users")
        # Must NOT be anonymised — there is no retention obligation.
        anonymized = {rule.collection for rule in plan.anonymize}
        assert "identification_requests" not in anonymized

    def test_diary_entry_user_references_are_anonymised(self):
        """REQ-050 AK-23 / REQ-025 AK-DA-01 — the entry survives, the names do not.

        Before REQ-050 only the *attachments* of a diary entry were covered
        (storage scope ``user_diary_attachments``); the ``plant_diary_entries``
        document had no rule, so the free text of an erased user stayed
        attributable by name.
        """
        engine = ErasureEngine()
        plan = engine.build_erasure_plan("u1")

        diary_rules = [rule for rule in plan.anonymize if rule.collection == "plant_diary_entries"]
        assert {rule.user_field for rule in diary_rules} == {
            "created_by",
            "analysis_requested_by",
            "analysis_claimed_by",
        }
        # Same marker the attachment path writes (AK-OS-02), not "[deleted]".
        assert {rule.anonymized_value for rule in diary_rules} == {ANONYMIZED_MARKER}
        assert ANONYMIZED_MARKER == "_anonymized"

        # The document itself is kept — it belongs to the plant record of a
        # possibly shared tenant. Anonymised, therefore never deleted.
        assert "plant_diary_entries" not in plan.delete

    def test_care_event_free_texts_are_kept_exactly_like_the_diary_text(self):
        """#2411 item 3 — free texts of an erased member in a shared tenant are treated as ``plant_diary_entries``.

        The precedent (REQ-050 section 7.4): the document survives, every account reference becomes the shared
        marker, **no free-text field is cleared** (the text stays in the tenant's history). The care log does the
        same: five account references, the marker, no ``clear_fields``, never deleted. A rule that cleared a text
        or used another marker would be a second policy for the same situation.
        """
        engine = ErasureEngine()
        plan = engine.build_erasure_plan("u1")

        care = [rule for rule in plan.anonymize if rule.collection == "care_events"]
        diary = [rule for rule in plan.anonymize if rule.collection == "plant_diary_entries"]

        assert {rule.user_field for rule in care} == set(ACCOUNT_FIELDS)
        assert {(rule.replacement_strategy, rule.anonymized_value) for rule in care} == {
            (rule.replacement_strategy, rule.anonymized_value) for rule in diary
        }
        assert all(rule.clear_fields == [] and rule.rename_fields == [] for rule in [*care, *diary])
        assert "care_events" not in plan.delete

    def test_anonymisation_rules_address_fields_that_exist(self):
        """A rule pointing at a missing field silently anonymises nothing.

        ``treatment_applications`` carried exactly that defect: the rule named
        ``applicator``, while the model has ``applied_by`` — so the applicator of
        a treatment would have kept their name through an erasure.
        """
        engine = ErasureEngine()
        unknown = [
            f"{rule.collection}.{field}"
            for rule in engine.ANONYMIZE_COLLECTIONS
            for field in _rule_paths(rule)
            if not _has_field(COLLECTION_MODELS[rule.collection], field)
        ]
        assert unknown == []

    def test_the_retention_rules_key_on_the_account_field_and_clear_the_display_name(self):
        """#1669 / #1663 — the free-text rules were inert and are replaced, not kept.

        A rule keyed on ``harvester`` matched whatever was typed and never the
        account being erased. The replacement keys on the server-set field,
        pseudonymises it (the erased user's retained records stay linkable to
        each other for the CanG / PflSchG audit, without naming anyone) and
        clears the display name in the same write — a name is personal data on
        its own. No rule may key on a display field any more.
        """
        engine = ErasureEngine()
        pseudonymised = [rule for rule in engine.ANONYMIZE_COLLECTIONS if rule.replacement_strategy != "marker"]
        rules = {rule.collection: rule for rule in pseudonymised}
        expected = {
            "harvest_batches": ("harvested_by_key", "harvester"),
            "quality_assessments": ("assessed_by_key", "assessed_by"),
            "inspections": ("inspected_by_key", "inspector"),
            "treatment_applications": ("applied_by_key", "applied_by"),
        }
        assert set(rules) == set(expected)
        for collection, (key_field, display_field) in expected.items():
            rule = rules[collection]
            assert rule.user_field == key_field
            assert rule.replacement_strategy == "tombstone_hash"
            assert rule.clear_fields == [display_field]
        display_keyed = [
            f"{rule.collection}.{rule.user_field}"
            for rule in engine.ANONYMIZE_COLLECTIONS
            if rule.user_field in ("harvester", "inspector", "applied_by", "assessed_by")
        ]
        assert display_keyed == [], "an inert free-text rule survived beside the key rule"
        # Exactly one rule per retained collection: replaced, not duplicated.
        for collection in expected:
            assert sum(1 for rule in engine.ANONYMIZE_COLLECTIONS if rule.collection == collection) == 1

    def test_yield_metrics_carries_no_user_field_and_therefore_no_rule(self):
        """#1663 — NFR-011 R-16 names ``yield_metrics``, but there is nobody in it.

        Measured: ``YieldMetric`` holds weights, a waste percentage and its
        batch key. An anonymisation rule needs a field to match the subject on;
        declaring one here would address a field that does not exist. Should a
        user reference ever be added to the model, this goes red and the rule
        has to be written.
        """
        user_like = [
            name
            for name in YieldMetric.model_fields
            if name.endswith(("_by", "_by_key", "user_key")) or name in ("created_by", "owner")
        ]
        assert user_like == []
        assert "yield_metrics" not in {rule.collection for rule in ErasureEngine.ANONYMIZE_COLLECTIONS}

    def test_anonymized_collection_names_are_reported_once(self):
        """AK-08a — the confirmation lists categories, not rules."""
        engine = ErasureEngine()
        names = engine.anonymized_collection_names()

        assert names.count("plant_diary_entries") == 1
        assert len(names) == len(set(names))
        assert set(names) == {rule.collection for rule in engine.ANONYMIZE_COLLECTIONS}

    def test_every_account_key_a_tenant_import_record_stores_is_reached(self):
        """#3229 — the start's grants (both keys) and a refused import's entries carried the erased account's key.

        The grants are read off the start's own writer (:func:`stored_member_grants`), so the rule paths are the
        fields the record really stores, not a shape assumed beside it.
        """
        from app.domain.models.tenant_export import TenantImportMemberGrant, stored_member_grants

        rules = {
            rule.user_field: rule
            for rule in ErasureEngine().build_erasure_plan("u1").anonymize
            if rule.collection == "tenant_import_requests"
        }
        (stored,) = stored_member_grants({"u1": TenantImportMemberGrant(account_key="u1", role="lead")})
        held = {f"member_grants.{field}" for field, value in stored.items() if value == "u1"}
        assert held == {"member_grants.account_key", "member_grants.archive_key"}
        for field in (*held, "failure_entries"):
            assert rules[field].in_list, field
            assert rules[field].anonymized_value == ANONYMIZED_MARKER, field
        assert rules["failure_entries"].clear_fields == []


class TestErasureStepUserField:
    """#1663 — every step that filters a collection says which field it filters on."""

    def test_every_document_step_user_field_exists_on_its_model(self):
        """A step keyed on a missing field deletes nothing and reports success.

        The collection->model map is explicit (``ERASURE_COLLECTION_MODELS``);
        a document step whose collection has no entry fails here by name —
        a ``.get()`` that skipped it would be the vacuum this test exists for.
        """
        unmapped: list[str] = []
        unknown: list[str] = []
        for step in ErasureEngine.DELETE_STEPS:
            if step.kind != "document":
                continue
            model = ERASURE_COLLECTION_MODELS.get(step.collection)
            if model is None:
                unmapped.append(step.collection)
                continue
            if not _has_field(model, step.user_field):
                unknown.append(f"{step.collection}.{step.user_field}")
        assert unmapped == [], "extend ERASURE_COLLECTION_MODELS for these document steps"
        assert unknown == []

    def test_every_anonymisation_and_pseudonymisation_field_exists_on_its_model(self):
        """``user_field`` and every ``clear_fields`` entry, for all rules — no skip."""
        rules = [*ErasureEngine.ANONYMIZE_COLLECTIONS, *ErasureEngine.PSEUDONYMIZE_AUDIT_COLLECTIONS]
        unmapped = [rule.collection for rule in rules if rule.collection not in ERASURE_COLLECTION_MODELS]
        assert unmapped == []
        unknown = [
            f"{rule.collection}.{field}"
            for rule in rules
            for field in _rule_paths(rule)
            if not _has_field(ERASURE_COLLECTION_MODELS[rule.collection], field)
        ]
        assert unknown == []

    def test_every_edge_endpoint_matches_the_graph_definition(self):
        """The direction is measured against the named graph, not assumed.

        A prior manifest bug declared ``membership_in`` as if it touched the
        user; it runs ``memberships -> tenants``. Without ``via`` the declared
        endpoint must be able to hold ``users/<key>``; with ``via`` it must be
        able to hold a document of that collection.
        """
        definitions = {d["edge_collection"]: d for d in col.GRAPH_EDGE_DEFINITIONS}
        wrong: list[str] = []
        for step in ErasureEngine.DELETE_STEPS:
            if step.kind != "edge":
                continue
            definition = definitions.get(step.collection)
            assert definition is not None, f"edge step '{step.collection}' is not in the named graph"
            side = "from_vertex_collections" if step.user_field == "_from" else "to_vertex_collections"
            expected = step.via or col.USERS
            if expected not in definition[side]:
                wrong.append(f"{step.collection}.{step.user_field} -> {definition[side]} (expected {expected})")
        assert wrong == []

    def test_a_via_edge_precedes_the_document_step_that_matches_its_endpoint(self):
        """The executor resolves a ``via`` edge through its parent documents.

        Removing ``memberships`` first leaves nothing for ``membership_in`` to
        be matched against — the edges would survive as orphans.
        """
        order = ErasureEngine.delete_order()
        documents = {step.collection: step for step in ErasureEngine.DELETE_STEPS if step.kind == "document"}
        vias = [step for step in ErasureEngine.DELETE_STEPS if step.kind == "edge" and step.via]
        assert vias, "guard against a vacuous loop: membership_in and the pest-detection edges use via"
        for step in vias:
            assert step.via in documents, f"'{step.collection}' is reached via '{step.via}', which has no document step"
            assert order.index(step.collection) < order.index(step.via), step.collection

    def test_every_user_keyed_step_runs_before_the_audit_pseudonymisation(self):
        """#1663 — after ``erasure_requests.user_key`` is hashed, the key is gone.

        Every step that finds its rows by the subject's key — edges, documents
        and the anonymisation phase — has to have run by then; the user
        document comes last.
        """
        order = ErasureEngine.delete_order()
        audit = order.index("_pseudonymize_audit_collections")
        keyed = [step.collection for step in ErasureEngine.DELETE_STEPS if step.kind in ("edge", "document")]
        assert keyed, "guard against a vacuous loop"
        late = [name for name in [*keyed, "_anonymize_collections"] if order.index(name) > audit]
        assert late == []
        assert order[-1] == "users"

    @pytest.mark.parametrize("kind", ["edge", "document"])
    def test_a_filtered_step_without_a_user_field_is_refused(self, kind):
        with pytest.raises(ValueError, match="user_field"):
            ErasureStep(collection="x", kind=kind, executor="account_erasure")

    @pytest.mark.parametrize("kind", ["user", "phase"])
    def test_a_user_or_phase_step_takes_no_user_field(self, kind):
        with pytest.raises(ValueError, match="filters nothing"):
            ErasureStep(collection="x", kind=kind, executor="account_erasure", user_field="user_key")

    def test_an_edge_keyed_on_a_document_field_is_refused(self):
        with pytest.raises(ValueError, match="_from or _to"):
            ErasureStep(collection="has_x", kind="edge", executor="account_erasure", user_field="user_key")

    def test_a_document_keyed_on_an_edge_endpoint_is_refused(self):
        with pytest.raises(ValueError, match="edge endpoint"):
            ErasureStep(collection="x", kind="document", executor="account_erasure", user_field="_from")

    def test_via_is_accepted_on_a_document(self):
        """#1700 — ``location_assignments`` carries its membership's key, not the account key."""
        step = ErasureStep(
            collection="x", kind="document", executor="account_erasure", user_field="membership_key", via="y"
        )
        assert step.via == "y"

    def test_where_is_refused_on_an_edge(self):
        with pytest.raises(ValueError, match="where applies to documents"):
            ErasureStep(
                collection="has_x", kind="edge", executor="account_erasure", user_field="_from", where={"a": "b"}
            )

    def test_a_via_document_precedes_its_parent_and_follows_its_own_via_edges(self):
        order = ErasureEngine.delete_order()
        via_documents = [s for s in ErasureEngine.DELETE_STEPS if s.kind == "document" and s.via]
        assert via_documents, "guard against a vacuous loop: location_assignments uses via"
        for step in via_documents:
            assert order.index(step.collection) < order.index(step.via)
            for edge in ErasureEngine.DELETE_STEPS:
                if edge.via == step.collection:
                    assert order.index(edge.collection) < order.index(step.collection), edge.collection


class TestErasurePhaseNames:
    """#1664 — the executor recognises the two ArangoDB phases by name."""

    def test_both_phase_constants_name_a_declared_phase_step(self):
        phases = {s.collection for s in ErasureEngine.DELETE_STEPS if s.kind == "phase"}
        assert ErasureEngine.ANONYMIZE_PHASE in phases
        assert ErasureEngine.PSEUDONYMIZE_AUDIT_PHASE in phases

    def test_every_phase_is_either_an_arango_phase_or_owned_by_a_non_arango_executor(self):
        """A phase the ArangoDB executor neither implements nor delegates would be refused at runtime."""
        arango = {ErasureEngine.ANONYMIZE_PHASE, ErasureEngine.PSEUDONYMIZE_AUDIT_PHASE}
        unhandled = [
            s.collection
            for s in ErasureEngine.DELETE_STEPS
            if s.kind == "phase"
            and s.collection not in arango
            and s.executor not in ("storage_cleanup", "reference_index_cleanup")
        ]
        assert unhandled == []


class TestConsentRecordsArePseudonymizedNotDeleted:
    """#1800 — ``consent_records`` moved from an immediate delete step to the audit-pseudonymisation phase.

    NFR-011 R-04: the row is retained (independent of the account) and its
    ``user_key`` is pseudonymised for linkability, like ``erasure_requests``.
    #1800 security review follow-up: ``user_agent`` is free text captured from
    the request and personal data on its own, so it is cleared with the key —
    the same ``clear_fields`` mechanism ``AnonymizationRule`` already uses for
    ``harvester`` / ``inspector`` / ``applied_by``.
    """

    def test_consent_records_is_not_a_delete_step(self):
        assert "consent_records" not in {
            step.collection for step in ErasureEngine.DELETE_STEPS if step.kind == "document"
        }

    def test_consent_records_is_pseudonymized_with_the_user_agent_cleared(self):
        (rule,) = [r for r in ErasureEngine.PSEUDONYMIZE_AUDIT_COLLECTIONS if r.collection == "consent_records"]
        assert rule.user_field == "user_key"
        assert rule.replacement_strategy == "tombstone_hash"
        assert rule.clear_fields == ["user_agent"]


class TestConsentEngine:
    def test_required_purpose_always_allowed(self):
        engine = ConsentEngine()
        assert engine.is_processing_allowed("core_functionality", consent=None) is True

    def test_optional_purpose_blocked_without_consent(self):
        engine = ConsentEngine()
        assert engine.is_processing_allowed("error_tracking", consent=None) is False

    def test_revoking_required_returns_error(self):
        engine = ConsentEngine()
        errors = engine.validate_consent_change("core_functionality", grant=False)
        assert errors

    def test_unknown_purpose_returns_error(self):
        engine = ConsentEngine()
        errors = engine.validate_consent_change("does_not_exist", grant=True)
        assert errors

    def test_known_optional_purposes(self):
        engine = ConsentEngine()
        keys = {p.key for p in engine.get_all_purposes()}
        assert {"core_functionality", "error_tracking"} <= keys

    @pytest.mark.parametrize("retired", ["hibp_check", "external_enrichment"])
    def test_purposes_no_code_reads_are_not_offered(self, retired):
        """#2136 (MT-040): no HIBP check exists, and the enrichment sync has no user to ask."""
        engine = ConsentEngine()

        assert engine.find_purpose(retired) is None
        assert engine.validate_consent_change(retired, grant=True)
        assert engine.validate_consent_change(retired, grant=False)

    def test_diary_ai_analysis_purpose_registered(self):
        """REQ-050 §7.1 — the purpose must be known, optional and revocable."""
        engine = ConsentEngine()
        purpose = engine.find_purpose(DIARY_AI_ANALYSIS)

        assert purpose is not None
        assert purpose.required is False
        assert purpose.legal_basis.startswith("Art. 6(1)(a)")
        # Revocable: a required purpose could not be withdrawn (AK-13 of REQ-025).
        assert engine.validate_consent_change(DIARY_AI_ANALYSIS, grant=False) == []
        # DE and EN label + description are both present (AK-28).
        assert purpose.label_de and purpose.label_en
        assert purpose.description_de and purpose.description_en

    def test_diary_ai_analysis_follows_grant_and_revocation(self):
        """AK-13 — no record and a revoked record both mean "not allowed"."""
        engine = ConsentEngine()
        granted = ConsentRecord(user_key="u1", purpose=DIARY_AI_ANALYSIS, granted=True)
        revoked = ConsentRecord(
            user_key="u1",
            purpose=DIARY_AI_ANALYSIS,
            granted=False,
            revoked_at=datetime.now(UTC),
        )

        assert engine.is_processing_allowed(DIARY_AI_ANALYSIS, consent=None) is False
        assert engine.is_processing_allowed(DIARY_AI_ANALYSIS, consent=granted) is True
        assert engine.is_processing_allowed(DIARY_AI_ANALYSIS, consent=revoked) is False

    def test_diary_ai_analysis_is_independent_of_the_ai_assistant_purposes(self):
        """§7.1 — neither consent implies the other, and cloud does not apply."""
        engine = ConsentEngine()
        diary_granted = ConsentRecord(user_key="u1", purpose=DIARY_AI_ANALYSIS, granted=True)

        # Granting the diary purpose says nothing about the server-side assistant.
        assert engine.is_processing_allowed("ai_tenant_data_access", consent=None) is False
        assert engine.is_processing_allowed("ai_cloud_processing", consent=None) is False
        assert engine.is_processing_allowed(DIARY_AI_ANALYSIS, consent=diary_granted) is True

    def test_plant_diagnosis_purpose_registered(self):
        engine = ConsentEngine()
        purpose = engine.find_purpose("plant_diagnosis")
        assert purpose is not None
        assert purpose.required is False
        # optional purpose: blocked without consent, allowed once granted
        assert engine.is_processing_allowed("plant_diagnosis", consent=None) is False


class TestErasureConfirmationAndTombstoneShape:
    """#1645 — helpers the scheduled erasure and its confirmation read."""

    def test_deleted_names_are_the_document_and_user_steps_in_declared_order(self):
        names = ErasureEngine().deleted_collection_names()
        expected = [s.collection for s in ErasureEngine.DELETE_STEPS if s.kind in ("document", "user")]
        assert names == expected
        assert names[-1] == "users"
        assert not any(name.startswith("_") for name in names), "a phase is not a category"

    def test_a_computed_tombstone_is_recognised(self):
        assert ErasureEngine.is_tombstone(ErasureEngine.compute_tombstone_hash("u-1", "s" * 32))

    @pytest.mark.parametrize(
        "value",
        ["u-1", "anon_", "anon_0123456789abcdeZ", "anon_0123456789abcdef0", "xanon_0123456789abcdef", ""],
    )
    def test_anything_else_is_not(self, value):
        assert not ErasureEngine.is_tombstone(value)


class TestErasurePlanUserKey:
    """#1664 — a plan must name the user it erases.

    Every executor filter is ``doc[@field] == @user_key``; with an empty key it
    matches each unattributed row (``pest_detections.user_key`` defaults to
    ``""``) and erases other users' data.
    """

    @pytest.mark.parametrize("user_key", ["", "   ", "\t\n"])
    def test_an_empty_or_blank_user_key_is_rejected_by_the_model(self, user_key):
        with pytest.raises(ValidationError):
            ErasurePlan(user_key=user_key)

    @pytest.mark.parametrize("user_key", ["", "   "])
    def test_the_engine_cannot_build_a_plan_without_a_user_key(self, user_key):
        with pytest.raises(ValidationError):
            ErasureEngine().build_erasure_plan(user_key)

    def test_surrounding_whitespace_is_stripped(self):
        assert ErasurePlan(user_key=" u-1 ").user_key == "u-1"
