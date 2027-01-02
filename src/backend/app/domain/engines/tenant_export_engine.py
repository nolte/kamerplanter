"""The declared tenant export (REQ-056 §8.3, #2138, audit MT-042).

Pure logic, no database or network I/O. Three things live here, each in one place:

**What an archive holds.** The source is the tenant-erasure inventory
(:attr:`TenantErasureEngine.INVENTORY`): what the deletion of a tenant reaches is
what belongs to it. The export takes every inventory collection except those
:attr:`TenantExportEngine.EXCLUDED` names with a reason (secrets, audit logs,
access grants bound to accounts, caches). ``tests/unit/guards/
test_tenant_export_covers_the_inventory.py`` holds both lists against each other
in both directions (REQ-056 AK-29): a new inventory collection fails until it is
exported or excluded.

**Which fields are references.** ``_key`` is generated per collection and global
across tenants, so an import gives every document a new key and rewrites every
reference through a mapping table (§8.4). Which fields *are* references is
declared — :attr:`FIELD_REFERENCES` by field name, :attr:`COLLECTION_REFERENCES`
per collection (a ``batch_key`` names a harvest batch in one collection and a
post-harvest batch in another), and the account fields read off the account
erasure (:class:`ErasureEngine`), never restated. The guard
``test_tenant_export_covers_the_inventory.py`` derives every ``*_key`` /
``*_keys`` / ``attachment_id`` field and every ``{kind|collection, key}`` object
(nested ones included) of every exported model and fails on one that is not
declared (AK-31, F-61); a field without a fixed shape needs a reference of its own
or a reason in :attr:`FREE_FORM_FIELDS`. At import time a document carrying an
undeclared path is refused rather than written with a stale key that could name a
row of another tenant in the target database.

**The archive format** (``kamerplanter-tenant-export/2``): one ZIP with
``manifest.json`` (format, source migration level, creation time, a random source
instance id, per part the row count and the SHA-256), ``tenant.json``,
``collections/<name>.jsonl``, ``edges/<name>.jsonl``, ``members.jsonl``,
``catalogue.jsonl`` (the name of every shared catalogue row the records and edges
refer to, F-56) and ``objects/<path>`` (the originals of the tenant's attachments, path relative to
``t/<tenant_key>/``). :class:`TenantArchiveWriter` writes it into a caller-supplied
binary file, :func:`read_tenant_archive` verifies and parses one. Format 1 named
catalogue rows by key only, which means another row elsewhere; it is refused
(``IMPORT_FORMAT_OUTDATED``) and the garden has to be exported again (#3393).

**Optional parts** (``timeseries/``, #2138): the format carries the tenant's TimescaleDB readings as
``timeseries/readings.csv`` when the source has any (:data:`READINGS_COLUMNS`; the manifest lists its
hash like every part and describes it under ``timeseries``). The reader checks that every
``timeseries/`` part is listed and matches its checksum, streaming it — the part is never held in memory,
and only the archive's own size limit and the compression ratio bound it, not the bounds of the document
parts. The readings part is parsed on the way: every row's shape is checked and the rows are counted per
series (:class:`~app.domain.models.tenant_export.TenantArchiveReadings`); the import streams it a second
time from the stored archive to write the raw rows (:func:`iter_archive_readings`, F-16). Any other
``timeseries/`` part is reported as not imported. An archive without the part is complete.
"""

from __future__ import annotations

import contextlib
import csv
import hashlib
import hmac
import io
import json
import re
import zipfile
import zlib
from collections.abc import Callable, Collection, Generator, Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import IO, Any, Literal

from pydantic import BaseModel, Field
from pydantic import ValidationError as PydanticValidationError

from app.common.csv_export import FORMULA_PREFIXES, csv_number, csv_text
from app.common.datetimes import floor_utc
from app.domain.engines.catalogue_identity import CATALOGUE_KEYS, IDENTITY_FIELD, SHIPPED_FIELD, name_parts
from app.domain.engines.erasure_engine import ErasureEngine
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.domain.models.observation import READING_METADATA_MAX_CHARS, ArchivedReading
from app.domain.models.privacy import ANONYMIZED_MARKER, is_tombstone
from app.domain.models.tenant_erasure import TenantErasureEntry
from app.domain.models.tenant_export import (
    ArchivedCatalogueEntry,
    CatalogueRefusal,
    TenantArchive,
    TenantArchiveMember,
    TenantArchiveReadings,
)

#: The archive format this code writes and reads. A new incompatible format gets a new number.
ARCHIVE_FORMAT = "kamerplanter-tenant-export/2"

#: Formats this code wrote before and reads no more: they name shared catalogue rows by key only (F-56, #3393).
OUTDATED_FORMATS = frozenset({"kamerplanter-tenant-export/1"})

MANIFEST_NAME = "manifest.json"
TENANT_NAME = "tenant.json"
MEMBERS_NAME = "members.jsonl"
#: The names of the shared catalogue rows the archive refers to (:class:`ArchivedCatalogueEntry`).
CATALOGUE_NAME = "catalogue.jsonl"
COLLECTIONS_DIR = "collections/"
EDGES_DIR = "edges/"
OBJECTS_DIR = "objects/"
#: Optional parts, streamed and never held (module docstring, "Optional parts").
TIMESERIES_DIR = "timeseries/"
READINGS_NAME = f"{TIMESERIES_DIR}readings.csv"

#: The columns of ``timeseries/readings.csv``, in order (:class:`ArchivedReading`). ``series`` is
#: ``raw`` / ``hourly`` / ``daily``; ``time`` is ISO 8601 with offset; ``metadata`` is JSON; an empty
#: cell is ``None``. A text cell that starts with ``=``, ``+``, ``-``, ``@``, a tab or a carriage
#: return is prefixed with ``'`` so a spreadsheet opening the file does not run it as a formula; a
#: reader strips one leading ``'`` before such a character.
READINGS_COLUMNS: tuple[str, ...] = (
    "series",
    "time",
    "sensor_key",
    "sensor_type",
    "value",
    "unit",
    "source",
    "quality_score",
    "raw_value",
    "metadata",
    "avg_value",
    "min_value",
    "max_value",
    "sample_count",
)

#: The storage category the archives are kept under (``t/<tenant>/tenant_export/<export_key>.zip``).
ARCHIVE_STORAGE_CATEGORY = "tenant_export"

#: What a document of the archive may never carry into an import: the database's own bookkeeping.
_SYSTEM_ATTRIBUTES = ("_id", "_rev")

#: A collection or edge-collection name as ``collections.py`` spells them.
_COLLECTION_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")

#: An object path inside ``objects/`` — the tail of a ``t/<tenant>/…`` key, never climbing out.
_OBJECT_PATH = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./-]{0,511}$")

#: The pseudonym an unmapped member's account references become (REQ-056 §8.4 step 4): the erasure
#: marker, defined once in ``app.domain.models.privacy`` (PRIV-201).
ANONYMIZED_ACCOUNT = ANONYMIZED_MARKER

#: The history of a planting run hangs off ``plant_instances/<run key>``: an edge end that names no plant, but the run.
RUN_HISTORY_OWNER = "plant_instances"

type ReferenceKind = Literal[
    "internal",  # a row of the archive (mapped), else a global catalogue row when a target is a catalogue
    "global",  # a row of a catalogue, or of the archive where the catalogue is hybrid (a phase, F-62)
    "account",  # an account key: mapped by the admin, else the pseudonym
    "tenant",  # the tenant itself
    "storage",  # an object key under t/<tenant>/
    "attachment",  # an attachment id (photo_refs); a legacy storage key is rewritten like one
    "polymorphic",  # the collection is named by a sibling field (entity_type, entity_collection)
    "opaque",  # looks like a key, is none (an adapter id, an i18n key, a value of the row itself)
]


class TenantReference(BaseModel):
    """How the import rewrites one reference field (REQ-056 §8.4 step 3)."""

    model_config = {"frozen": True}

    kind: ReferenceKind
    targets: tuple[str, ...] = ()
    #: ``polymorphic`` only: the sibling field and its value → collection mapping.
    discriminator: str | None = None
    by_value: dict[str, str] = Field(default_factory=dict)
    reason: str | None = None
    #: ``internal`` into a hybrid catalogue only: the key records where a copy came from (#2528). The import still
    #: resolves it against the archive and the target's catalogue, but a key found in neither is cleared and counted
    #: (``nulled_references``) instead of refusing the archive (REQ-056 §8.4 step 1).
    provenance: bool = False
    #: ``polymorphic`` only: the path is the ``key`` of an object that names its target itself (``{kind, key}``,
    #: ``{collection, key}``), so the discriminator is read there. A key found nowhere empties the **whole** object and
    #: is counted: half of it would be a reference without a target (F-61). Into a catalogue it refuses first.
    whole_object: bool = False
    #: ``attachment``: the model needs a value, so a key found nowhere becomes a fresh one that names no document.
    #: ``history``: the model needs a value, so the export writes an empty text.
    required: bool = False
    #: What was given (F-61). Deleting a product keeps the rows that name it, so the **export** empties a key its own
    #: installation no longer has and counts it (:func:`settle_history`). A key still in the archive names a product
    #: the source had: one the target lacks refuses like every catalogue entry (operator decision, #3393).
    history: bool = False


def _internal(*targets: str) -> TenantReference:
    return TenantReference(kind="internal", targets=targets)


def _provenance(*targets: str) -> TenantReference:
    return TenantReference(kind="internal", targets=targets, provenance=True)


def _history(*targets: str, required: bool = False) -> TenantReference:
    return TenantReference(kind="internal", targets=targets, history=True, required=required)


def _global(*targets: str) -> TenantReference:
    return TenantReference(kind="global", targets=targets)


def _opaque(reason: str) -> TenantReference:
    return TenantReference(kind="opaque", reason=reason)


def _polymorphic(discriminator: str, **by_value: str) -> TenantReference:
    return TenantReference(kind="polymorphic", discriminator=discriminator, by_value=by_value)


def _object(discriminator: str, **by_value: str) -> TenantReference:
    return TenantReference(kind="polymorphic", discriminator=discriminator, by_value=by_value, whole_object=True)


#: What only a shared row of a catalogue with a natural key carries (F-55).
_SHARED_ROW_FIELDS = (IDENTITY_FIELD, SHIPPED_FIELD)

_ACCOUNT_REF = TenantReference(kind="account")
_TENANT_REF = TenantReference(kind="tenant")
_STORAGE_REF = TenantReference(kind="storage")
_ATTACHMENT_REF = TenantReference(kind="attachment", targets=("attachments",))

_SECRET = "carries an encrypted secret of an integration; a new installation is configured anew (REQ-056 §8.3)"
_AUDIT = "an audit log with its own retention; it proves what happened in this installation (REQ-056 §8.3)"


class TenantArchiveError(ValueError):
    """The archive is not one this installation can import (format, checksum, content). Nothing was written."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        entries: list[str] | None = None,
        catalogue: list[CatalogueRefusal] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.entries = entries or []
        #: The shared catalogue rows the refusal is about, each with its reason (F-56).
        self.catalogue = catalogue or []


class TenantExportEngine:
    """Declares what a tenant archive holds and how its references are rewritten."""

    FORMAT = ARCHIVE_FORMAT

    #: Inventory collections the archive leaves out, each with the reason (written to ``excluded[]``).
    EXCLUDED: dict[str, str] = {
        "memberships": (
            "accounts are not the tenant's: memberships travel as members.jsonl (user key, display name, role, "
            "scopes, joined_at — no e-mail address, REQ-056 E-09) and are re-created by the admin's member mapping"
        ),
        "invitations": "invitation tokens and invitee e-mail addresses are credentials, not tenant data (§8.3)",
        "location_assignments": (
            "write grants bound to memberships of this installation; the new tenant's management assigns anew"
        ),
        "ai_provider_configs": _SECRET,
        "inventree_connections": _SECRET,
        "social_connections": (
            "linked accounts: each row is the permission of a person at another service, given to this installation; "
            "the accounts are linked anew (REQ-055 PS-PRI-053)"
        ),
        "inventree_references": "links to parts of the InvenTree instance the (not exported) connection points at",
        "stock_transactions": "the push queue of the (not exported) InvenTree connection",
        "api_keys": "API keys and their hashes are credentials (§8.3)",
        "tenant_ha_entity_grants": (
            "a platform admin's grant of the operator's own Home Assistant entities; meaningless elsewhere"
        ),
        "notifications": "notification delivery state of this installation's accounts (§8.3)",
        "dashboards": "personal views of this installation's accounts, not the tenant's data (REQ-045 §4.1)",
        "calendar_feeds": "iCal subscription tokens of this installation's accounts are credentials",
        "ai_conversations": "an account's chat transcripts with a provider configuration that is not exported",
        "ai_tip_cache": "a cache, regenerated on demand",
        # REQ-055 §37 (F-25, operator decision 2026-11-17). Levels chosen for single events (F-44) stay behind: what the
        # import rebuilds is internal until somebody releases it again. The rules of a profile travel with the profile.
        "plant_events": "an index derived from the exported documents; rebuilt from them after the import (F-26)",
        "import_jobs": "short-lived CSV upload jobs of this installation",
        "mcp_idempotency_record": "short-lived MCP replay protection of this installation",
        # REQ-053 WP 9.3: random ids of deleted buffered writes; replay protection of this installation, aged out by
        # a TTL index - meaningless in another installation, and no content of the tenant.
        "client_event_tombstones": "replay protection of buffered writes in this installation (TTL), no tenant content",
        "storage_release_retries": "owed deletes of this installation's object store (#2630), no tenant content",
        "ai_audit_log": _AUDIT,
        "mcp_audit_log": _AUDIT,
        "security_audit_log": _AUDIT,
        "social_audit_events": _AUDIT,
        "garden_plan_audit": _AUDIT,  # REQ-053 SR-011: the plan change log names this installation's accounts
        "tenant_erasure_records": "the proof of a tenant deletion in this installation",
        "tenant_export_requests": "export requests are not exported (§8.3)",
        # F-32 review SCR-003: no code path writes or reads it, so a genuine archive carries no row of it - and a
        # forged one could fill a collection no model checks. Excluded, an archive that carries it is refused.
        "diagnosis_requests": "declared and indexed, but no code path writes or reads it: there is no tenant data",
    }

    _ACCOUNT_EDGE = (
        "connects an account to its own data (sessions, keys, consents, requests); accounts are not exported"
    )
    _CATALOGUE_EDGE = (
        "relates two global catalogue rows only; an archive may never write catalogue relations every tenant reads"
    )

    #: Edge collections an import never writes, each with the reason (SEC-002 of the PR #2267 review).
    #: ``test_tenant_export_covers_the_inventory.py`` holds this and :attr:`IMPORTABLE_EDGES` against
    #: ``collections.EDGE_COLLECTIONS`` in both directions: a new edge collection needs a decision.
    EXCLUDED_EDGES: dict[str, str] = {
        "tenant_has_access": (
            "an access grant onto another tenant's catalogue rows; an archive must not grant itself access"
        ),
        "has_membership": "memberships are re-created from the admin's member mapping, never from an archive",
        "membership_in": "memberships are re-created from the admin's member mapping, never from an archive",
        "assignment_for": "location assignments are not exported (write grants bound to memberships)",
        "assignment_in_tenant": "location assignments are not exported (write grants bound to memberships)",
        "assigned_to_location": "location assignments are not exported (write grants bound to memberships)",
        "task_assigned_to": "points at an account; accounts are not exported",
        "has_api_key": _ACCOUNT_EDGE,
        "has_auth_provider": _ACCOUNT_EDGE,
        "has_consent": _ACCOUNT_EDGE,
        "has_restriction": _ACCOUNT_EDGE,
        "has_session": _ACCOUNT_EDGE,
        "requested_email_change": _ACCOUNT_EDGE,
        "requested_erasure": _ACCOUNT_EDGE,
        "requested_export": _ACCOUNT_EDGE,
        "user_favorites": _ACCOUNT_EDGE,
        "has_invitation": "invitations are credentials and not exported",
        "has_inventree_ref": "the InvenTree references are not exported",
        "has_stock_transaction": "the InvenTree push queue is not exported",
        "notified_about_plant": "notifications are not exported",
        "notified_about_task": "notifications are not exported",
        "notification_for_run": "notifications are not exported",
        "ai_audit_about": "the AI audit log is not exported",
        "ai_conversation_about": "AI conversations are not exported",
        "ai_tip_references_plant": "the AI tip cache is not exported",
        "ai_tip_references_run": "the AI tip cache is not exported",
        "contraindicated_with": _CATALOGUE_EDGE,
        "entry_uses_definition": _CATALOGUE_EDGE,
        "family_compatible_with": _CATALOGUE_EDGE,
        "family_incompatible_with": _CATALOGUE_EDGE,
        "rotation_after": _CATALOGUE_EDGE,
        "seq_has_entry": _CATALOGUE_EDGE,
        "shares_pest_risk": _CATALOGUE_EDGE,
        "targets_disease": _CATALOGUE_EDGE,
        "targets_pest": _CATALOGUE_EDGE,
        "vulnerable_in_phase": "declared in the graph, written by nothing; a pest is a catalogue row",
    }

    #: The edge collections an archive may carry and an import writes — an allowlist, not "whatever the
    #: database has" (SEC-002). An edge is still written only when at least one end is a row of the
    #: archive or the tenant itself (:meth:`TenantImportEngine.remap_edge`).
    IMPORTABLE_EDGES: frozenset[str] = frozenset(
        {
            "actuator_controls_location",
            "actuator_event",
            "actuator_has_override",
            "actuator_has_rule",
            "actuator_has_schedule",
            "adjacent_to",
            "applied_to_plant",
            "assessed_by_quality",
            "belongs_to_family",
            "belongs_to_tenant",
            "care_event_at",  # REQ-053 M1 (#2323): care_events → locations
            "care_event_for",
            "cloned_from",
            "compatible_fish_plant",
            "compatible_with",
            "confirms_care",
            "consists_of",
            "contains",
            "created_by_wizard",
            "current_phase",
            "cv_attached_to_inspection",
            "cv_diagnosed_for",
            "cv_diagnosis_found",
            "cv_phenotype_of",
            "demand_for_run",
            "descended_from",
            "detected_disease",
            "detected_pest",
            "enriched_by",
            "entry_for_species",
            "equipment_at",
            "fed_by",
            "feeding_for_stock",
            "feeding_used",
            "feeds_from",
            "fert_incompatible",
            "filled_with",
            "follows_plan",
            "follows_workflow",
            "generated_task",
            "governed_by",
            "grown_in",
            "harvested_as",
            "has_actuator",
            "has_burping_event",
            "has_care_profile",
            "has_climate_normal",
            "has_component",
            "has_cultivar",
            "has_diary_entry",
            "has_drying_progress",
            "has_entry",
            "has_fill_event",
            "has_fish_stock",
            "has_forecast",
            "has_garden_object",  # REQ-053 M1 (#2323): sites → garden_objects
            "has_harvest_indicator",
            "has_irrigation_demand",
            "has_irrigation_zone",  # REQ-053 M1 (#2323): sites → irrigation_zones
            "has_lifecycle",
            "has_maintenance",
            "has_overwintering_profile",
            "has_phase_entry",
            "has_phase_sequence",
            "has_schedule",
            "has_season_state",
            "has_slot",
            "has_state",
            "has_stock",
            "has_storage_observation",
            "has_succession_plan",
            "has_tank",
            "has_task",
            "has_weather_source_config",
            "has_yield_metric",
            "includes_cultivar",
            "includes_nutrient_plan",
            "includes_species",
            "includes_template",
            "incompatible_fish_plant",
            "incompatible_with",
            "inspected_by",
            "instance_of",
            "located_at",
            "located_in_zone",
            "location_profile",
            "log_fertilizer",
            "log_plant",
            "log_slot",
            "mixed_into",
            "monitors_tank",
            "next_phase",
            "observed_for_harvest",
            "overwinters_at",
            "pest_detection_flagged",
            "pest_detection_of",
            "pest_detection_suggested_inspection",
            "phase_history_edge",
            "phase_profile",
            "placed_in",
            "plan_uses_fertilizer",
            "post_harvest_of",
            "requires_phase",
            "requires_profile",
            "rule_monitors",
            "run_at_location",
            "run_contains",
            "run_follows_plan",
            "run_planned_at",  # REQ-053 M1 (#2323): planting_runs → slots
            "run_uses_substrate",
            "stock_of_species",
            "succession_at",
            "supplementation_for",
            "supplies",
            "system_has_growbed",
            "system_has_tank",
            "task_blocks",
            "task_cloned_from",
            "task_has_audit",
            "task_has_comment",
            "task_logged_as",  # REQ-053 M1 (#2323): tasks → care_events
            "task_recurs_from",
            "task_uses_activity",
            "to_run",
            "treatment_uses",
            "triggered_mold_alert",
            "uses_indicator",
            "uses_nutrients",
            "uses_overwintering_template",
            "uses_type",
            "water_test_for",
            "watered_plant",
            "watering_from",
            "wf_contains",
            "wf_executing",
            "wf_generated",
            "wf_has_phase",
            "zone_actuated_by",  # REQ-053 M1 (#2323): irrigation_zones → actuators
            "zone_covers",  # REQ-053 M1 (#2323): irrigation_zones → locations
            "zone_supplied_by",  # REQ-053 M1 (#2323): irrigation_zones → garden_objects
        }
    )

    #: Edge attributes that hold the key of an exported row: ``attribute -> collection``. The import gives the row a
    #: new key, so it rewrites the attribute with it (#3468).
    EDGE_KEY_ATTRIBUTES: dict[str, str] = {
        "propagation_event_key": "propagation_events",
        "transition_rule_key": "phase_transition_rules",
    }

    #: The edges between a species and what it grows by, with the collections of their ends (F-62). Every other edge
    #: needs one end of the garden; here **both** have to be rows of the archive, whatever collection an end claims:
    #: a phase hung on a shared species would show up in every garden of the target.
    OWN_SPECIES_EDGES: dict[str, tuple[str, str]] = {
        "has_lifecycle": ("species", "lifecycle_configs"),
        "consists_of": ("lifecycle_configs", "growth_phases"),
        "next_phase": ("growth_phases", "growth_phases"),
        "governed_by": ("growth_phases", "phase_transition_rules"),
        "requires_profile": ("growth_phases", "requirement_profiles"),
        "uses_nutrients": ("growth_phases", "nutrient_profiles"),
        "has_harvest_indicator": ("species", "harvest_indicators"),
    }

    #: Edges that may run from a **shared** row to one of the garden, each with the reason no other garden sees it
    #: (F-62). Any other edge that starts outside the archive is refused: what starts at a shared row is read as part
    #: of it, in every garden of the target.
    FROM_A_SHARED_ROW: dict[str, str] = {
        "has_cultivar": "a garden's own cultivar of a shared species; cultivars are read by species_key and garden",
        "compatible_with": "a shared species beside an own one; the neighbours are filtered by the reader's garden",
        "incompatible_with": "a shared species beside an own one; the neighbours are filtered by the reader's garden",
        "fert_incompatible": "a shared product beside an own one; the partner is filtered by the reader's garden, and "
        "without it the garden would mix what precipitates",
        "has_stock": "the garden's stock of a shared product; stocks are read by fertilizer_key and garden",
        "mixed_into": "the garden's tank fill mixed by a shared plan; nothing reads the edge from the plan",
    }

    #: Edges the seed wrote from every shared fish onto every species, gardens' own ones included (F-62). They tell
    #: nothing about the garden and an older archive carries them, so the import leaves them out and counts them.
    SEEDED_ONTO_OWN_ROWS: frozenset[str] = frozenset({"compatible_fish_plant", "incompatible_fish_plant"})

    #: Edges that belong to the garden of the row they **end** at, wherever they start; every other edge is written for
    #: the row it starts at. An export counts only its own garden's among the edges it leaves out.
    OF_THE_GARDEN_THEY_END_IN: frozenset[str] = frozenset({"has_cultivar", "has_stock", "mixed_into"})

    #: Edge collections whose ``_to`` only says what a row was copied from: a missing one leaves the edge out instead of
    #: refusing the archive, like the *provenance* field beside it (``nutrient_plans.cloned_from_key``, F-61).
    PROVENANCE_EDGES: frozenset[str] = frozenset({"cloned_from"})

    #: Fields an export removes before a row leaves the installation (SEC-005): an encrypted secret
    #: or a reference to one is configured anew in the target. Dot paths; lists are walked.
    REDACTED_FIELDS: dict[str, tuple[str, ...]] = {
        "weather_source_configs": ("sources.config.api_key_ref",),
        # No secret: the record a phase change is undone by (REQ-013 §4.3b) is good for 24 hours in the garden it was
        # written in, and names rows that may be gone by the time of the import.
        "phase_histories": ("run_transition",),
        # No secret: it names a row migration v0123 stamped *here*; its ``down`` must not empty an imported row.
        "task_templates": ("tenant_key_stamped_by", *_SHARED_ROW_FIELDS),
        # No secret: a garden's row has neither field, so one in an archive could only claim a shared name (F-55).
        "cultivars": _SHARED_ROW_FIELDS,
        "nutrient_plans": _SHARED_ROW_FIELDS,
        "substrates": _SHARED_ROW_FIELDS,
        "workflow_phases": _SHARED_ROW_FIELDS,
        # Nor has a row below an own species a tenant key: one found there is a legacy stamp (#1397, F-62).
        "lifecycle_configs": ("tenant_key", *_SHARED_ROW_FIELDS),
        "growth_phases": ("tenant_key", *_SHARED_ROW_FIELDS),
        "requirement_profiles": ("tenant_key",),
        "nutrient_profiles": ("tenant_key",),
        "phase_transition_rules": ("tenant_key",),
        "harvest_indicators": ("tenant_key",),
        # A credential, and the addresses this profile had here: they bind this installation, not the next (F-39).
        # So do the answers that were given for a page that can be seen here (F-42).
        "plant_identities": (
            "unlisted_access_token",
            "slug_history",
            "held_slugs",
            "slug_changed_at",
            "level_chosen_in",
            "checked_names",
            # How often the page was looked at here: only for those who manage the profile, not for every reader of the
            # archive (F-45).
            "view_counter",
        ),
    }

    #: Field names that look like a secret (``*_ref``, ``*token*``, ``*secret*``, ``*encrypted*``,
    #: ``*password*``, ``*api_key*``) and are none, with the reason. The guard in
    #: ``test_tenant_export_covers_the_inventory.py`` fails on a match that is neither here nor redacted.
    NOT_SECRET_FIELDS: dict[str, str] = {
        "photo_refs": "attachment ids of the tenant's own photos (rewritten on import)",
        "cover_photo_ref": "the attachment id of the cover photo (rewritten on import)",
        "external_ref": "a machine producer's idempotency key of a task (#1082), not a credential",
        "source_run_ref": "the id of the producer run (pipeline) that emitted a task, shown for traceability",
        "ppfd_ref": "a reference PPFD value of a lamp in µmol/m²/s (REQ-053 §9.8), a number, not an id",
        "product_ref": "{kind, key} of a product document of a care event (REQ-053 §20.10), not a credential",
        "source_ref": "{collection, key} of the event a care event mirrors (REQ-053 §20.10), not a credential",
    }

    #: Fields without a fixed shape that hold no reference, with the reason (F-61). The guard
    #: ``test_tenant_export_covers_the_inventory.py`` fails on a free dictionary of an exported model that is neither
    #: here nor declared as a reference.
    FREE_FORM_FIELDS: dict[str, dict[str, str]] = {
        "activities": {"recovery_days_by_species": "days by species *name*, as the seed and the editor write it"},
        "care_events": {"measurements": "values of a lab or EC measurement (``Measurement``), no key among them"},
        "cultivars": {"phase_watering_overrides": "days by phase *name*"},
        "harvest_observations": {"measurements": "values a person typed in"},
        "inspections": {"environmental_conditions": "values a person typed in"},
        "nutrient_profiles": {"micro_nutrients": "amounts by element name"},
        "pest_detections": {"findings.common_names_i18n": "names by language code"},
        "phase_transition_rules": {"required_conditions": "thresholds by condition name"},
        "plant_diary_entries": {"measurements": "values a person typed in"},
        "plant_identities": {
            "policy.rules": "modes and field names from closed lists by kind of event (``EventPolicy``)"
        },
        "requirement_profiles": {"light_spectrum": "shares by colour band"},
        "species": {"common_names_i18n": "names by language code"},
        "substrates": {"composition": "shares by component name"},
    }

    #: Inventory collections that hold global rows beside tenant-owned ones: a reference into one is either a row of
    #: the archive or a global catalogue row of the target. A global row has an empty ``tenant_key``; of the
    #: collections in :meth:`owned_by_species` the species above a row says whose it is.
    HYBRID_CATALOGUES: frozenset[str] = frozenset(
        {
            "species",
            "cultivars",
            "fertilizers",
            "nutrient_plans",
            "nutrient_plan_phase_entries",
            "substrates",
            "activities",
            "workflow_templates",
            "workflow_phases",
            "task_templates",
            "bed_templates",  # REQ-053 §20.12: system templates (no tenant_key) beside the tenant's own
            "lifecycle_configs",
            "growth_phases",
            "requirement_profiles",
            "nutrient_profiles",
            "phase_transition_rules",
            "harvest_indicators",
        }
    )

    #: Catalogues nothing can name a shared row of, with the reason. No field of an exported collection points into one
    #: (:meth:`validate`), and an edge onto a shared row of one stays out of the archive.
    UNNAMED_CATALOGUES: dict[str, str] = {
        "nutrient_plan_phase_entries": "the entry of a shared plan; a garden refers to the plan itself",
        "requirement_profiles": "the climate targets of a shared phase; a garden refers to the phase itself",
        "nutrient_profiles": "the nutrient targets of a shared phase; a garden refers to the phase itself",
        "phase_transition_rules": "the rule of a shared phase; a garden refers to the phase itself",
    }

    #: Reference fields by name, valid in every exported collection unless overridden below.
    FIELD_REFERENCES: dict[str, TenantReference] = {
        "tenant_key": _TENANT_REF,
        "storage_key": _STORAGE_REF,
        "photo_refs": _ATTACHMENT_REF,
        "cover_photo_ref": _ATTACHMENT_REF,
        # Places
        "site_key": _internal("sites"),
        "location_key": _internal("locations"),
        "parent_location_key": _internal("locations"),
        "sensor_location_key": _internal("locations"),
        "winter_quarter_key": _internal("locations"),
        "irrigation_zone_key": _internal("irrigation_zones"),  # REQ-053 §20.3 (WP 1.7, #2326)
        "slot_key": _internal("slots"),
        "slot_keys": _internal("slots"),
        "tank_key": _internal("tanks"),
        "source_tank_key": _internal("tanks"),
        "sensor_key": _internal("sensors"),
        # Plants and runs
        "plant_key": _internal("plant_instances"),
        "plant_keys": _internal("plant_instances"),
        "plant_instance_key": _internal("plant_instances"),
        "former_plant_instance_key": _internal("plant_instances"),
        "mother_key": _internal("plant_instances"),
        "source_plant_key": _internal("plant_instances"),
        "child_plant_keys": _internal("plant_instances"),
        "parent_plant_keys": _internal("plant_instances"),
        "planting_run_key": _internal("planting_runs"),
        "target_planting_run_key": _internal("planting_runs"),
        "clone_from_run_key": _internal("planting_runs"),
        "run_key": _internal("planting_runs"),
        "succession_plan_key": _internal("succession_plans"),
        "substrate_batch_key": _internal("substrate_batches"),
        "harvest_batch_key": _internal("harvest_batches"),
        "harvest_observation_key": _internal("harvest_observations"),
        "inspection_key": _internal("inspections"),
        "protocol_key": _internal("rooting_protocols"),
        "care_profile_key": _internal("care_profiles"),
        # Hybrid catalogues: a row of the archive, or a global row of the target
        "species_key": _internal("species"),
        "species_keys": _internal("species"),
        "recommended_species_keys": _internal("species"),
        "matched_species_key": _internal("species"),
        "cultivar_key": _internal("cultivars"),
        "fertilizer_key": _internal("fertilizers"),
        "product_key": _history("fertilizers"),
        "substrate_key": _internal("substrates"),
        "nutrient_plan_key": _internal("nutrient_plans"),
        "default_nutrient_plan_key": _internal("nutrient_plans"),
        # Named like a calculation, but a tank fill stores the plan it was mixed by (``TankService.record_fill_event``),
        # with a ``mixed_into`` edge from that plan (#3510).
        "mixing_result_key": _internal("nutrient_plans"),
        "activity_key": _internal("activities"),
        "workflow_template_key": _internal("workflow_templates"),
        "source_workflow_key": _provenance("workflow_templates"),
        "workflow_phase_key": _internal("workflow_phases"),
        # Work
        "task_key": _internal("tasks"),
        "parent_recurring_task_key": _internal("tasks"),
        "template_key": _internal("task_templates"),
        "workflow_execution_key": _internal("workflow_executions"),
        "watering_event_key": _internal("watering_events"),
        "watering_log_key": _internal("watering_logs"),
        "tank_fill_event_key": _internal("tank_fill_events"),
        # Control
        "actuator_key": _internal("actuators"),
        "actuator_keys": _internal("actuators"),
        "failed_actuator_keys": _internal("actuators"),
        "latched_rule_keys": _internal("control_rules"),
        "triggered_by_rule_key": _internal("control_rules"),
        "triggered_by_schedule_key": _internal("control_schedules"),
        # Aquaponics
        "system_key": _internal("aquaponic_systems"),
        "stock_key": _internal("fish_stocks"),
        # Global catalogues
        "family_key": _global("botanical_families"),
        "location_type_key": _global("location_types"),
        # The life cycle and the phases of an own species travel (F-62); of any other they are catalogue rows.
        "lifecycle_config_key": _internal("lifecycle_configs"),
        "lifecycle_key": _internal("lifecycle_configs"),
        "phase_sequence_key": _global("phase_sequences"),
        "phase_definition_key": _global("phase_definitions"),
        # A plant's phase is an entry of its species' phase sequence wherever the species has one
        # (PlantInstanceService._resolve_initial_phase_key prefers it); a growth phase of the lifecycle
        # config is the fallback, a bare phase definition the legacy shape. Without the first target no
        # garden with a plant of a sequenced species could be exported (v0.6.0, found by the F-15 manual run).
        "current_phase_key": _global("phase_sequence_entries", "growth_phases", "phase_definitions"),
        "indicator_key": _internal("harvest_indicators"),
        "treatment_key": _global("treatments"),
        "pest_key": _global("pests"),
        "matched_pest_key": _global("pests"),
        "detected_pest_keys": _global("pests"),
        "disease_key": _global("diseases"),
        "matched_disease_key": _global("diseases"),
        "detected_disease_keys": _global("diseases"),
        "matched_beneficial_key": _global("beneficials"),
        # Not references
        "adapter_key": _opaque("the id of a recognition adapter, not a document"),
        "trigger_reason_i18n_key": _opaque("an i18n message key"),
    }

    #: Per-collection overrides and additions (paths are dot-separated; lists are walked transparently).
    COLLECTION_REFERENCES: dict[str, dict[str, TenantReference]] = {
        # spec/privacy 08 §3.4 / 09 §5 (v0111): the keyed performer/author fields are account keys. Declared by
        # hand while ErasureEngine.EXCLUDED_USER_REFERENCES (not a rule) holds them: account_fields() reads the
        # rules only. A null — every stored value until PRIV-E13 — passes the import unchanged.
        "nutrient_plans": {"cloned_from_key": _provenance("nutrient_plans"), "author_user_key": _ACCOUNT_REF},
        "nutrient_plan_phase_entries": {
            "plan_key": _internal("nutrient_plans"),
            "delivery_channels.fertilizer_dosages.fertilizer_key": _internal("fertilizers"),
        },
        "substrates": {"mix_components.substrate_key": _internal("substrates")},
        # REQ-053 §15.1 (WP 1.7, #2326): the bed's substrate (GP-FR-121) — a tenant row or a global one.
        # WP 7.9 (#2475): `template_key` of a bed is a bed template (a system one stays by its fixed key); elsewhere the
        # name means a task template (FIELD_REFERENCES). Both only record where the bed's values came from (#2528):
        # provenance — kept when the archive or the target's catalogue has the row, cleared and counted otherwise.
        "locations": {
            "soil_profile.substrate_key": _provenance("substrates"),
            "template_key": _provenance("bed_templates"),
        },
        "task_templates": {"source_template_key": _provenance("task_templates")},
        # REQ-053 §20.10 (WP 1.9): the supersede chain of the care log points within the collection.
        "care_events": {
            "supersedes_key": _internal("care_events"),
            "superseded_by_key": _internal("care_events"),
            # WP 3.4 (#2394): a backfilled year names the family (global catalogue) and, optionally, the species.
            "rotation_entry.family_key": _global("botanical_families"),
            "rotation_entry.species_key": _internal("species"),
            # F-61: the product and the mirrored document are named by a pair. The product is history (its label stays
            # beside it).
            "product_ref.key": _object("kind", fertilizer="fertilizers").model_copy(update={"history": True}),
            "source_ref.key": _object(
                "collection",
                watering_events="watering_events",
                feeding_events="feeding_events",
                treatment_applications="treatment_applications",
                harvest_batches="harvest_batches",
                care_confirmations="care_confirmations",
            ),
        },
        # REQ-053 §20.11 (WP 7.1, #2467): a zone's water source is a garden object of the same site.
        "irrigation_zones": {"water_source_key": _internal("garden_objects")},
        # REQ-053 GP-FR-033 (WP 7.14): the site plan's underlay names one of the tenant's own attachments, which
        # the import maps to the restored attachment.
        "sites": {
            "plan.underlay.attachment_key": _ATTACHMENT_REF,
            # No stored site has a top-level ``underlay``: declared only because the export-coverage guard binds
            # ``SitePlan`` to ``sites`` and reads its key paths unprefixed (test_tenant_export_covers_the_inventory).
            "underlay.attachment_key": _ATTACHMENT_REF,
        },
        # REQ-053 §20.12 (WP 7.8, #2474): a template names the task templates it would bring (stored only).
        "bed_templates": {"recurring_task_templates": _internal("task_templates")},
        "overwintering_profiles": {"source_template_key": _global("overwintering_profile_templates")},
        "fish_stocks": {"species_key": _global("fish_species")},
        # What a phase of an own species aims at (F-62). The phase is a row of the archive, never a shared one: the
        # ownership check of the import holds every row to its parent, and a rule to its second phase.
        "requirement_profiles": {"phase_key": _internal("growth_phases")},
        "nutrient_profiles": {"phase_key": _internal("growth_phases")},
        "phase_transition_rules": {
            "from_phase_key": _internal("growth_phases"),
            "to_phase_key": _internal("growth_phases"),
        },
        "phase_histories": {
            "phase_key": _global("phase_sequence_entries", "growth_phases", "phase_definitions"),
            # The history of a run carries the run's key in this field.
            "plant_instance_key": _internal("plant_instances", "planting_runs"),
            # Redacted as a whole (``REDACTED_FIELDS``), so no archive carries these keys.
            "run_transition.closed_entries.history_key": _opaque("never exported: run_transition is redacted"),
            "run_transition.previous_phase_key": _opaque("never exported: run_transition is redacted"),
            "run_transition.plants.plant_key": _opaque("never exported: run_transition is redacted"),
            "run_transition.plants.history_key": _opaque("never exported: run_transition is redacted"),
            "run_transition.plants.closed_entries.history_key": _opaque("never exported: run_transition is redacted"),
            "run_transition.plants.previous_phase_key": _opaque("never exported: run_transition is redacted"),
            "run_transition.plants.started_tasks.task_key": _opaque("never exported: run_transition is redacted"),
        },
        "quality_assessments": {"batch_key": _internal("harvest_batches")},
        "yield_metrics": {"batch_key": _internal("harvest_batches")},
        "drying_progress": {"batch_key": _internal("post_harvest_batches")},
        "storage_observations": {"batch_key": _internal("post_harvest_batches")},
        "mold_alerts": {"batch_key": _internal("post_harvest_batches")},
        "burping_events": {"batch_key": _internal("post_harvest_batches")},
        "propagation_events": {"batch_key": _internal("propagation_batches")},
        "tank_fill_events": {
            "fertilizers_used.product_key": _history("fertilizers"),
            "performed_by_user_key": _ACCOUNT_REF,
        },
        "watering_events": {
            "fertilizers_used.product_key": _history("fertilizers"),
            "performed_by_user_key": _ACCOUNT_REF,
        },
        "maintenance_logs": {"performed_by_user_key": _ACCOUNT_REF},
        "feeding_events": {
            "fertilizers_used.fertilizer_key": _history("fertilizers", required=True),
            "performed_by_user_key": _ACCOUNT_REF,
        },
        "watering_logs": {
            "fertilizers_used.fertilizer_key": _history("fertilizers", required=True),
            "performed_by_user_key": _ACCOUNT_REF,
        },
        "workflow_templates": {
            "created_by_user_key": _ACCOUNT_REF,
            # A generated plan carries the key of the species' phase sequence, or of its lifecycle config where it has
            # none (``ActivityPlanService._species_lifecycle_keys``); the copy of a garden keeps it (F-61).
            "lifecycle_key": _global("phase_sequences", "lifecycle_configs"),
        },
        "plant_diary_entries": {
            "environment.sensor_key": _internal("sensors"),
            "analysis.analyzed_photo_ids": _ATTACHMENT_REF,
        },
        "plant_identities": {"avatar_attachment_id": _ATTACHMENT_REF, "header_attachment_id": _ATTACHMENT_REF},
        "pest_image_contributions": {
            "attachment_id": TenantReference(kind="attachment", targets=("attachments",), required=True)
        },
        # The account that switched the device by hand; no account erasure rule names the field, so it is stated here.
        "control_events": {"triggered_by_user": _ACCOUNT_REF},
        "inspections": {"findings.disease_key": _global("diseases"), "findings.pest_key": _global("pests")},
        "pest_detections": {
            "findings.matched_beneficial_key": _global("beneficials"),
            "findings.matched_pest_key": _global("pests"),
        },
        "plant_diagnosis_requests": {
            "classifications.matched_disease_key": _global("diseases"),
            "classifications.matched_pest_key": _global("pests"),
        },
        "identification_requests": {"results.matched_species_key": _internal("species")},
        "tasks": {
            "entity_key": _polymorphic(
                "entity_type",
                plant_instance="plant_instances",
                planting_run="planting_runs",
                location="locations",
                tank="tanks",
                site="sites",
                actuator="actuators",
            )
        },
        "workflow_executions": {
            "entity_key": _polymorphic(
                "entity_type",
                plant_instance="plant_instances",
                planting_run="planting_runs",
                location="locations",
                tank="tanks",
            )
        },
        "ha_publish_settings": {
            "entity_key": _polymorphic("entity_type", plant="plant_instances", tank="tanks", location="locations")
        },
    }

    # ── what the archive holds ────────────────────────────────────────

    @classmethod
    def exported_entries(cls) -> list[TenantErasureEntry]:
        """The inventory entries the archive carries, in inventory order (parents before children)."""
        return [entry for entry in TenantErasureEngine.INVENTORY if entry.collection not in cls.EXCLUDED]

    @classmethod
    def exported_collections(cls) -> list[str]:
        return [entry.collection for entry in cls.exported_entries()]

    @staticmethod
    def run_history_owners(exported_ids: set[str]) -> set[str]:
        """The edge ends the histories of the exported planting runs begin at (:data:`RUN_HISTORY_OWNER`)."""
        prefix = "planting_runs/"
        return {f"{RUN_HISTORY_OWNER}/{i.removeprefix(prefix)}" for i in exported_ids if i.startswith(prefix)}

    @staticmethod
    def edge_to_parent(collection: str) -> tuple[str, str] | None:
        """``(edge collection, parent collection)`` the app reads a row below a species by, if it is one (F-62)."""
        for entry in TenantErasureEngine.INVENTORY:
            if entry.collection == collection and entry.only_through_parents:
                (parent,) = entry.parents
                ends = (parent.collection, collection)
                (edge,) = [name for name, pair in TenantExportEngine.OWN_SPECIES_EDGES.items() if pair == ends]
                return edge, parent.collection
        return None

    @classmethod
    def global_catalogues(cls) -> frozenset[str]:
        """Collections whose every row is global (declared so by the tenant-erasure inventory)."""
        return frozenset(
            name
            for name, reason in TenantErasureEngine.NOT_TENANT_SCOPED.items()
            if reason.startswith("global catalogue")
        )

    @staticmethod
    def owned_by_species() -> frozenset[str]:
        """The collections whose rows carry no tenant key: the species above a row says whose it is (F-62)."""
        return frozenset(entry.collection for entry in TenantErasureEngine.INVENTORY if entry.only_through_parents)

    @classmethod
    def validate(cls) -> None:
        """Refuse declarations the import would have to guess at (called by the guards and before a run)."""
        inventory = {entry.collection for entry in TenantErasureEngine.INVENTORY}
        stale = sorted(set(cls.EXCLUDED) - inventory)
        if stale:
            raise ValueError(f"excluded collections that are not in the tenant-erasure inventory: {stale}")
        exported = set(cls.exported_collections())
        catalogues = cls.global_catalogues()
        pairs: list[tuple[str, dict[str, TenantReference]]] = [
            ("*", cls.FIELD_REFERENCES),
            *cls.COLLECTION_REFERENCES.items(),
        ]
        for collection, refs in pairs:
            if collection != "*" and collection not in exported:
                raise ValueError(f"references declared for '{collection}', which the archive does not carry")
            declared: dict[str, TenantReference] = refs
            for path, ref in declared.items():
                reference: TenantReference = ref
                by_value: dict[str, str] = reference.by_value
                cls._require_provenance_contract(f"{collection}.{path}", reference)
                cls._require_shape_contract(f"{collection}.{path}", reference)
                for target in reference.targets:
                    if reference.kind == "global" and target not in catalogues | cls.HYBRID_CATALOGUES:
                        raise ValueError(f"{collection}.{path}: '{target}' is not a global catalogue")
                    if reference.kind == "internal" and target not in exported:
                        raise ValueError(f"{collection}.{path}: '{target}' is not carried by the archive")
                for target in by_value.values():
                    if target not in exported:
                        raise ValueError(f"{collection}.{path}: '{target}' is not carried by the archive")
                for target in (*reference.targets, *by_value.values()):
                    if (target in catalogues or target in cls.HYBRID_CATALOGUES) and target not in CATALOGUE_KEYS:
                        raise ValueError(f"{collection}.{path}: nothing names a shared row of '{target}'")
        for edge, ends in cls.OWN_SPECIES_EDGES.items():
            if edge not in cls.IMPORTABLE_EDGES or not set(ends) <= exported:
                raise ValueError(f"edge {edge}: its ends {ends} are not carried by the archive")
        for edge in cls.FROM_A_SHARED_ROW:
            if edge not in cls.IMPORTABLE_EDGES or edge in cls.OWN_SPECIES_EDGES:
                raise ValueError(f"edge {edge}: no edge a garden's row may be reached by from a shared one")
        for attribute, target in cls.EDGE_KEY_ATTRIBUTES.items():
            if target not in exported:
                raise ValueError(f"edge attribute {attribute}: '{target}' is not carried by the archive")

    @staticmethod
    def _require_shape_contract(where: str, reference: TenantReference) -> None:
        """``whole_object`` and ``required`` only where the import applies them; anywhere else they would do nothing."""
        names_itself = reference.kind == "polymorphic" and reference.discriminator and where.count(".") > 1
        if reference.whole_object and not (names_itself and where.endswith(".key")):
            raise ValueError(f"{where}: whole_object needs the 'key' of an object that names its target")
        if reference.required and reference.kind != "attachment" and not reference.history:
            raise ValueError(f"{where}: required needs kind 'attachment' or history, not '{reference.kind}'")
        if reference.history and not (reference.kind == "internal" or reference.whole_object):
            raise ValueError(f"{where}: history needs kind 'internal' or whole_object, not '{reference.kind}'")

    @classmethod
    def _require_provenance_contract(cls, where: str, reference: TenantReference) -> None:
        """A provenance reference (cleared, never refusing - REQ-056 §8.4 step 1, #2528) is an ``internal`` one into
        hybrid catalogues only: elsewhere a key found nowhere is a broken archive, not a copy's lost origin."""
        if not reference.provenance:
            return
        if reference.kind != "internal":
            raise ValueError(f"{where}: provenance needs kind 'internal', not '{reference.kind}'")
        outside = sorted(set(reference.targets) - cls.HYBRID_CATALOGUES)
        if outside or not reference.targets:
            raise ValueError(f"{where}: provenance into {outside or 'no target'} - only hybrid catalogues qualify")

    # ── which fields are references ───────────────────────────────────

    @classmethod
    def account_fields(cls, collection: str) -> frozenset[str]:
        """The account fields of *collection*, read off the account erasure (one declaration, #1700)."""
        fields = {rule.user_field for rule in ErasureEngine.ANONYMIZE_COLLECTIONS if rule.collection == collection}
        fields |= {
            step.user_field
            for step in ErasureEngine.DELETE_STEPS
            if step.collection == collection and step.kind == "document" and step.user_field
        }
        return frozenset(fields)

    @classmethod
    def references_of(cls, collection: str) -> dict[str, TenantReference]:
        """Every declared reference path of *collection* (field defaults, overrides, account fields)."""
        refs: dict[str, TenantReference] = dict(cls.FIELD_REFERENCES)
        for field in cls.account_fields(collection):
            refs[field] = _ACCOUNT_REF
        refs.update(cls.COLLECTION_REFERENCES.get(collection, {}))
        return refs

    @staticmethod
    def targets_of(reference: TenantReference, holder: dict[str, Any]) -> tuple[str, ...]:
        """The collections *reference* may point into; *holder* carries the discriminator of a polymorphic one."""
        if reference.kind == "polymorphic":
            target = reference.by_value.get(str(holder.get(reference.discriminator or "")))
            return (target,) if target else ()
        return reference.targets

    @classmethod
    def references_in(
        cls, collection: str, document: dict[str, Any]
    ) -> list[tuple[TenantReference, str, dict[str, Any]]]:
        """Every non-empty string value at a declared reference path of *document*, with the object that carries its
        discriminator: the object itself for one that names its own target, else the document."""
        return [located[1:] for located in cls.located_references_in(collection, document)]

    @classmethod
    def located_references_in(
        cls, collection: str, document: dict[str, Any]
    ) -> list[tuple[str, TenantReference, str, dict[str, Any]]]:
        """:meth:`references_in` with the declared path each value stands at."""
        found: list[tuple[str, TenantReference, str, dict[str, Any]]] = []
        for path, reference in cls.references_of(collection).items():
            dotted: str = path
            segments: list[str] = dotted.split(".")
            holders: list[Any] = _values_at(document, segments[:-1]) if reference.whole_object else [document]
            for holder in holders:
                if not isinstance(holder, dict):
                    continue
                for value in _values_at(holder, segments[-1:] if reference.whole_object else segments):
                    if isinstance(value, str) and value:
                        found += [(dotted, reference, value, holder)]
        return found

    @classmethod
    def catalogue_targets(cls, reference: TenantReference, holder: dict[str, Any]) -> tuple[str, ...]:
        """The catalogues among the targets of *reference*: where a key the archive does not carry is looked for."""
        if reference.kind not in ("internal", "polymorphic", "global"):
            return ()
        catalogues = cls.global_catalogues()
        return tuple(t for t in cls.targets_of(reference, holder) if t in cls.HYBRID_CATALOGUES or t in catalogues)

    @staticmethod
    def looks_like_reference(name: str) -> bool:
        """The name of a field the import must know: ``*_key(s)``, ``*attachment_id(s)``, ``*photo_id(s)``."""
        return name.endswith(("_key", "_keys", "attachment_id", "attachment_ids", "photo_id", "photo_ids"))

    @staticmethod
    def names_its_target(fields: Collection[str]) -> bool:
        """Whether an object with these *fields* is a reference by itself: ``{kind, key}`` or ``{collection, key}``."""
        return "key" in fields and ("kind" in fields or "collection" in fields)

    @classmethod
    def undeclared_reference_paths(cls, collection: str, document: dict[str, Any]) -> list[str]:
        """Every reference path in *document* the declarations do not cover (sorted): a name of
        :meth:`looks_like_reference`, or the ``key`` of an object that names its target."""
        declared = set(cls.references_of(collection))
        found: set[str] = set()
        _collect_key_paths(document, "", declared, found, frozenset(cls.FREE_FORM_FIELDS.get(collection, {})))
        return sorted(found)

    # ── manifest ──────────────────────────────────────────────────────

    @classmethod
    def excluded_manifest(cls) -> list[dict[str, str]]:
        """The ``excluded[]`` block: every inventory collection left out, plus the stores outside ArangoDB.

        TimescaleDB readings are not excluded: they travel as the optional ``timeseries/readings.csv``.
        """
        rows = [{"collection": name, "reason": reason} for name, reason in sorted(cls.EXCLUDED.items())]
        rows.append(
            {
                "collection": "pgvector:recognition_embeddings",
                "reason": "recognition vectors are recomputed from the photos or missing (REQ-056 §8.3)",
            }
        )
        return rows


def _values_at(node: Any, segments: list[str]) -> list[Any]:
    """Every value at *segments* in *node*, walking lists transparently (lists at the leaf are flattened)."""
    if isinstance(node, list):
        return [value for item in node for value in _values_at(item, segments)]
    if not isinstance(node, dict) or segments[0] not in node:
        return []
    value = node[segments[0]]
    if len(segments) > 1:
        return _values_at(value, segments[1:])
    return list(value) if isinstance(value, list) else [value]


def _collect_key_paths(
    value: Any, prefix: str, declared: set[str], found: set[str], free_form: frozenset[str], *, typed_in: bool = False
) -> None:
    """Add to *found* every reference path under *value* that *declared* does not hold.

    In a *free_form* field (*typed_in*) a ``kind`` beside a ``key`` is a person's own wording, not an object that names
    its target; a ``*_key`` name counts there as everywhere.
    """
    if isinstance(value, list):
        for inner in value:
            _collect_key_paths(inner, prefix, declared, found, free_form, typed_in=typed_in)
        return
    if not isinstance(value, dict):
        return
    mapping: dict[str, Any] = value
    if prefix and not typed_in and mapping.get("key") and TenantExportEngine.names_its_target(mapping):
        path = f"{prefix}key"
        if path not in declared:
            found.add(path)
    for name, inner in mapping.items():
        label: str = str(name)
        if label[:1] == "_":
            continue
        path = f"{prefix}{label}"
        if TenantExportEngine.looks_like_reference(label) and path not in declared:
            found.add(path)
        _collect_key_paths(inner, f"{path}.", declared, found, free_form, typed_in=typed_in or path in free_form)


# ── serialisation ─────────────────────────────────────────────────────


def _json_default(value: Any) -> Any:
    if isinstance(value, datetime | date):
        instant: datetime | date = value
        return instant.isoformat()
    if isinstance(value, set | frozenset | tuple):
        return list(value)
    raise TypeError(f"not serialisable: {type(value).__name__}")


def archive_document(document: dict[str, Any], *, collection: str | None = None) -> dict[str, Any]:
    """A stored document as the archive carries it: without ``_id``/``_rev``, ``_key`` kept as source key.

    With *collection*, every :attr:`TenantExportEngine.REDACTED_FIELDS` path of that collection is
    removed (SEC-005) — on export, and again on import for an archive another installation wrote.
    """
    kept = {name: value for name, value in document.items() if name not in _SYSTEM_ATTRIBUTES}
    for path in TenantExportEngine.REDACTED_FIELDS.get(collection or "", ()):
        dotted: str = path
        kept = _without(kept, dotted.split("."))
    return kept


def _history_of(collection: str) -> list[tuple[list[str], TenantReference]]:
    refs = TenantExportEngine.references_of(collection)
    return [(path.split("."), ref) for path, ref in refs.items() if ref.history]


def history_keys(collection: str, document: dict[str, Any]) -> dict[str, set[str]]:
    """Catalogue -> the keys the history references of *document* name (F-61)."""
    named: dict[str, set[str]] = {}
    for segments, reference in _history_of(collection):

        def note(value: Any, reference: TenantReference = reference, field: str = segments[-1]) -> Any:
            for target, key in _history_target(value, reference, field):
                named.setdefault(target, set()).add(key)
            return value

        _replaced(document, segments[:-1] if reference.whole_object else segments, note)
    return named


def settle_history(collection: str, document: dict[str, Any], known: dict[str, set[str]]) -> tuple[dict[str, Any], int]:
    """A copy of *document* without the history references that are in no *known* row, and how many were emptied.

    The export calls it with the rows of its own installation, so the archive states what was gone at the source.
    """
    emptied = 0
    for segments, reference in _history_of(collection):

        def settle(value: Any, reference: TenantReference = reference, field: str = segments[-1]) -> Any:
            nonlocal emptied
            if all(key in known.get(target, set()) for target, key in _history_target(value, reference, field)):
                return value
            emptied += 1
            return "" if reference.required else None

        document = _replaced(document, segments[:-1] if reference.whole_object else segments, settle)
    return document, emptied


def _history_target(value: Any, reference: TenantReference, field: str) -> list[tuple[str, str]]:
    """``[(catalogue, key)]`` of one stored value, or ``[]`` when it names no product."""
    if not reference.whole_object:
        target, key = reference.targets[0], value
    elif isinstance(value, dict):
        target, key = reference.by_value.get(str(value.get(reference.discriminator or "")), ""), value.get(field)
    else:
        return []
    return [(target, key)] if target and isinstance(key, str) and key else []


def _replaced(node: Any, segments: list[str], change: Callable[[Any], Any]) -> Any:
    """A copy of *node* with *change* applied to the value at *segments* (lists are walked transparently)."""
    if isinstance(node, list):
        return [_replaced(item, segments, change) for item in node]
    if not segments:
        return change(node)
    if not isinstance(node, dict) or segments[0] not in node:
        return node
    return {**node, segments[0]: _replaced(node[segments[0]], segments[1:], change)}


def _without(node: Any, segments: list[str]) -> Any:
    """A copy of *node* without the field at *segments* (lists are walked transparently)."""
    if isinstance(node, list):
        return [_without(item, segments) for item in node]
    if not isinstance(node, dict):
        return node
    mapping: dict[str, Any] = node
    head, rest = segments[0], segments[1:]
    if head not in mapping:
        return mapping
    copy = dict(mapping)
    if rest:
        copy[head] = _without(mapping[head], rest)
    else:
        del copy[head]
    return copy


def readings_csv_rows(readings: Iterable[ArchivedReading]) -> list[list[str]]:
    """The cells of ``timeseries/readings.csv`` for *readings*, in :data:`READINGS_COLUMNS` order."""
    rows: list[list[str]] = []
    for reading in readings:
        metadata = (
            json.dumps(reading.metadata, ensure_ascii=False, sort_keys=True, default=_json_default)
            if reading.metadata is not None
            else ""
        )
        rows.append(
            [
                reading.series,
                reading.time.isoformat(),
                csv_text(reading.sensor_key),
                csv_text(reading.sensor_type),
                csv_number(reading.value),
                csv_text(reading.unit),
                csv_text(reading.source),
                csv_number(reading.quality_score),
                csv_number(reading.raw_value),
                csv_text(metadata),
                csv_number(reading.avg_value),
                csv_number(reading.min_value),
                csv_number(reading.max_value),
                "" if reading.sample_count is None else str(reading.sample_count),
            ]
        )
    return rows


def manifest_signature(manifest: dict[str, Any], signing_key: bytes) -> str:
    """HMAC-SHA256 over the canonical manifest without its ``signature`` (SEC-003).

    The manifest lists the SHA-256 of every part, so the signature authenticates the whole
    archive — for the installation that holds *signing_key*. The per-part hashes alone only
    detect corruption: anyone can recompute them after an edit.
    """
    body = {name: value for name, value in manifest.items() if name != "signature"}
    canonical = json.dumps(body, ensure_ascii=False, sort_keys=True, default=_json_default).encode("utf-8")
    return hmac.new(signing_key, canonical, hashlib.sha256).hexdigest()


def _line(document: dict[str, Any]) -> bytes:
    return json.dumps(document, ensure_ascii=False, sort_keys=True, default=_json_default).encode("utf-8") + b"\n"


class ArchiveTooLargeError(Exception):
    """The archive grew past its limit while being written (REQ-056 §8.3, ``too_large``)."""


class TenantArchiveWriter:
    """Writes one archive into a seekable binary file; hashes and counts every part.

    Each part is opened once and written line by line (no part is held whole in memory).
    The size limit is checked against the bytes written to the file after every page of a
    part, every part and every object — a run past the limit stops with
    :class:`ArchiveTooLargeError` before more is read.
    """

    def __init__(self, target: IO[bytes], *, max_bytes: int | None) -> None:
        self._target = target
        self._zip: zipfile.ZipFile = zipfile.ZipFile(
            target, mode="w", compression=zipfile.ZIP_DEFLATED, allowZip64=True
        )
        self._max_bytes = max_bytes
        self._parts: dict[str, dict[str, Any]] = {}

    def _check_size(self) -> None:
        if self._max_bytes is not None and self._target.tell() > self._max_bytes:
            raise ArchiveTooLargeError

    def write_json(self, name: str, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=_json_default).encode("utf-8")
        self._zip.writestr(name, data)
        self._parts[name] = {"rows": 1, "sha256": hashlib.sha256(data).hexdigest()}
        self._check_size()

    def write_lines(self, name: str, pages: Iterable[list[dict[str, Any]]]) -> int:
        """Write *pages* of documents as one JSONL part; returns the row count (``0`` writes nothing)."""
        digest = hashlib.sha256()
        rows = 0
        handle = None
        try:
            for page in pages:
                for document in page:
                    if handle is None:
                        handle = self._zip.open(name, mode="w", force_zip64=True)
                    line = _line(document)
                    handle.write(line)
                    digest.update(line)
                    rows += 1
                if handle is not None:
                    self._check_size()
        finally:
            if handle is not None:
                handle.close()
        if rows:
            self._parts[name] = {"rows": rows, "sha256": digest.hexdigest()}
            self._check_size()
        return rows

    def write_csv(self, name: str, header: Iterable[str], pages: Iterable[list[list[str]]]) -> int:
        """Write *pages* of CSV rows under one *header* as one part; returns the data rows (``0`` writes nothing).

        Streams: each page is encoded and written before the next is read, and the size limit is
        checked after every page — a part past the limit stops the source it is read from.
        """
        digest = hashlib.sha256()
        rows = 0
        handle = None
        try:
            for page in pages:
                if not page:
                    continue
                buffer = io.StringIO()
                out = csv.writer(buffer, lineterminator="\r\n")
                if handle is None:
                    handle = self._zip.open(name, mode="w", force_zip64=True)
                    out.writerow(list(header))
                out.writerows(page)
                data = buffer.getvalue().encode("utf-8")
                handle.write(data)
                digest.update(data)
                rows += len(page)
                self._check_size()
        finally:
            if handle is not None:
                handle.close()
        if rows:
            self._parts[name] = {"rows": rows, "sha256": digest.hexdigest()}
            self._check_size()
        return rows

    def write_object(self, path: str, data: bytes) -> None:
        name = f"{OBJECTS_DIR}{path}"
        self._zip.writestr(name, data)
        self._parts[name] = {"rows": 1, "sha256": hashlib.sha256(data).hexdigest()}
        self._check_size()

    def finish(self, manifest: dict[str, Any], *, signing_key: bytes | None = None) -> dict[str, int]:
        """Write ``manifest.json`` (every part's count and hash, signed when a key is given) and close."""
        payload: dict[str, Any] = {**manifest, "files": dict(sorted(self._parts.items()))}
        if signing_key:
            payload["signature"] = {"alg": "HMAC-SHA256", "value": manifest_signature(payload, signing_key)}
        self._zip.writestr(
            MANIFEST_NAME, json.dumps(payload, ensure_ascii=False, sort_keys=True, default=_json_default)
        )
        self._zip.close()
        self._check_size()
        return {name: int(part["rows"]) for name, part in self._parts.items()}

    def abort(self) -> None:
        with contextlib.suppress(Exception):  # the archive is discarded either way
            self._zip.close()


# ── reading ───────────────────────────────────────────────────────────


#: Entries a tenant archive may hold; checked on the ZIP directory before anything is read (SEC-008).
MAX_ARCHIVE_ENTRIES = 200_000

#: ``tenant.json`` is a handful of fields; more is not a tenant document.
MAX_TENANT_JSON_BYTES = 1024 * 1024

#: The deepest nesting a stored document reaches is single digits; anything deeper is crafted.
MAX_JSON_DEPTH = 32

#: Everything an archive may unpack to, documents and objects together (SEC-R2-01 of the PR #2267
#: review). Fixed, not derived from the upload limit: the archive is held in memory while it is
#: verified, and an upload limit an operator raises must not raise what one request may allocate.
MAX_UNCOMPRESSED_BYTES = 1024 * 1024 * 1024

#: Every part but ``objects/`` — the JSON that is parsed into Python objects, several times its
#: size in memory. A real tenant's documents are a few MiB; 128 MiB is a very large garden.
MAX_DOCUMENT_BYTES = 128 * 1024 * 1024

#: Rows one JSONL part may hold, and all parts together. Counted on the bytes before a line is
#: split or parsed: a part of empty objects (``{}\n``) is three bytes a row and a Python dict each.
MAX_ROWS_PER_PART = 250_000
MAX_ROWS = 1_000_000

#: Lines of ``catalogue.jsonl``: more than every shared catalogue row a garden could name.
MAX_CATALOGUE_ENTRIES = 50_000

#: Unpacked size over packed size above which an entry is a decompression bomb, not a document.
#: Deflated JSONL of real rows stays far below it (repeated keys reach 10-20x); a run of ``{}\n``
#: deflates about 1000x.
MAX_COMPRESSION_RATIO = 100

#: One JSONL line — one stored document. Checked on the bytes before the line is parsed (R3-02 of the
#: PR #2267 review): the row bound counts lines, and a single 25 MiB line of ``[{},{},…]`` is one row
#: and millions of dicts. A real document is a few KiB.
MAX_LINE_BYTES = 1024 * 1024

#: JSON values (objects, arrays, scalars) all parts of one archive may hold together, counted while the
#: depth is checked. Bounds what many lines just under :data:`MAX_LINE_BYTES` can still allocate.
MAX_JSON_NODES = 5_000_000

#: Below this unpacked size the ratio is not checked: a small, repetitive part may compress well.
_RATIO_FLOOR_BYTES = 1024 * 1024


@dataclass(frozen=True)
class _ReadLimits:
    total: int
    entry: int
    entries: int
    documents: int
    rows_per_part: int
    rows: int
    ratio: int


class _NodeBudget:
    """The JSON values one archive may still hold (:data:`MAX_JSON_NODES`), shared by all its parts."""

    def __init__(self, nodes: int) -> None:
        self.left = nodes

    def take(self, part: str) -> None:
        self.left -= 1
        if self.left < 0:
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED",
                f"{part}: the archive holds too many JSON values (more than {MAX_JSON_NODES})",
            )


def _check_depth(value: Any, part: str, budget: _NodeBudget | None = None) -> None:
    """Refuse a parsed value nested deeper than :data:`MAX_JSON_DEPTH` (iterative: no recursion to exhaust).

    With *budget*, every value is counted against the archive's node budget (R3-02).
    """
    stack: list[tuple[Any, int]] = [(value, 0)]
    while stack:
        node, depth = stack.pop()
        if budget is not None:
            budget.take(part)
        if depth > MAX_JSON_DEPTH:
            raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"{part}: nested deeper than {MAX_JSON_DEPTH}")
        if isinstance(node, dict):
            mapping: dict[str, Any] = node
            stack.extend((inner, depth + 1) for inner in mapping.values())
        elif isinstance(node, list):
            items: list[Any] = node
            stack.extend((inner, depth + 1) for inner in items)


def _loads(data: bytes, part: str, budget: _NodeBudget | None = None) -> Any:
    try:
        value = json.loads(data)
    except (ValueError, RecursionError) as exc:
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"{part} is not JSON") from exc
    _check_depth(value, part, budget)
    return value


def _parse_lines(data: bytes, part: str, max_rows: int, budget: _NodeBudget | None = None) -> list[dict[str, Any]]:
    """The rows of one JSONL part; more than *max_rows* refuses before a line is split or parsed (SEC-R2-01).

    A line longer than :data:`MAX_LINE_BYTES` refuses before it is parsed, and every parsed value is
    counted against the archive's *budget* (R3-02).
    """
    # ``bytes.splitlines`` breaks at ``\n``, ``\r`` and ``\r\n``: their count bounds the line count.
    if data.count(b"\n") + data.count(b"\r") > max_rows:
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"{part}: more than {max_rows} rows")
    rows: list[dict[str, Any]] = []
    lines: list[bytes] = data.splitlines()
    for number, raw in enumerate(lines, start=1):
        line: bytes = raw
        if not line.strip():
            continue
        if len(line) > MAX_LINE_BYTES:
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED", f"{part}: line {number} is longer than {MAX_LINE_BYTES} bytes"
            )
        document = _loads(line, f"{part}: line {number}", budget)
        if not isinstance(document, dict):
            raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"{part}: line {number} is not an object")
        rows.append(document)
    if len(rows) > max_rows:
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"{part}: more than {max_rows} rows")
    return rows


def read_tenant_archive(
    source: IO[bytes],
    *,
    max_uncompressed_bytes: int | None = None,
    max_entry_bytes: int | None = None,
    max_entries: int | None = None,
    signing_key: bytes | None = None,
    max_document_bytes: int | None = None,
    max_rows_per_part: int | None = None,
    max_rows: int | None = None,
    max_compression_ratio: int | None = None,
    keep_objects: bool = True,
) -> TenantArchive:
    """Verify and parse an archive: directory bounds, format, every checksum, every part listed.

    Everything the ZIP directory can tell — entry count, each entry's and the total
    uncompressed size, the size of all document parts together, each entry's compression
    ratio, the size of ``tenant.json`` — is checked **before** any entry is decompressed
    (SEC-008, SEC-R2-01). The total is never more than :data:`MAX_UNCOMPRESSED_BYTES`,
    whatever the caller asks for. The rows of a JSONL part are counted before the part is
    split into lines. Every failure of the ZIP or JSON reader is a refusal
    (:class:`TenantArchiveError`: ``IMPORT_FORMAT_UNSUPPORTED`` / ``IMPORT_CHECKSUM_MISMATCH``),
    never an unhandled exception. With *signing_key* the manifest signature is checked:
    ``TenantArchive.verified`` says whether this installation wrote the archive unchanged
    (SEC-003); an unsigned or foreign archive reads as unverified, it is not refused.

    A bound left ``None`` is this module's constant, read when the archive is read — the import and the
    export's importability check (REQ-056 §8.3 v1.9) pass none of them and therefore always apply the same ones.

    With ``keep_objects=False`` every ``objects/`` entry is decompressed in chunks, its checksum and length
    taken on the way, and its bytes dropped (#3140): the verdict is the same — the same bounds, the same
    checksum and path checks, ``TenantArchive.object_sizes`` filled the same — but ``TenantArchive.objects``
    stays empty, so a verdict over a large archive holds no object in memory (the export's read-back).
    """
    limits = _read_limits(
        max_uncompressed_bytes=max_uncompressed_bytes,
        max_entry_bytes=max_entry_bytes,
        max_entries=max_entries,
        max_document_bytes=max_document_bytes,
        max_rows_per_part=max_rows_per_part,
        max_rows=max_rows,
        max_compression_ratio=max_compression_ratio,
    )
    with _as_refusal():
        archive = _read(source, limits, signing_key, keep_objects=keep_objects)
    return archive


def check_tenant_archive_directory(source: IO[bytes], *, max_entry_bytes: int | None = None) -> None:
    """The bounds :func:`read_tenant_archive` checks on the ZIP directory, before any entry is decompressed.

    Entry count, each entry's and the total unpacked size, the documents' size, every entry's compression ratio,
    duplicates and the size of ``manifest.json`` and ``tenant.json`` — with the reader's defaults and the given
    per-entry bound, exactly as the import reads them. Nothing is decompressed: a tool that reads parts itself
    (``scripts/measure_tenant_archive.py``) calls this first. Raises :class:`TenantArchiveError`.
    """
    limits = _read_limits(max_entry_bytes=max_entry_bytes)
    with _as_refusal(), zipfile.ZipFile(source) as archive:
        _checked_directory(archive, limits)


def _read_limits(
    *,
    max_uncompressed_bytes: int | None = None,
    max_entry_bytes: int | None = None,
    max_entries: int | None = None,
    max_document_bytes: int | None = None,
    max_rows_per_part: int | None = None,
    max_rows: int | None = None,
    max_compression_ratio: int | None = None,
) -> _ReadLimits:
    total = min(max_uncompressed_bytes or MAX_UNCOMPRESSED_BYTES, MAX_UNCOMPRESSED_BYTES)
    return _ReadLimits(
        total=total,
        entry=min(max_entry_bytes or total, total),
        entries=MAX_ARCHIVE_ENTRIES if max_entries is None else max_entries,
        documents=min(MAX_DOCUMENT_BYTES if max_document_bytes is None else max_document_bytes, total),
        rows_per_part=MAX_ROWS_PER_PART if max_rows_per_part is None else max_rows_per_part,
        rows=MAX_ROWS if max_rows is None else max_rows,
        ratio=MAX_COMPRESSION_RATIO if max_compression_ratio is None else max_compression_ratio,
    )


@contextlib.contextmanager
def _as_refusal() -> Iterator[None]:
    """Every failure of the ZIP or JSON reader as a :class:`TenantArchiveError`, never an unhandled exception."""
    try:
        yield
    except TenantArchiveError:
        raise
    except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, NotImplementedError, EOFError, OSError) as exc:
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", "the archive cannot be read") from exc
    except (zlib.error, ValueError, TypeError, KeyError) as exc:
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", "the archive's content has the wrong shape") from exc


def _checked_directory(archive: zipfile.ZipFile, limits: _ReadLimits) -> dict[str, zipfile.ZipInfo]:
    """The archive's entries by name (directories skipped), every directory bound checked (SEC-008, SEC-R2-01)."""
    listed_infos: list[zipfile.ZipInfo] = archive.infolist()
    if len(listed_infos) > limits.entries:
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"the archive holds more than {limits.entries} entries")
    infos: dict[str, zipfile.ZipInfo] = {}
    for listed in listed_infos:
        info: zipfile.ZipInfo = listed
        if info.is_dir():
            continue
        if info.file_size > limits.entry and not is_timeseries_part(info.filename):
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED",
                f"an entry unpacks beyond the limit of {limits.entry} bytes: {info.filename}",
            )
        if info.filename in infos:
            raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"a duplicate entry: {info.filename}")
        infos[info.filename] = info
    _check_directory(infos, limits)
    return infos


def _check_directory(infos: dict[str, zipfile.ZipInfo], limits: _ReadLimits) -> None:
    """The bounds the ZIP directory alone can prove, before one entry is decompressed (SEC-008, SEC-R2-01)."""
    read = {name: info for name, info in infos.items() if not is_timeseries_part(name)}
    if sum(info.file_size for info in read.values()) > limits.total:
        raise TenantArchiveError(
            "IMPORT_FORMAT_UNSUPPORTED", f"the archive unpacks beyond the import limit of {limits.total} bytes"
        )
    documents = sum(info.file_size for name, info in read.items() if name[: len(OBJECTS_DIR)] != OBJECTS_DIR)
    if documents > limits.documents:
        raise TenantArchiveError(
            "IMPORT_FORMAT_UNSUPPORTED",
            f"the archive's documents unpack beyond the import limit of {limits.documents} bytes",
        )
    # The ratio bounds the streamed ``timeseries/`` parts too: they escape the size bounds above (only the
    # archive's own limit applies to them, F-16), so a deflate bomb in them would otherwise be unbounded.
    for name, info in infos.items():
        if info.file_size > _RATIO_FLOOR_BYTES and info.file_size > limits.ratio * max(info.compress_size, 1):
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED", f"an entry exceeds the compression ratio limit of {limits.ratio}: {name}"
            )
    if MANIFEST_NAME not in infos:
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", "the archive has no readable manifest.json")
    if infos[MANIFEST_NAME].file_size > MAX_TENANT_JSON_BYTES:
        # One entry per file of the archive: the number of files is the second limit beside the size (#3140).
        raise TenantArchiveError(
            "IMPORT_FORMAT_UNSUPPORTED", f"manifest.json is larger than {MAX_TENANT_JSON_BYTES} bytes (too many files)"
        )
    if TENANT_NAME in infos and infos[TENANT_NAME].file_size > MAX_TENANT_JSON_BYTES:
        raise TenantArchiveError(
            "IMPORT_FORMAT_UNSUPPORTED", f"tenant.json is larger than {MAX_TENANT_JSON_BYTES} bytes"
        )


#: Chunk in which a streamed object is decompressed and hashed (:func:`_streamed_digest`).
_STREAM_CHUNK = 1024 * 1024


def _streamed_digest(archive: zipfile.ZipFile, name: str) -> tuple[str, int]:
    """``(sha256 hex, length)`` of one entry, decompressed in chunks — the bytes are never held (#3140)."""
    digest = hashlib.sha256()
    length = 0
    with archive.open(name) as handle:
        while chunk := handle.read(_STREAM_CHUNK):
            digest.update(chunk)
            length += len(chunk)
    return digest.hexdigest(), length


def _read(
    source: IO[bytes], limits: _ReadLimits, signing_key: bytes | None, *, keep_objects: bool = True
) -> TenantArchive:
    archive = zipfile.ZipFile(source)
    with archive:
        infos = _checked_directory(archive, limits)
        parsed = _loads(archive.read(MANIFEST_NAME), MANIFEST_NAME)
        manifest: dict[str, Any] = parsed if isinstance(parsed, dict) else {}
        if str(manifest.get("format")) in OUTDATED_FORMATS:
            raise TenantArchiveError(
                "IMPORT_FORMAT_OUTDATED",
                "the archive was written by an older version and does not name its catalogue entries; "
                "export the garden again",
            )
        if manifest.get("format") != ARCHIVE_FORMAT:
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED", f"unknown archive format (this installation reads {ARCHIVE_FORMAT})"
            )
        files = manifest.get("files")
        if not isinstance(files, dict):
            raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", "manifest.json lists no files")
        unlisted = sorted(set(infos) - set(files) - {MANIFEST_NAME})
        missing = sorted(set(files) - set(infos))
        if unlisted or missing:
            raise TenantArchiveError(
                "IMPORT_CHECKSUM_MISMATCH",
                "the archive's parts do not match its manifest",
                entries=[*(f"unlisted:{name}" for name in unlisted), *(f"missing:{name}" for name in missing)],
            )
        contents: dict[str, bytes] = {}
        streamed: dict[str, int] = {}
        ignored: dict[str, int] = {}
        readings: TenantArchiveReadings | None = None
        readings_refusal: TenantArchiveError | None = None
        mismatched: list[str] = []
        listed_files: dict[str, Any] = files
        for name, part in listed_files.items():
            entry: dict[str, Any] = part if isinstance(part, dict) else {}
            expected: Any = entry.get("sha256")
            if is_timeseries_part(name):
                # Streamed, never held (F-16): the checksum is compared like every part's, so a damaged
                # readings part refuses the archive before anything is written.
                if name == READINGS_NAME:
                    actual, readings, readings_refusal = _streamed_readings(archive, name)
                else:
                    actual, _length = _streamed_digest(archive, name)
                    stated_rows = entry.get("rows")
                    ignored[name] = stated_rows if isinstance(stated_rows, int) and stated_rows >= 0 else 0
                if expected is None or actual != expected:
                    mismatched.append(name)
                continue
            if not keep_objects and name[: len(OBJECTS_DIR)] == OBJECTS_DIR:
                actual, streamed[name] = _streamed_digest(archive, name)
                if expected is None or actual != expected:
                    mismatched.append(name)
                continue
            data = archive.read(name)
            if expected is None or hashlib.sha256(data).hexdigest() != expected:
                mismatched.append(name)
            contents[name] = data
        if mismatched:
            raise TenantArchiveError(
                "IMPORT_CHECKSUM_MISMATCH", "a part of the archive does not match its checksum", entries=mismatched
            )
        if readings_refusal is not None:
            raise readings_refusal
    archived = _assemble(
        manifest,
        contents,
        limits,
        verified=_signature_valid(manifest, signing_key),
        ignored=ignored,
        streamed=streamed,
    )
    archived.readings = readings
    return archived


def _signature_valid(manifest: dict[str, Any], signing_key: bytes | None) -> bool:
    signature = manifest.get("signature")
    if not signing_key or not isinstance(signature, dict):
        return False
    value = signature.get("value")
    if signature.get("alg") != "HMAC-SHA256" or not isinstance(value, str):
        return False
    return hmac.compare_digest(value, manifest_signature(manifest, signing_key))


def _assemble(
    manifest: dict[str, Any],
    contents: dict[str, bytes],
    limits: _ReadLimits,
    *,
    verified: bool,
    ignored: dict[str, int] | None = None,
    streamed: dict[str, int] | None = None,
) -> TenantArchive:
    """The parsed archive; *streamed* names the ``objects/`` parts read without their bytes, with their length."""
    if TENANT_NAME not in contents:
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", "the archive has no tenant.json")
    tenant = _loads(contents[TENANT_NAME], TENANT_NAME)
    source_tenant_key = manifest.get("source_tenant_key")
    if not isinstance(tenant, dict) or not isinstance(source_tenant_key, str) or not source_tenant_key:
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", "the archive names no source tenant")
    collections: dict[str, list[dict[str, Any]]] = {}
    edges: dict[str, list[dict[str, Any]]] = {}
    objects: dict[str, bytes] = {}
    object_sizes: dict[str, int] = {}
    members: list[TenantArchiveMember] = []
    catalogue: list[ArchivedCatalogueEntry] = []
    rows_left = limits.rows
    budget = _NodeBudget(MAX_JSON_NODES)

    def parsed_rows(data: bytes, part: str) -> list[dict[str, Any]]:
        nonlocal rows_left
        rows = _parse_lines(data, part, min(limits.rows_per_part, rows_left), budget)
        rows_left -= len(rows)
        return rows

    for name, data in contents.items():
        if name in (TENANT_NAME,):
            continue
        if name == MEMBERS_NAME:
            try:
                members = [TenantArchiveMember(**row) for row in parsed_rows(data, name)]
            except PydanticValidationError as exc:
                raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", "members.jsonl has the wrong shape") from exc
        elif name == CATALOGUE_NAME:
            catalogue = _catalogue_entries(parsed_rows(data, name))
        elif name.startswith(COLLECTIONS_DIR) and name.endswith(".jsonl"):
            collection = name[len(COLLECTIONS_DIR) : -len(".jsonl")]
            _require_name(collection, name)
            collections[collection] = parsed_rows(data, name)
        elif name.startswith(EDGES_DIR) and name.endswith(".jsonl"):
            collection = name[len(EDGES_DIR) : -len(".jsonl")]
            _require_name(collection, name)
            edges[collection] = parsed_rows(data, name)
        elif name.startswith(OBJECTS_DIR):
            path = _object_path(name)
            objects[path] = data
            object_sizes[path] = len(data)
        else:
            raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"unknown archive part: {name}")
    for name, length in (streamed or {}).items():
        object_sizes[_object_path(name)] = length
    return TenantArchive(
        format=ARCHIVE_FORMAT,
        source_tenant_key=source_tenant_key,
        source_migration=migration if isinstance(migration := manifest.get("source_migration"), str) else None,
        tenant=tenant,
        collections=collections,
        edges=edges,
        members=members,
        catalogue=catalogue,
        objects=objects,
        object_sizes=object_sizes,
        verified=verified,
        ignored_parts=ignored or {},
    )


def _catalogue_entries(rows: list[dict[str, Any]]) -> list[ArchivedCatalogueEntry]:
    """The lines of ``catalogue.jsonl``: a known catalogue, the declared fields of its name, each row once."""
    if len(rows) > MAX_CATALOGUE_ENTRIES:
        raise TenantArchiveError(
            "IMPORT_FORMAT_UNSUPPORTED", f"{CATALOGUE_NAME}: more than {MAX_CATALOGUE_ENTRIES} entries"
        )
    entries: list[ArchivedCatalogueEntry] = []
    seen: set[tuple[str, str]] = set()
    for number, row in enumerate(rows, start=1):
        try:
            entry = ArchivedCatalogueEntry(**row)
        except (PydanticValidationError, TypeError) as exc:
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED", f"{CATALOGUE_NAME}: line {number} has the wrong shape"
            ) from exc
        known = entry.collection in CATALOGUE_KEYS
        if not known or (entry.name is not None and name_parts(entry.collection, entry.name) is None):
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED", f"{CATALOGUE_NAME}: line {number} names no catalogue row known here"
            )
        if (entry.collection, entry.key) in seen:
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED", f"{CATALOGUE_NAME}: line {number} names a row a second time"
            )
        seen.add((entry.collection, entry.key))
        entries.append(entry)
    return entries


def _object_path(name: str) -> str:
    """The storage path of an ``objects/`` part — refused when it is no path this installation stores."""
    path = name[len(OBJECTS_DIR) :]
    # An empty segment or ``.`` names the file of another spelling, past every check of the path (F-41).
    if not _OBJECT_PATH.fullmatch(path) or {"", ".", ".."} & set(path.split("/")):
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"object path not allowed: {name}")
    return path


def is_timeseries_part(name: str) -> bool:
    """Whether the part is an optional ``timeseries/…`` part: streamed, outside the document bounds.

    Module docstring, "Optional parts".
    """
    return name[: len(TIMESERIES_DIR)] == TIMESERIES_DIR


# ── the readings part (F-16) ─────────────────────────────────────────

#: The text columns of :data:`READINGS_COLUMNS`: a writer may have prefixed them with ``'`` (:func:`csv_text`).
_READINGS_TEXT = frozenset({"sensor_key", "sensor_type", "unit", "source", "metadata"})
_READINGS_FLOATS = ("value", "quality_score", "raw_value", "avg_value", "min_value", "max_value")
#: The widths of ``sensor_readings`` (TimescaleDB migration 001): a longer value would fail the insert half-way
#: through the import, so it refuses the archive in the check instead.
_RAW_TEXT_WIDTH = {"sensor_key": 64, "sensor_type": 50, "unit": 20, "source": 50}
_AGGREGATE_VALUES = ("avg_value", "min_value", "max_value", "sample_count")
#: The largest ``sample_count`` an hourly bucket can hold (``bigint``, measured on TimescaleDB 2.32).
_MAX_SAMPLE_COUNT = 2**63 - 1
#: The width of an archived bucket per series (``time_bucket`` of migration 002) and its name in a refusal.
_BUCKET_WIDTH = {"hourly": timedelta(hours=1), "daily": timedelta(days=1)}
_BUCKET_UNIT = {"hourly": "hour", "daily": "day"}


class _Digesting(io.RawIOBase):
    """A raw stream over *inner* that hashes every byte read through it (the checksum of a streamed part)."""

    def __init__(self, inner: IO[bytes]) -> None:
        super().__init__()
        self._inner = inner
        self.digest = hashlib.sha256()

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        data = self._inner.read(len(buffer))
        size = len(data)
        buffer[:size] = data
        self.digest.update(data)
        return size


def _streamed_readings(
    archive: zipfile.ZipFile, name: str
) -> tuple[str, TenantArchiveReadings | None, TenantArchiveError | None]:
    """``(sha256 hex, survey, refusal)`` of the readings part, decompressed, hashed and parsed in one pass.

    A part that does not parse is still hashed to its end: a damaged part is a checksum mismatch first, and a
    malformed but intact one a format refusal (the caller raises the refusal only when the checksum matched).
    """
    with archive.open(name) as handle:
        raw = _Digesting(handle)
        text = io.TextIOWrapper(io.BufferedReader(raw, _STREAM_CHUNK), encoding="utf-8", newline="")
        survey: TenantArchiveReadings | None = None
        refusal: TenantArchiveError | None = None
        try:
            survey = _survey_readings(text, name)
        except TenantArchiveError as exc:
            refusal = exc
        while raw.read(_STREAM_CHUNK):
            pass
        return raw.digest.hexdigest(), survey, refusal


def _survey_readings(text: Iterable[str], part: str) -> TenantArchiveReadings:
    survey = TenantArchiveReadings(part=part)
    for reading in parse_readings_csv(text, part):
        if reading.series == "raw":
            survey.raw_rows += 1
            if survey.first_raw is None or reading.time < survey.first_raw:
                survey.first_raw = reading.time
        elif reading.series == "hourly":
            survey.hourly_rows += 1
            if survey.first_hourly is None or reading.time < survey.first_hourly:
                survey.first_hourly = reading.time
        else:
            survey.daily_rows += 1
    return survey


def parse_readings_csv(text: Iterable[str], part: str = READINGS_NAME) -> Iterator[ArchivedReading]:
    """The rows of a readings part as :class:`ArchivedReading` — the reading side of :func:`readings_csv_rows`.

    The header must be :data:`READINGS_COLUMNS`; each row is checked as the import will write it: an instant with
    its offset, a known series, a finite shape per series (a raw row has a ``value``, a ``quality_score`` in
    ``[0, 1]`` and text within the columns of ``sensor_readings``; an hourly or daily row its four values),
    ``metadata`` a JSON object no deeper than :data:`MAX_JSON_DEPTH`. One leading ``'`` before a formula character
    is stripped from a text cell (:func:`csv_text`). Anything else raises :class:`TenantArchiveError`
    (``IMPORT_FORMAT_UNSUPPORTED``) naming the row, never its content.
    """
    for reading, _chars in _sized_readings(text, part):
        yield reading


def _sized_readings(text: Iterable[str], part: str) -> Iterator[tuple[ArchivedReading, int]]:
    """:func:`parse_readings_csv` with each row's size in characters (its cells) — what a page holds."""
    reader = csv.reader(text)
    try:
        header = next(reader, None)
        if header is None or tuple(header) != READINGS_COLUMNS:
            raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"{part}: the columns are not the readings columns")
        for row, cells in enumerate(reader, start=1):
            if not cells:
                continue
            if len(cells) != len(READINGS_COLUMNS):
                raise TenantArchiveError(
                    "IMPORT_FORMAT_UNSUPPORTED", f"{part}: row {row} has the wrong number of cells"
                )
            reading = _reading_row(dict(zip(READINGS_COLUMNS, cells, strict=True)), part, row)
            yield reading, sum(len(cell) for cell in cells)
    except (csv.Error, UnicodeDecodeError) as exc:
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"{part}: not a readable CSV file") from exc


def _reading_row(cells: dict[str, str], part: str, row: int) -> ArchivedReading:
    def refuse(reason: str) -> TenantArchiveError:
        return TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"{part}: row {row}: {reason}")

    values: dict[str, Any] = {}
    for column, cell in cells.items():
        if column in _READINGS_TEXT and cell[:1] == "'" and cell[1:].startswith(FORMULA_PREFIXES):
            cell = cell[1:]
        values[column] = cell if cell != "" else None
    try:
        instant = datetime.fromisoformat(values["time"] or "")
        for column in _READINGS_FLOATS:
            if values[column] is not None:
                values[column] = float(values[column])
        if values["sample_count"] is not None:
            values["sample_count"] = int(values["sample_count"])
    except ValueError as exc:
        raise refuse("a time or number cell does not parse") from exc
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise refuse("the time carries no offset")
    values["time"] = instant
    # ``sensor_type`` is NOT NULL in ``sensor_readings`` but may be empty there; the export writes it as an empty
    # cell, which must read back as the stored value (a stored row never fails its garden's export, F-16 review).
    if values["sensor_type"] is None:
        values["sensor_type"] = ""
    if values["metadata"] is not None:
        cell = str(values["metadata"])
        # Bounded before it is parsed: the ingest refuses longer metadata (``reading_metadata_problem``).
        if len(cell) > READING_METADATA_MAX_CHARS:
            raise refuse(f"the metadata is longer than {READING_METADATA_MAX_CHARS} characters")
        metadata = _loads(cell.encode("utf-8"), f"{part}: row {row}: metadata")
        if not isinstance(metadata, dict):
            raise refuse("the metadata is not an object")
        values["metadata"] = metadata
    try:
        reading = ArchivedReading.model_validate(values)
    except PydanticValidationError as exc:
        raise refuse("the row does not have the shape of a reading") from exc
    if reading.series == "raw":
        if reading.value is None or not reading.sensor_key:
            raise refuse("a raw reading needs a value and a sensor")
        if reading.quality_score is not None and not 0.0 <= reading.quality_score <= 1.0:
            raise refuse("the quality score lies outside 0 to 1")
        for column, width in _RAW_TEXT_WIDTH.items():
            if len(getattr(reading, column) or "") > width:
                raise refuse(f"{column} is longer than {width} characters")
    else:
        if any(getattr(reading, column) is None for column in _AGGREGATE_VALUES):
            raise refuse("an hourly or daily value needs avg, min, max and sample count")
        # F-34: the import writes the bucket as it stands — a count the aggregates can hold, a type their column takes.
        if not 1 <= (reading.sample_count or 0) <= _MAX_SAMPLE_COUNT:
            raise refuse("the sample count of an hourly or daily value lies outside 1 to 2^63-1")
        if len(reading.sensor_type) > _RAW_TEXT_WIDTH["sensor_type"]:
            raise refuse(f"sensor_type is longer than {_RAW_TEXT_WIDTH['sensor_type']} characters")
        # The aggregates bucket by whole UTC hours and days (``time_bucket``, migration 002), so every exported bucket
        # starts on one. A bucket that does not would be written beside the real one, unseen by the duplicate check.
        if reading.time != floor_utc(reading.time, _BUCKET_WIDTH[reading.series]):
            raise refuse(f"the {reading.series} bucket does not start on a whole UTC {_BUCKET_UNIT[reading.series]}")
    return reading


def iter_archive_readings(
    source: IO[bytes], *, page_size: int, page_bytes: int | None = None
) -> Generator[list[ArchivedReading]]:
    """The readings part of an archive, parsed, a page at a time, streamed from *source* (F-16).

    A page ends at *page_size* rows or once its rows' cells reach *page_bytes* characters, whichever comes first
    (a row of a large metadata cell counts by its size, not as one). *source* is the archive the reader already
    verified (its checksum, every row's shape); the import streams it a second time to write it, so no reading is
    held beyond one page. An archive without the part yields nothing.
    """
    if page_size < 1 or (page_bytes is not None and page_bytes < 1):
        msg = "page_size and page_bytes must be positive"
        raise ValueError(msg)
    source.seek(0)
    with _as_refusal(), zipfile.ZipFile(source) as archive:
        if READINGS_NAME not in archive.namelist():
            return
        with archive.open(READINGS_NAME) as handle:
            text = io.TextIOWrapper(handle, encoding="utf-8", newline="")
            page: list[ArchivedReading] = []
            held = 0
            for reading, chars in _sized_readings(text, READINGS_NAME):
                page.append(reading)
                held += chars
                if len(page) == page_size or (page_bytes is not None and held >= page_bytes):
                    yield page
                    page = []
                    held = 0
            if page:
                yield page


def _require_name(collection: str, part: str) -> None:
    if not _COLLECTION_NAME.match(collection):
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"collection name not allowed: {part}")


def is_tombstone_or_pseudonym(value: str) -> bool:
    """Whether an account value is no live account key (the pseudonym or an erasure tombstone)."""
    return value == ANONYMIZED_ACCOUNT or is_tombstone(value)
