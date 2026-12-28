"""REQ-003 §3 1a - a plant of an active planting run changes phase through its run.

The route, the payload and the run states are tested on a real database
(``tests/integration/test_premature_bolting_reach.py``). Here: what the guard asks, and which writers it leaves alone.
"""

from datetime import date
from unittest.mock import MagicMock

import pytest

from app.common.enums import TransitionTrigger
from app.common.exceptions import NotFoundError, RunOwnedPlantError
from app.domain.models.plant_instance import PlantInstance
from app.domain.services.phase_service import PhaseService


def _service(*statuses: str) -> tuple[PhaseService, MagicMock]:
    plants = MagicMock()
    plants.get_or_raise.return_value = PlantInstance(
        _key="plant-1", instance_id="P1", species_key="sp-1", planted_on=date(2026, 1, 1), tenant_key="t-own"
    )
    runs = MagicMock()
    refs = [{"key": f"run-{status}", "name": status, "status": status} for status in statuses]
    runs.get_run_refs_for_plants.return_value = {"plant-1": refs} if refs else {}
    service = PhaseService(MagicMock(), plants, run_repo=runs)
    engine = MagicMock()
    engine.execute_transition.return_value = plants.get_or_raise.return_value
    service._transition_engine = engine
    return service, engine


@pytest.mark.parametrize("statuses", [(), ("completed",), ("cancelled",), ("harvesting",), ("planned",)])
def test_without_an_active_run_the_plant_changes_phase(statuses: tuple[str, ...]) -> None:
    """REQ-003 names ``harvesting`` as not blocking; the unwired guard before #3404 blocked it and ``planned``."""
    service, engine = _service(*statuses)
    service.transition_phase("plant-1", "ph-2", tenant_key="t-own")
    engine.execute_transition.assert_called_once()


@pytest.mark.parametrize("force", [False, True])
def test_an_active_run_blocks_the_change_and_is_named(force: bool) -> None:
    service, engine = _service("completed", "active")
    with pytest.raises(RunOwnedPlantError) as refused:
        service.transition_phase("plant-1", "ph-2", tenant_key="t-own", force=force)
    assert refused.value.status_code == 409
    assert refused.value.error_code == "phase.run_owned"
    assert refused.value.details[0]["run_key"] == "run-active"
    engine.execute_transition.assert_not_called()


def test_an_automatic_change_is_not_blocked() -> None:
    """A run has no automatic change of its own yet; blocking its plants would stop them (REQ-003 §3 1a, open)."""
    service, engine = _service("active")
    service.transition_phase("plant-1", "ph-2", tenant_key="t-own", trigger=TransitionTrigger.AUTO)
    engine.execute_transition.assert_called_once()


@pytest.mark.parametrize("trigger", list(TransitionTrigger))
def test_the_plant_of_another_tenant_is_not_found(trigger: TransitionTrigger) -> None:
    service, engine = _service()
    with pytest.raises(NotFoundError):
        service.transition_phase("plant-1", "ph-2", tenant_key="t-other", trigger=trigger)
    engine.execute_transition.assert_not_called()
