"""Run the real daily care-reminder task over the doubles of a test."""

from __future__ import annotations

import sys
from types import ModuleType
from typing import Any
from unittest.mock import MagicMock

import pytest


def run_care_reminders(
    monkeypatch: pytest.MonkeyPatch,
    *,
    care_service: Any,
    plant_repo: Any,
    lifecycle_repo: Any,
    phase_seq_repo: Any,
    nutrient_plan_repo: Any,
    task_repo: Any,
) -> None:
    """``generate_due_care_reminders`` with these collaborators; no run has a schedule, every tenant is active."""
    run_repo = MagicMock()
    run_repo.get_plant_keys_with_active_schedule.return_value = set()
    dependencies: Any = ModuleType("app.common.dependencies")
    dependencies.get_care_reminder_service = lambda: care_service
    dependencies.get_lifecycle_repo = lambda: lifecycle_repo
    dependencies.get_membership_repo = MagicMock()
    dependencies.get_nutrient_plan_repo = lambda: nutrient_plan_repo
    dependencies.get_phase_sequence_repo = lambda: phase_seq_repo
    dependencies.get_plant_repo = lambda: plant_repo
    dependencies.get_planting_run_repo = lambda: run_repo
    dependencies.get_season_state_repo = MagicMock()
    dependencies.get_task_repo = lambda: task_repo
    dependencies.get_tenant_repo = MagicMock()
    monkeypatch.setitem(sys.modules, "app.common.dependencies", dependencies)
    monkeypatch.setattr("app.tasks.tenant_gate.ActiveTenants", lambda _repo: lambda _tenant: True)

    from app.tasks.care_tasks import generate_due_care_reminders

    generate_due_care_reminders()
