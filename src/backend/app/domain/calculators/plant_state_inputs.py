"""The one assembly of a plant's visual state from its stored facts (REQ-053 GP-FR-192, GP-UX-005/059/060).

``GET /locations/{key}/plant-states`` (:class:`~app.domain.services.plant_state_service.PlantStateService`) and the
plan's SVG/PDF (:class:`~app.domain.services.garden_plan_export_service.GardenPlanExportService`) both turn a
:class:`~app.domain.interfaces.plant_state_repository.PlantStateSource` into a
:class:`~app.domain.calculators.plant_state_calculator.PlantVisualState` here, so a plant has the same ring and the
same badge on the screen and on paper. Pure functions: no I/O, ``now`` is an argument. The frost input of a bed is
the service's (:func:`app.domain.services.plant_state_inputs.frost_risk_of`) and arrives here as a flag.
"""

from __future__ import annotations

from datetime import datetime

from app.domain.calculators.plant_state_calculator import PhaseFacts, PlantFacts, PlantVisualState, compute
from app.domain.interfaces.plant_state_repository import PlantStateSource


def phase_facts(row: PlantStateSource) -> PhaseFacts | None:
    """The phase the calculator reads; a phase without a recorded start counts from the planting day."""
    if not row.phase_key:
        return None
    return PhaseFacts(
        key=row.phase_key,
        started_on=row.phase_started_on or row.planted_on,
        typical_days=row.phase_typical_days,
        allows_harvest=row.phase_allows_harvest,
        harvest_from_day=row.phase_harvest_from_day,
        is_terminal=row.phase_is_terminal,
    )


def sown_visual_state(now: datetime) -> PlantVisualState:
    """The visual state of a sown slot (§11.3 "gesät"): lifecycle ``sown``, no phase, no reason that needs attention.

    A sown slot has no plant yet, so the plant reasons (tasks, findings, frost, harvest) do not apply to it."""
    return compute(PlantFacts(kind="sown"), None, (), open_findings=0, frost_risk=False, harvest_batches=0, now=now)


def stand_visual_state(now: datetime) -> PlantVisualState:
    """The visual state of a zone stand (§11.3 "Zonen-Bestand", #2862): lifecycle ``active``, no phase, no reason.

    The thinned zone stands — it is live, not sown — but no plant document carries tasks, findings or a phase."""
    return compute(PlantFacts(), None, (), open_findings=0, frost_risk=False, harvest_batches=0, now=now)


def visual_state_of(row: PlantStateSource, *, frost_risk: bool, now: datetime) -> PlantVisualState:
    """The visual state of the standing plant ``row`` at ``now`` in a bed with the given frost input."""
    return compute(
        PlantFacts(),
        phase_facts(row),
        row.open_tasks,
        open_findings=row.open_finding_count,
        frost_risk=frost_risk,
        harvest_batches=row.harvest_batch_count,
        now=now,
    )


__all__ = ["phase_facts", "sown_visual_state", "stand_visual_state", "visual_state_of"]
