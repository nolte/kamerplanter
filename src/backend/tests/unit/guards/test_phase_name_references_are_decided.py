"""A field that names a phase by its **name** is decided for the removal of duplicated catalogue rows (F-60, #3460).

Removing a duplicated growth phase or lifecycle can take away the last phase of a name. A key is found by the declared
references (``TenantExportEngine.references_of``), a name is not: a row would keep pointing at nothing. The own phase
targets were covered by hand (F-55); control profiles, the watering days of a cultivar and dormant tasks were not.

The scan reads every model under ``app/domain/models`` and takes each field with ``phase`` in its name that can hold
text, except keys. Each one is decided in :data:`DECIDED`; one that is held is also in :data:`HELD_IN` and in the part
of the queries that reads its collection. Held are the rows of gardens, and shared cultivars: their watering days would
be lost the same way, in every garden.

Its limits:

* A phase name in a field that is not called so, in a free-form dictionary, in a raw row without a model, or on an edge
  (``has_phase_sequence.entry_overrides``) is not seen.
* Whether a written reason is (still) true is not checked, also not when a new reader of the field appears.
* The queries are searched for the names of the collection and the field, not run: whether they find the row, and only
  that one, is tested in ``tests/integration/test_catalogue_duplicates_admin.py``.
* It is about removing duplicated shared rows alone. A phase that a garden or the platform deletes or renames on another
  way is not covered.
"""

from __future__ import annotations

import importlib
import pkgutil
import re
from collections.abc import Iterable
from typing import Any, get_args
from unittest.mock import MagicMock

from pydantic import BaseModel

import app.domain.models as models
from app.data_access.arango.catalogue_duplicate_repository import _ROWS_NAMING_PHASE
from app.data_access.arango.species_repository import ArangoSpeciesRepository

_HELD = "held: the removal is refused while a row names the phase"
_NO_SPECIES = "a general phase name, matched against the phases of any species; no species' phase is meant"
_SHARED = "a row of the shared catalogue, not of a garden"
_PAST = "a copy of the name for display or history; nothing is looked up by it"
_VIEW = "computed for an answer, not stored"
_OTHER = "not a growth phase"
_OWN_SPECIES = "phases of the row's own species; a garden's species has no shared lifecycle"
_OPEN = (
    "open: a template or care plan of a phase that goes makes tasks that no phase change wakes; a plan names no species"
)

DECIDED: dict[str, str] = {
    "activity.Activity.forbidden_phases": _NO_SPECIES,
    "activity.Activity.restricted_sub_phases": _NO_SPECIES,
    "actuator.PhaseControlProfile.phase_name": _HELD,
    "diagnosis.SymptomCatalogEntry.applicable_phases": _SHARED,
    "garden_phase_targets.GardenPhaseTargets.phase_name": _HELD,
    "glossary_term.GlossaryTerm.applicable_phases": _SHARED,
    "nutrient_plan.NutrientPlanPhaseEntry.phase_name": _NO_SPECIES,
    "onboarding.PlantConfig.initial_phase": _NO_SPECIES,
    "phase.PhaseHistory.phase_name": _PAST,
    "plant_event.PhaseChangedPayload.to_phase_label": _PAST,
    "privacy.ErasureRuleOutcome.phase": _OTHER,
    "public_projection.PublicEventDetails.to_phase_label": _VIEW,
    "run_phase_undo.LastRunPhaseUndo.undone_phase_name": _VIEW,
    "run_phase_undo.RunPhaseUndoOutcome.restored_phase_name": _VIEW,
    "run_phase_undo.RunPhaseUndoOutcome.undone_phase_name": _VIEW,
    "run_phase_undo.RunPhaseUndoStatus.restores_phase_name": _VIEW,
    "run_phase_undo.RunPhaseUndoStatus.undoes_phase_name": _VIEW,
    "season_state.SeasonState.phase": _OTHER,
    "species.Cultivar.phase_watering_overrides": _HELD,
    "species.Species.premature_bolting_from_phases": _OWN_SPECIES,
    "survival_stats.PhaseLossCount.phase_name": _VIEW,
    "task.Task.trigger_phase": _HELD,
    "task.Task.trigger_phase_override": _HELD,
    "task.TaskTemplate.phase_display_name": _PAST,
    "task.TaskTemplate.phase_stress_tolerance": _OTHER,
    "task.TaskTemplate.trigger_phase": _OPEN,
    "task.WorkflowPhase.trigger_phase": _OPEN,
    "tenant_export.TenantImportRequest.phase": _OTHER,
}

#: Where the query looks for each held field.
HELD_IN: dict[str, str] = {
    "actuator.PhaseControlProfile.phase_name": "phase_control_profiles",
    "garden_phase_targets.GardenPhaseTargets.phase_name": "garden_phase_targets",
    "species.Cultivar.phase_watering_overrides": "cultivars",
    "task.Task.trigger_phase": "tasks",
    "task.Task.trigger_phase_override": "tasks",
}

_KEY = re.compile(r"_keys?$")


def _holds_text(annotation: Any) -> bool:
    if isinstance(annotation, str):  # a value of a ``Literal``
        return True
    if isinstance(annotation, type) and issubclass(annotation, str):
        return True
    # ``__value__``: the type behind a ``type X = ...`` alias.
    return any(_holds_text(part) for part in get_args(getattr(annotation, "__value__", annotation)))


def _names_a_phase(name: str, annotation: Any) -> bool:
    return "phase" in name and not _KEY.search(name) and _holds_text(annotation)


def _fields_of(classes: Iterable[type[BaseModel]]) -> set[str]:
    return {
        f"{cls.__module__.removeprefix(models.__name__ + '.')}.{cls.__name__}.{name}"
        for cls in classes
        for name, field in cls.model_fields.items()
        if _names_a_phase(name, field.annotation)
    }


def _model_classes() -> set[type[BaseModel]]:
    found: set[type[BaseModel]] = set()
    for info in pkgutil.walk_packages(models.__path__, f"{models.__name__}."):
        module = importlib.import_module(info.name)
        found |= {
            value
            for value in vars(module).values()
            if isinstance(value, type) and issubclass(value, BaseModel) and value.__module__ == info.name
        }
    return found


def test_every_field_that_names_a_phase_is_decided() -> None:
    found = _fields_of(_model_classes())

    assert not (found - DECIDED.keys()), (
        f"names a phase by its name: {sorted(found - DECIDED.keys())}. If the row means a phase of a species, "
        "add it to _ROWS_NAMING_PHASE (catalogue_duplicate_repository.py) and mark it held; otherwise say why not."
    )
    assert not (DECIDED.keys() - found), f"decided but gone, remove: {sorted(DECIDED.keys() - found)}"


def _cultivar_query() -> str:
    txn = MagicMock()
    txn.aql.execute.return_value = []
    ArangoSpeciesRepository.cultivars_watered_by_phase(txn, [])
    query: str = txn.aql.execute.call_args.args[0]
    return query


def test_a_held_field_is_in_the_query() -> None:
    assert HELD_IN.keys() == {name for name, reason in DECIDED.items() if reason == _HELD}
    queries = _ROWS_NAMING_PHASE + _cultivar_query()
    # Each loop of the queries by the collection it reads.
    loops = dict(re.findall(r"\bFOR \w+ IN (\w+)\b(.*?)(?=\bFOR \w+ IN\b|\Z)", queries, re.DOTALL))
    for name, collection in HELD_IN.items():
        assert re.search(rf"\.{name.rsplit('.', 1)[1]}\b", loops.get(collection, "")), name


def test_the_scan_sees_every_shape() -> None:
    class Sample(BaseModel):
        phase_name: str
        start_phase: str | None = None
        off_phases: list[str] = []
        days_by_phase: dict[str, int] | None = None
        phase_key: str = ""
        phase_keys: list[str] = []
        phase_order: int = 0

    seen = {field.rsplit(".", 1)[1] for field in _fields_of([Sample])}

    assert seen == {"phase_name", "start_phase", "off_phases", "days_by_phase"}
