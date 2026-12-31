"""A field that names a phase by its **name** is decided for the removal of duplicated catalogue rows (F-60, #3460).

Removing a duplicated growth phase or lifecycle can take away the last phase of a name. A key is found by the declared
references (``TenantExportEngine.references_of``), a name is not: a garden's row would keep pointing at nothing. The own
phase targets were covered by hand (F-55), the control profiles and the watering days of a cultivar were not.

The scan reads every model under ``app/domain/models`` and takes each field with ``phase`` in its name that can hold
text, except keys. Each one is decided in :data:`DECIDED`. A field marked :data:`_HELD` must also be in the query that
refuses the removal.

What it does not see: a phase name in a field that is not called so, in a free-form dictionary, or on an edge
(``has_phase_sequence.entry_overrides``), and whether a written reason is still true.
"""

from __future__ import annotations

import importlib
import pkgutil
import re
from collections.abc import Iterable
from typing import Any, get_args

from pydantic import BaseModel

import app.domain.models as models
from app.data_access.arango.catalogue_duplicate_repository import _ROWS_WITHOUT_PHASE

_HELD = "held: the removal is refused while a garden's row names the phase"
_NO_SPECIES = "a general phase name, matched against the phases of any species; no species' phase is meant"
_SHARED = "a row of the shared catalogue, not of a garden"
_PAST = "a copy of the name for display or history; nothing is looked up by it"
_VIEW = "computed for an answer, not stored"
_OTHER = "not a growth phase"
_OWN_SPECIES = "phases of the row's own species; a garden's species has no shared lifecycle"
#: The reader compares it with the phase a plant enters. Not covered by F-60, see its consistency notes.
_OPEN = "open: a dormant task of a phase that goes is not woken by a phase change any more"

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
    "run_phase_undo.LastRunPhaseUndo.undone_phase_name": _VIEW,
    "run_phase_undo.RunPhaseUndoOutcome.restored_phase_name": _VIEW,
    "run_phase_undo.RunPhaseUndoOutcome.undone_phase_name": _VIEW,
    "run_phase_undo.RunPhaseUndoStatus.restores_phase_name": _VIEW,
    "run_phase_undo.RunPhaseUndoStatus.undoes_phase_name": _VIEW,
    "season_state.SeasonState.phase": _OTHER,
    "species.Cultivar.phase_watering_overrides": _HELD,
    "species.Species.premature_bolting_from_phases": _OWN_SPECIES,
    "survival_stats.PhaseLossCount.phase_name": _VIEW,
    "task.Task.trigger_phase": _OPEN,
    "task.Task.trigger_phase_override": _OPEN,
    "task.TaskTemplate.phase_display_name": _PAST,
    "task.TaskTemplate.phase_stress_tolerance": _OTHER,
    "task.TaskTemplate.trigger_phase": _OPEN,
    "task.WorkflowPhase.trigger_phase": _OPEN,
    "tenant_export.TenantImportRequest.phase": _OTHER,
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
        f"names a phase by its name: {sorted(found - DECIDED.keys())}. If a garden's row means a phase of a species, "
        "add it to _ROWS_WITHOUT_PHASE (catalogue_duplicate_repository.py) and mark it held; otherwise say why not."
    )
    assert not (DECIDED.keys() - found), f"decided but gone, remove: {sorted(DECIDED.keys() - found)}"


def test_a_held_field_is_in_the_query() -> None:
    held = {name.rsplit(".", 1)[1] for name, reason in DECIDED.items() if reason == _HELD}
    collections = ("garden_phase_targets", "phase_control_profiles", "cultivars")

    assert held == {"phase_name", "phase_watering_overrides"}
    for word in (*held, *collections):
        assert re.search(rf"\b{word}\b", _ROWS_WITHOUT_PHASE), word
    assert len([name for name, reason in DECIDED.items() if reason == _HELD]) == len(collections)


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
