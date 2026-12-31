"""#580 (bug/security) — every care/task watering log carries its tenant_key.

Root cause: watering logs built in the care-reminder and task-completion paths were
constructed WITHOUT a ``tenant_key`` and persisted with the model default ``""``.
The global ``GET /watering-logs`` view filters strictly on ``tenant_key`` and
dropped these empty-tenant orphans, so a watering logged via a Pflege-/Task-flow
never showed up in the tenant's global Gießprotokoll — while the per-plant view
(which did not filter at all) still listed them.

These tests pin the fix on both sides:

* the three construction sites (``confirm_reminder``, ``record_care_task_completion``,
  ``WateringLogService.confirm_watering``) stamp a real ``tenant_key`` — from the
  caller when supplied, otherwise resolved from the plant;
* a stamped log is then visible in BOTH the global tenant-scoped list AND the
  tenant-scoped per-plant view (the divergence the bug created is closed);
* the per-plant repository query is fail-closed (SEC-B4): an unscoped read raises
  and never leaks cross-tenant logs.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.common.enums import ReminderType, TaskCategory, TaskStatus
from app.common.exceptions import NotFoundError
from app.data_access.arango.watering_log_repository import ArangoWateringLogRepository
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.engines.watering_engine import WateringEngine
from app.domain.models.care_reminder import CareConfirmation, CareProfile
from app.domain.models.task import Task
from app.domain.models.watering_log import WateringLog
from app.domain.services.care_reminder_service import CareReminderService
from app.domain.services.watering_log_service import WateringLogService

PLANT_KEY = "plant-1"
TENANT = "tenant-A"


class FakeWateringLogRepo:
    """In-memory watering-log repo that mirrors the tenant-scoping contract.

    ``get_all`` and ``get_by_plant`` filter on ``tenant_key`` exactly like the real
    Arango repository (SEC-B4), so a test can prove a stamped log surfaces in both
    scoped views — and an empty-tenant log would surface in neither.
    """

    def __init__(self) -> None:
        self._logs: list[WateringLog] = []
        self._seq = 0

    def create(self, log: WateringLog) -> WateringLog:
        self._seq += 1
        stored = WateringLog(**{**log.model_dump(), "_key": f"log-{self._seq}"})
        self._logs.append(stored)
        return stored

    def get_all(
        self,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str = "",
        *,
        all_tenants: bool = False,
    ) -> tuple[list[WateringLog], int]:
        items = [log for log in self._logs if all_tenants or (tenant_key and log.tenant_key == tenant_key)]
        return items[offset : offset + limit], len(items)

    def get_by_plant(
        self,
        plant_key: str,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str = "",
        *,
        all_tenants: bool = False,
    ) -> list[WateringLog]:
        if not tenant_key and not all_tenants:
            raise ValueError("watering_logs is tenant-scoped: pass a tenant_key")
        items = [
            log for log in self._logs if plant_key in log.plant_keys and (all_tenants or log.tenant_key == tenant_key)
        ]
        return items[offset : offset + limit]


def _plant(tenant_key: str = TENANT) -> SimpleNamespace:
    return SimpleNamespace(
        species_key=None,
        cultivar_key=None,
        key=PLANT_KEY,
        plant_name="Strawberry",
        instance_id="FRAGA-0712-TCJ",
        tenant_key=tenant_key,
        current_phase_key=None,
        slot_key="slot-1",
        removed_on=None,
    )


def _profile() -> CareProfile:
    return CareProfile(
        plant_key=PLANT_KEY,
        watering_interval_days=7,
        auto_create_watering_task=False,
        adaptive_learning_enabled=False,
    )


def _care_service(log_repo: FakeWateringLogRepo, plant_tenant: str = TENANT) -> tuple[CareReminderService, MagicMock]:
    care_repo = MagicMock()
    care_repo.get_profile_by_plant_key.return_value = _profile()
    care_repo.create_confirmation.side_effect = lambda c: CareConfirmation(**{**c.model_dump(), "_key": "conf-1"})

    plant_repo = MagicMock()
    plant = _plant(plant_tenant)
    plant_repo.get_by_key.return_value = plant
    plant_repo.get_or_raise.return_value = plant

    service = CareReminderService(
        care_repo,
        CareReminderEngine(),
        task_repo=None,
        watering_log_repo=log_repo,
        plant_repo=plant_repo,
    )
    return service, care_repo


def _log_service(log_repo: FakeWateringLogRepo) -> WateringLogService:
    return WateringLogService(log_repo, WateringEngine(), site_repo=MagicMock())


# ── confirm_reminder ──────────────────────────────────────────────────────────


def test_confirm_reminder_stamps_caller_tenant_key() -> None:
    log_repo = FakeWateringLogRepo()
    care_service, _ = _care_service(log_repo)

    care_service.confirm_reminder(PLANT_KEY, ReminderType.WATERING, tenant_key=TENANT, user_key="user-1")

    assert len(log_repo._logs) == 1
    assert log_repo._logs[0].tenant_key == TENANT


def test_confirm_reminder_for_a_foreign_plant_writes_no_log() -> None:
    # #2107: the tenant can no longer be omitted (and resolved from the plant), so a
    # caller cannot get a log stamped into the plant's tenant by naming the plant.
    log_repo = FakeWateringLogRepo()
    care_service, _ = _care_service(log_repo, plant_tenant="tenant-B")

    with pytest.raises(NotFoundError):
        care_service.confirm_reminder(PLANT_KEY, ReminderType.WATERING, tenant_key=TENANT, user_key="user-1")

    assert log_repo._logs == []


def test_confirm_reminder_log_visible_in_both_global_and_per_plant_views() -> None:
    # The bug: care-path logs appeared only in the (unfiltered) per-plant view.
    # After the fix the stamped log is in BOTH tenant-scoped views.
    log_repo = FakeWateringLogRepo()
    care_service, _ = _care_service(log_repo)
    log_service = _log_service(log_repo)

    care_service.confirm_reminder(PLANT_KEY, ReminderType.WATERING, tenant_key=TENANT, user_key="user-1")

    global_logs, total = log_service.list_logs(tenant_key=TENANT)
    per_plant_logs = log_service.get_by_plant(PLANT_KEY, tenant_key=TENANT)

    assert total == 1
    assert [log.key for log in global_logs] == [log_repo._logs[0].key]
    assert [log.key for log in per_plant_logs] == [log_repo._logs[0].key]


# ── record_care_task_completion ───────────────────────────────────────────────


def _done_task(reminder_type: ReminderType) -> Task:
    return Task(
        key="task-1",
        tenant_key=TENANT,
        name=f"Basil — {reminder_type.value}",
        reminder_type=reminder_type,
        category=TaskCategory.CARE_REMINDER,
        entity_type="plant_instance",
        entity_key=PLANT_KEY,
        status=TaskStatus.COMPLETED,
    )


def test_a_completed_care_task_stamps_caller_tenant_key() -> None:
    log_repo = FakeWateringLogRepo()
    care_service, _ = _care_service(log_repo)

    care_service.record_care_task_completion(_done_task(ReminderType.WATERING), tenant_key=TENANT, user_key="u1")

    assert log_repo._logs[0].tenant_key == TENANT


@pytest.mark.parametrize("plant_tenant", ["tenant-B", ""])
def test_a_completed_care_task_for_a_plant_the_tenant_does_not_own_writes_no_log(plant_tenant: str) -> None:
    # #2107: the plant is verified against the completing tenant in the service. Red
    # without it: the log was written for any plant key the caller handed over.
    log_repo = FakeWateringLogRepo()
    care_service, _ = _care_service(log_repo, plant_tenant=plant_tenant)

    care_service.record_care_task_completion(_done_task(ReminderType.FERTILIZING), tenant_key=TENANT, user_key="u1")

    assert log_repo._logs == []


def test_a_completed_care_task_visible_in_both_views() -> None:
    log_repo = FakeWateringLogRepo()
    care_service, _ = _care_service(log_repo)
    log_service = _log_service(log_repo)

    care_service.record_care_task_completion(_done_task(ReminderType.WATERING), tenant_key=TENANT, user_key="u1")

    global_logs, total = log_service.list_logs(tenant_key=TENANT)
    per_plant_logs = log_service.get_by_plant(PLANT_KEY, tenant_key=TENANT)

    assert total == 1
    assert global_logs and per_plant_logs
    assert global_logs[0].key == per_plant_logs[0].key


# ── WateringLogService.confirm_watering ───────────────────────────────────────


def test_confirm_watering_stamps_tenant_key_and_is_visible_in_both_views() -> None:
    log_repo = FakeWateringLogRepo()
    run_repo = MagicMock()
    run_repo.get_run_nutrient_plan_key.return_value = None
    run_repo.get_run_plants.return_value = [{"_key": PLANT_KEY, "slot_key": "slot-1"}]
    # The confirmed run and task are the confirming tenant's: #1864 (L8)
    # resolves both before anything is written.
    run_repo.get_by_key.return_value = SimpleNamespace(tenant_key=TENANT)
    task_repo = MagicMock()
    task_repo.get_by_key.return_value = Task(_key="task-1", tenant_key=TENANT, name="Water")
    task_repo.complete_tasks_unless_settled.side_effect = lambda tasks, **_scope: tasks

    service = WateringLogService(
        log_repo,
        WateringEngine(),
        site_repo=MagicMock(),
        run_repo=run_repo,
        task_repo=task_repo,
        plant_repo=MagicMock(get_by_key=MagicMock(return_value=SimpleNamespace(tenant_key=TENANT))),
    )

    service.confirm_watering(run_key="run-1", task_key="task-1", tenant_key=TENANT, user_key="u1")

    assert log_repo._logs[0].tenant_key == TENANT
    global_logs, total = service.list_logs(tenant_key=TENANT)
    per_plant_logs = service.get_by_plant(PLANT_KEY, tenant_key=TENANT)
    assert total == 1
    assert global_logs[0].key == per_plant_logs[0].key


# ── SEC-B4: repository fail-closed per-plant scoping ──────────────────────────


def test_repository_get_by_plant_is_fail_closed_without_tenant() -> None:
    repo = ArangoWateringLogRepository(MagicMock())
    with pytest.raises(ValueError, match="tenant-scoped"):
        repo.get_by_plant(PLANT_KEY)


def test_repository_get_by_plant_applies_tenant_filter() -> None:
    db = MagicMock()
    db.aql.execute.return_value = []
    repo = ArangoWateringLogRepository(db)

    repo.get_by_plant(PLANT_KEY, tenant_key=TENANT)

    _args, kwargs = db.aql.execute.call_args
    query = _args[0] if _args else kwargs["query"]
    assert "doc.tenant_key == @tenant_key" in query
    assert kwargs["bind_vars"]["tenant_key"] == TENANT


def test_repository_get_by_plant_all_tenants_skips_filter() -> None:
    db = MagicMock()
    db.aql.execute.return_value = []
    repo = ArangoWateringLogRepository(db)

    repo.get_by_plant(PLANT_KEY, all_tenants=True)

    _args, kwargs = db.aql.execute.call_args
    query = _args[0] if _args else kwargs["query"]
    assert "doc.tenant_key" not in query
    assert "tenant_key" not in kwargs["bind_vars"]
