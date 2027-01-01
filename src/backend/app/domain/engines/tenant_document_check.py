"""The document check of a tenant import: every row of the archive against the data model (REQ-056 §12.4, F-32).

Pure logic, no I/O. The import checks ownership and references of every row
(:meth:`~app.domain.engines.tenant_import_engine.TenantImportEngine.validate_documents`);
this module adds whether the *content* of a row is one the application can read. A
hand-edited or damaged archive could otherwise write a value the application does not
know — a failure cause or a soil hazard outside its list — and the import would report
success while opening that plant or bed fails later.

**Which model checks which collection** is declared here, at run time, and held
against the derivation of the #1708 guard (repository bindings plus the hand
declarations of ``scripts/arango_repository_bindings.py``) by
``tests/unit/guards/test_tenant_export_covers_the_inventory.py``: every collection
an archive can carry is either in :data:`DOCUMENT_MODELS` or in
:data:`UNCHECKED_COLLECTIONS` with the reason, and a model bound to a collection
that does not describe its whole document is in :data:`UNCHECKED_MODELS` with the
reason. A new exported collection without that decision fails the guard.

**Every** model of :data:`DOCUMENT_MODELS` must accept a row (decision of the
F-32 planning): each read path of the collection uses one of them, so a row one of
them refuses is a row a later read refuses.

The check validates **the row as the import writes it** — the archive's row after
the key mapping (new keys, rewritten references, a dangling internal reference
cleared, the redacted fields removed, the new tenant's key, an attachment's facts
taken from its object), never the bare archive row: a reference the rewrite clears
can make a valid-looking row unreadable (a ``feeding_events`` row whose
``plant_key`` names no plant of the archive is written with ``plant_key: null``).
The caller passes that rewrite (:func:`archive_findings` ``written``); the result of
the validation is thrown away, the import writes the rewritten row, never a model's
dump. Models ignoring unknown fields let an additional field pass; the check refuses
invalid values of known fields, missing required fields and wrong types. A validator
that fails with anything but a validation error refuses the whole row.

A finding names ``<collection>/<key>: <field path>`` by the archive's key — never the
refused value, neither here nor in a message, a log line or the audit. Pydantic's
error carries the input (``input``, and a validator's message may quote it); only its
``loc`` is read, and a ``loc`` segment that is not a field name of the model (a key
of a ``dict`` field, an unknown field a strict model forbids — both the archive's
text) is shown as ``[key]`` or left out.

**Edges are not checked** against a model: there are none for them. They stay under
the rules for importable edges and their ends (REQ-056 §8.4 step 2).

``tenant.json`` — what the new tenant is founded from — is checked here as well:
name, short name (slug), description and settings must be present (the description
may be absent: the export leaves out a description the tenant does not have) and of
the type the founding takes. The import no longer replaces a missing or wrong value
with a default.
"""

from __future__ import annotations

import copy
import typing
from collections.abc import Callable, Iterator, Mapping
from functools import cache
from typing import Any

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.domain.engines.tenant_engine import TenantEngine
from app.domain.models.activity import Activity
from app.domain.models.actuator import (
    Actuator,
    ControlEvent,
    ControlRule,
    ControlSchedule,
    EmergencyStop,
    ManualOverride,
    PhaseControlProfile,
)
from app.domain.models.aquaponik import AquaponicSystem, FishFeedingEvent, FishStock, SupplementationEvent, WaterTest
from app.domain.models.attachment import Attachment
from app.domain.models.bed_template import BedTemplate
from app.domain.models.care_event import CareEvent
from app.domain.models.care_reminder import CareConfirmation, CareProfile
from app.domain.models.feeding_event import FeedingEvent
from app.domain.models.fertilizer import Fertilizer, FertilizerStock
from app.domain.models.garden_object import GardenObject
from app.domain.models.garden_phase_targets import GardenPhaseTargets
from app.domain.models.ha_publish_setting import HaPublishSetting
from app.domain.models.harvest import HarvestBatch, HarvestIndicator, HarvestObservation, QualityAssessment, YieldMetric
from app.domain.models.identification import IdentificationRequest
from app.domain.models.inventree import Equipment
from app.domain.models.ipm import Inspection, TreatmentApplication
from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.models.irrigation_zone import IrrigationZone
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.nutrient_plan import NutrientPlan, NutrientPlanPhaseEntry
from app.domain.models.overwintering_profile import OverwinteringProfile
from app.domain.models.pest_detection import PestDetection
from app.domain.models.pest_image import PestImageContribution
from app.domain.models.phase import NutrientProfile, PhaseHistory, PhaseTransitionRule, RequirementProfile
from app.domain.models.plant_diagnosis_request import PlantDiagnosisRequest
from app.domain.models.plant_diary_entry import PlantDiaryEntry
from app.domain.models.plant_identity import PlantIdentity
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.planting_run import PlantingRun, PlantingRunEntry
from app.domain.models.post_harvest import (
    BurpingEvent,
    DryingProgress,
    MoldAlert,
    PostHarvestBatch,
    StorageObservation,
)
from app.domain.models.propagation import PhenotypeNote, PropagationBatch, PropagationEvent, RootingProtocol
from app.domain.models.season_state import SeasonState
from app.domain.models.sensor import Sensor
from app.domain.models.site import Location, Site, SitePlan, Slot
from app.domain.models.species import Cultivar, Species
from app.domain.models.substrate import Substrate, SubstrateBatch
from app.domain.models.succession_plan import SuccessionPlan
from app.domain.models.tank import MaintenanceLog, MaintenanceSchedule, Tank, TankFillEvent, TankState
from app.domain.models.task import (
    Task,
    TaskAuditEntry,
    TaskComment,
    TaskTemplate,
    WorkflowExecution,
    WorkflowPhase,
    WorkflowTemplate,
)
from app.domain.models.tenant import TenantSettings
from app.domain.models.tenant_export import MAX_FAILURE_ENTRIES
from app.domain.models.watering_event import WateringEvent
from app.domain.models.watering_log import WateringLog
from app.domain.models.weather import ClimateNormal, WeatherForecast, WeatherSourceConfig

#: The failure code of a row or a ``tenant.json`` value the data model does not accept.
DOCUMENT_INVALID = "IMPORT_DOCUMENT_INVALID"

#: The refusal's message: a constant, so no refused value can reach a record, a log line or the audit through it.
DOCUMENT_INVALID_MESSAGE = "records of the archive do not match this installation's data model"

#: The name ``tenant.json`` findings carry in place of ``<collection>/<key>``.
TENANT_PART = "tenant.json"

#: The field path of a finding about the whole row (a model validator without a field).
WHOLE_DOCUMENT = "(document)"

#: Settings an import never carries over: the new tenant starts ``undeclared`` (spec/privacy/09 §4, DEC-30).
#: They are dropped before the founding, so the check does not hold them against the model either.
SETTINGS_NOT_IMPORTED = frozenset({"record_keeping", "organization_kind"})

#: Collection → every model a row of it must satisfy (the models its read paths wrap a row in).
DOCUMENT_MODELS: Mapping[str, tuple[type[BaseModel], ...]] = {
    "activities": (Activity,),
    "actuators": (Actuator,),
    "aquaponic_systems": (AquaponicSystem,),
    "attachments": (Attachment,),
    "bed_templates": (BedTemplate,),
    "burping_events": (BurpingEvent,),
    "care_confirmations": (CareConfirmation,),
    "care_events": (CareEvent,),
    "care_profiles": (CareProfile,),
    "climate_normals": (ClimateNormal,),
    "control_events": (ControlEvent,),
    "control_rules": (ControlRule,),
    "control_schedules": (ControlSchedule,),
    "cultivars": (Cultivar,),
    "drying_progress": (DryingProgress,),
    "emergency_stops": (EmergencyStop,),
    "equipment": (Equipment,),
    "feeding_events": (FeedingEvent,),
    "fertilizer_stocks": (FertilizerStock,),
    "fertilizers": (Fertilizer,),
    "fish_feeding_events": (FishFeedingEvent,),
    "fish_stocks": (FishStock,),
    "garden_objects": (GardenObject,),
    "growth_phases": (GrowthPhase,),
    "ha_publish_settings": (HaPublishSetting,),
    "garden_phase_targets": (GardenPhaseTargets,),
    "harvest_batches": (HarvestBatch,),
    "harvest_indicators": (HarvestIndicator,),
    "harvest_observations": (HarvestObservation,),
    "identification_requests": (IdentificationRequest,),
    "inspections": (Inspection,),
    "irrigation_demands": (IrrigationDemand,),
    "irrigation_zones": (IrrigationZone,),
    "lifecycle_configs": (LifecycleConfig,),
    "locations": (Location,),
    "maintenance_logs": (MaintenanceLog,),
    "maintenance_schedules": (MaintenanceSchedule,),
    "manual_overrides": (ManualOverride,),
    "mold_alerts": (MoldAlert,),
    "nutrient_plan_phase_entries": (NutrientPlanPhaseEntry,),
    "nutrient_plans": (NutrientPlan,),
    "nutrient_profiles": (NutrientProfile,),
    "overwintering_profiles": (OverwinteringProfile,),
    "pest_detections": (PestDetection,),
    "pest_image_contributions": (PestImageContribution,),
    "phase_control_profiles": (PhaseControlProfile,),
    "phase_histories": (PhaseHistory,),
    "phase_transition_rules": (PhaseTransitionRule,),
    "phenotype_notes": (PhenotypeNote,),
    "plant_diagnosis_requests": (PlantDiagnosisRequest,),
    "plant_diary_entries": (PlantDiaryEntry,),
    "plant_identities": (PlantIdentity,),
    "plant_instances": (PlantInstance,),
    "planting_run_entries": (PlantingRunEntry,),
    "planting_runs": (PlantingRun,),
    "post_harvest_batches": (PostHarvestBatch,),
    "propagation_batches": (PropagationBatch,),
    "propagation_events": (PropagationEvent,),
    "quality_assessments": (QualityAssessment,),
    "requirement_profiles": (RequirementProfile,),
    "rooting_protocols": (RootingProtocol,),
    "season_states": (SeasonState,),
    "sensors": (Sensor,),
    "sites": (Site,),
    "slots": (Slot,),
    "species": (Species,),
    "storage_observations": (StorageObservation,),
    "substrate_batches": (SubstrateBatch,),
    "substrates": (Substrate,),
    "succession_plans": (SuccessionPlan,),
    "supplementation_events": (SupplementationEvent,),
    "tank_fill_events": (TankFillEvent,),
    "tank_states": (TankState,),
    "tanks": (Tank,),
    "task_audit_entries": (TaskAuditEntry,),
    "task_comments": (TaskComment,),
    "task_templates": (TaskTemplate,),
    "tasks": (Task,),
    "treatment_applications": (TreatmentApplication,),
    "water_tests": (WaterTest,),
    "watering_events": (WateringEvent,),
    "watering_logs": (WateringLog,),
    "weather_forecasts": (WeatherForecast,),
    "weather_source_configs": (WeatherSourceConfig,),
    "workflow_executions": (WorkflowExecution,),
    "workflow_phases": (WorkflowPhase,),
    "workflow_templates": (WorkflowTemplate,),
    "yield_metrics": (YieldMetric,),
}

#: Exported document collections no model checks, with the reason. Their rows are imported as before.
#: Empty since review SCR-003 of F-32: ``diagnosis_requests`` (no code path writes or reads it) is no longer exported
#: at all (``TenantExportEngine.EXCLUDED``), so a forged archive cannot fill it.
UNCHECKED_COLLECTIONS: Mapping[str, str] = {}

#: Models bound to a collection that do not describe its whole row, per collection, with the reason.
UNCHECKED_MODELS: Mapping[str, Mapping[type[BaseModel], str]] = {
    "sites": {
        SitePlan: (
            "describes the embedded ``plan`` field of a site (REQ-053 WP 1.7), not the site document; "
            "Site checks it through its ``plan`` field"
        ),
    },
}

#: Rows checked between two heartbeats of the run (the stale sweep ends a run whose heartbeat stopped).
BEAT_EVERY_ROWS = 1000


#: How a ``loc`` segment shows that is no field name of the model: a key of a ``dict`` field is archive text.
DICT_KEY = "[key]"


def _inner_models(annotation: object) -> list[type[BaseModel]]:
    """The models inside an annotation (lists, dicts, unions, ``Annotated``)."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    return [model for arg in typing.get_args(annotation) for model in _inner_models(arg)]


@cache
def field_names(model: type[BaseModel]) -> frozenset[str]:
    """Every field name and alias of *model* and of the models nested in it."""
    names: set[str] = set()
    pending: list[type[BaseModel]] = [model]
    seen: set[type[BaseModel]] = set()
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        for name, field in current.model_fields.items():
            names.add(name)
            if field.alias:
                names.add(field.alias)
            if field.validation_alias and isinstance(field.validation_alias, str):
                names.add(field.validation_alias)
            pending.extend(_inner_models(field.annotation))
    return frozenset(names)


def field_path(loc: tuple[int | str, ...], known: frozenset[str] | None = None, *, forbidden: bool = False) -> str:
    """A pydantic error location as a field path: ``soil_hazards[0].hazard``; the whole row without one.

    With *known*, a string segment that is none of those field names is shown as :data:`DICT_KEY` (a ``dict``
    key is the archive's text, review SCR-002). *forbidden* (an ``extra_forbidden`` error) leaves out the last
    segment — the unknown field's name is the archive's text too — and names the object that forbids it.
    """
    segments = loc[:-1] if forbidden else loc
    path = ""
    for segment in segments:
        if isinstance(segment, int):
            path += f"[{segment}]"
        elif known is not None and segment not in known:
            path += DICT_KEY
        else:
            path += f".{segment}" if path else str(segment)
    return path or WHOLE_DOCUMENT


def _refused_paths(model: type[BaseModel], document: Mapping[str, Any], budget: int = MAX_FAILURE_ENTRIES) -> list[str]:
    """At most *budget* field paths *model* refuses in *document* (empty when it accepts it). Never the value.

    *document* is the caller's copy (a validator may change what it is given). Any other exception a validator
    raises refuses the whole row - its text is never kept (review SCR-004).
    """
    try:
        model.model_validate(document)
    except PydanticValidationError as exc:
        # ``loc`` only: ``input`` is the refused value, ``msg`` and ``ctx`` may quote it.
        errors = exc.errors(include_url=False, include_context=False, include_input=False)[: max(budget, 1)]
        known = field_names(model)
        return [
            field_path(tuple(error["loc"]), known, forbidden=error["type"] == "extra_forbidden") for error in errors
        ]
    except Exception:  # noqa: BLE001 - a broken validator refuses the row; the text could quote the value
        return [WHOLE_DOCUMENT]
    return []


def document_findings(
    collection: str,
    document: Mapping[str, Any],
    models: Mapping[str, tuple[type[BaseModel], ...]] | None = None,
    budget: int = MAX_FAILURE_ENTRIES,
) -> list[str]:
    """Every field path one of *collection*'s models refuses in *document*, sorted, each once, at most *budget*.

    *document* is validated as given by the first model; every further model gets its own copy.
    """
    declared = DOCUMENT_MODELS if models is None else models
    paths: set[str] = set()
    for index, model in enumerate(declared.get(collection, ())):
        shown = document if index == 0 else copy.deepcopy(dict(document))
        paths.update(_refused_paths(model, shown, budget))
    return sorted(paths)[: max(budget, 0)]


def tenant_findings(tenant: Mapping[str, Any]) -> list[str]:
    """The ``tenant.json`` fields the founding of the new tenant would refuse or have to replace (acceptance-6)."""
    paths: list[str] = []
    name = tenant.get("name")
    if not isinstance(name, str) or TenantEngine.validate_tenant_name(name):
        paths.append("name")
    slug = tenant.get("slug")
    if not isinstance(slug, str) or not slug.strip():
        paths.append("slug")
    description = tenant.get("description")
    if description is not None and not isinstance(description, str):
        paths.append("description")
    settings = tenant.get("settings")
    if not isinstance(settings, dict):
        paths.append("settings")
    else:
        kept = {key: value for key, value in settings.items() if key not in SETTINGS_NOT_IMPORTED}
        paths.extend(f"settings.{path}" for path in _refused_paths(TenantSettings, copy.deepcopy(kept)))
    return [f"{TENANT_PART}: {path}" for path in paths]


def archive_findings(
    tenant: Mapping[str, Any],
    collections: Mapping[str, list[dict[str, Any]]],
    *,
    written: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
    heartbeat: Callable[[], object] | None = None,
    models: Mapping[str, tuple[type[BaseModel], ...]] | None = None,
    limit: int = MAX_FAILURE_ENTRIES,
) -> list[str]:
    """``tenant.json`` findings, then ``<collection>/<key>: <field path>`` per refused field, at most *limit*.

    *written* turns an archive row into the row the import writes (a fresh object); without it a copy of the
    archive row is checked. Entries carry the archive's key. Stops reading once *limit* findings are listed
    (the archive is refused either way). *heartbeat* is called every :data:`BEAT_EVERY_ROWS` rows, so a long
    check keeps the run alive.
    """
    findings = tenant_findings(tenant)[:limit]
    for checked, (collection, document) in enumerate(_rows(collections), start=1):
        if len(findings) >= limit:
            break
        if heartbeat is not None and checked % BEAT_EVERY_ROWS == 0:
            heartbeat()
        key = document.get("_key")
        shape = written(collection, document) if written is not None else copy.deepcopy(document)
        budget = limit - len(findings)
        findings.extend(f"{collection}/{key}: {path}" for path in document_findings(collection, shape, models, budget))
    return findings[:limit]


def _rows(collections: Mapping[str, list[dict[str, Any]]]) -> Iterator[tuple[str, dict[str, Any]]]:
    for collection in sorted(collections):
        for document in collections[collection]:
            yield collection, document
