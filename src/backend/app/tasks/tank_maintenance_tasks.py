import itertools

import structlog

from app.tasks import celery_app

logger = structlog.get_logger()

#: A runoff reading older than this says nothing about the salt in the substrate today (#3433).
RUNOFF_TREND_WINDOW_DAYS = 14


@celery_app.task(name="app.tasks.tank_maintenance_tasks.generate_tank_maintenance_tasks")
def generate_tank_maintenance_tasks() -> dict:
    """Generate Task objects for due tank maintenance schedules.

    Daily. Idempotent: checks if a pending/in_progress task already exists
    for this tank + maintenance_type before creating.
    """
    from datetime import UTC, datetime, timedelta

    from app.common.dependencies import get_tank_repo, get_task_repo, get_tenant_repo
    from app.common.enums import TaskCategory, TaskPriority, TaskStatus
    from app.domain.models.task import Task
    from app.tasks.task_notifications import announce_task
    from app.tasks.tenant_gate import ActiveTenants

    maintenance_to_task_priority = {
        "low": TaskPriority.LOW,
        "medium": TaskPriority.MEDIUM,
        "high": TaskPriority.HIGH,
        "critical": TaskPriority.HIGH,
    }

    tank_repo = get_tank_repo()
    task_repo = get_task_repo()
    tenant_is_active = ActiveTenants(get_tenant_repo())

    schedules = tank_repo.get_active_auto_create_schedules()
    created_count = 0
    #: Suppressed because the tenant already has this task open — the normal,
    #: healthy outcome of a beat run.
    skipped_count = 0
    #: Suppressed because the schedule could not be resolved to a tenant at all
    #: (unknown tank, or a tank without a tenant). Maintenance for these tanks
    #: never materialises, so it must not share a counter with "already there"
    #: (#1573 review SCR-004).
    skipped_unresolved_count = 0
    now = datetime.now(UTC)

    for schedule in schedules:
        tank_key = schedule.tank_key
        if not tank_key:
            continue

        # Check if maintenance is due
        last_log = tank_repo.get_last_maintenance_by_type(tank_key, schedule.maintenance_type)
        if last_log and last_log.performed_at:
            next_due = last_log.performed_at + timedelta(days=schedule.interval_days)
            reminder_offset = timedelta(days=schedule.reminder_days_before or 0)
            if now < (next_due - reminder_offset):
                continue
        # No last log means never performed — create task

        # Resolve tank name and tenant BEFORE the idempotency question: that
        # question belongs to one tenant, and the tenant is what answers it (#1533).
        tank = tank_repo.get_by_key(tank_key)
        if tank is None:
            # An orphaned schedule: the tank it maintains is gone. Reported on its
            # own event and counter rather than folded into "tenantless" — the two
            # need different repairs (delete the schedule vs. stamp the tank), and
            # a log line naming the wrong one sends the operator hunting the wrong
            # thing (#1573 review SCR-004).
            logger.warning("tank_maintenance_skipped_unknown_tank", tank_key=tank_key)
            skipped_unresolved_count += 1
            continue
        tank_label = tank.name
        tank_tenant_key = getattr(tank, "tenant_key", "")
        if not tank_tenant_key:
            # Fail closed, exactly as ``check_runoff_trends`` does for a tenantless
            # plant: a tank without a tenant would force an unscoped idempotency
            # read and stamp a tenantless task no tenant-scoped listing can show.
            # Reachable: ``Tank.tenant_key`` defaults to `""` with no `min_length`.
            logger.warning("tank_maintenance_skipped_tenantless_tank", tank_key=tank_key)
            skipped_unresolved_count += 1
            continue
        if not tenant_is_active(tank_tenant_key):
            # #2166 — a suspended, pending-deletion or orphaned tenant resolves for nobody: no new task.
            skipped_count += 1
            continue

        # Idempotency: is one of THIS tenant's tasks with this name still open?
        #
        # This used to be ``get_all_tasks(0, 200, {"category": MAINTENANCE})``
        # narrowed by name and status in Python (#1533). That page carried no
        # tenant (``get_all_tasks`` filtered by tenant only when given one), so one
        # tenant's idempotency was decided from every tenant's rows; and the
        # narrowing sat behind a 200-row cap, so past 200 maintenance tasks the
        # match sorted out of the page and every beat run created a duplicate —
        # the #1503 class one layer down. The whole predicate is in the query now.
        task_name = f"maintenance:{schedule.maintenance_type}:{tank_key}"
        if task_repo.find_open_task_by_name(task_name, tenant_key=tank_tenant_key) is not None:
            skipped_count += 1
            continue

        due_date = now
        if last_log and last_log.performed_at:
            due_date = last_log.performed_at + timedelta(days=schedule.interval_days)

        priority_str = schedule.priority.value if schedule.priority else "medium"
        task_priority = maintenance_to_task_priority.get(priority_str, TaskPriority.MEDIUM)

        task = Task(
            name=task_name,
            instruction=(
                schedule.instructions or f"Scheduled maintenance ({schedule.maintenance_type}) for tank '{tank_label}'"
            ),
            category=TaskCategory.MAINTENANCE,
            tenant_key=tank_tenant_key,
            due_date=due_date,
            status=TaskStatus.PENDING,
            priority=task_priority,
        )
        announce_task(task_repo.create_task(task))
        created_count += 1

    logger.info(
        "tank_maintenance_tasks_generated",
        created=created_count,
        skipped=skipped_count,
        skipped_unresolved=skipped_unresolved_count,
        schedules_checked=len(schedules),
    )
    return {
        "created": created_count,
        "skipped": skipped_count,
        "skipped_unresolved": skipped_unresolved_count,
    }


@celery_app.task(name="app.tasks.tank_maintenance_tasks.sync_tank_states_from_ha")
def sync_tank_states_from_ha() -> dict:
    """Poll HA sensors for all tanks and persist TankState in ArangoDB.

    Runs every 5 minutes. For each tank that has linked sensors with
    ha_entity_id, queries HA for current values and creates a TankState
    record. This keeps the alert engine and state history up-to-date.
    """
    from datetime import UTC, datetime

    from app.common.dependencies import (
        get_ha_client,
        get_ha_entity_grant_service,
        get_sensor_repo,
        get_tank_repo,
        get_tenant_repo,
    )
    from app.common.enums import TenantStatus
    from app.domain.models.tank import TankState

    ha_client = get_ha_client()
    if ha_client is None:
        return {"status": "skipped", "reason": "ha_not_configured"}

    sensor_repo = get_sensor_repo()
    tank_repo = get_tank_repo()
    # MT-015 (#2112): only entities granted to the tank's tenant are read; one
    # read of every tenant's grants for the whole run.
    grants = get_ha_entity_grant_service().snapshot()
    # #2166 — a suspended, pending-deletion, orphaned or erased tenant resolves for nobody: its Home
    # Assistant entities are not read and no state is written. MT-032 (#2128): only the active tenants'
    # tanks are selected, in AQL, one page at a time. A tenantless tank is not selected (the grants
    # admitted nothing for it anyway).
    active_tenants = get_tenant_repo().keys_in_status({TenantStatus.ACTIVE})

    updated = 0
    skipped = 0
    not_granted = 0
    errors: list[dict] = []

    for tank in tank_repo.iter_for_tenants(active_tenants):
        if not tank.key:
            continue

        sensors = sensor_repo.find_by_tank(tank.key)
        if not sensors:
            skipped += 1
            continue

        # Only process sensors with HA entity IDs granted to the tank's tenant
        with_entity = [s for s in sensors if s.ha_entity_id]
        ha_sensors = [s for s in with_entity if grants.is_granted(tank.tenant_key, s.ha_entity_id)]
        not_granted += len(with_entity) - len(ha_sensors)
        if not ha_sensors:
            skipped += 1
            continue

        now = datetime.now(tz=UTC)
        values: dict[str, float] = {}

        for sensor in ha_sensors:
            try:
                result = ha_client.get_state(sensor.ha_entity_id)  # type: ignore[arg-type]
                if result and result["value"] is not None:
                    values[sensor.metric_type] = result["value"]
            except Exception as exc:
                errors.append({"tank_key": tank.key, "entity_id": sensor.ha_entity_id, "error": str(exc)})

        if not values:
            continue

        state = TankState(
            tank_key=tank.key,
            recorded_at=now,
            ph=values.get("ph"),
            ec_ms=values.get("ec_ms"),
            water_temp_celsius=values.get("water_temp_celsius"),
            tds_ppm=values.get("tds_ppm"),
            dissolved_oxygen_mgl=values.get("dissolved_oxygen_mgl"),
            orp_mv=int(values["orp_mv"]) if "orp_mv" in values else None,
            fill_level_liters=values.get("fill_level_liters"),
            fill_level_percent=values.get("fill_level_percent"),
            source="ha_auto",
        )
        tank_repo.create_state(state)
        updated += 1
        logger.debug("tank_state_synced", tank_key=tank.key, values=list(values.keys()))

    logger.info(
        "tank_state_sync_completed",
        tanks_updated=updated,
        tanks_skipped=skipped,
        sensors_not_granted=not_granted,
        errors=len(errors),
    )
    return {"updated": updated, "skipped": skipped, "errors": len(errors), "not_granted": not_granted}


@celery_app.task(name="app.tasks.tank_maintenance_tasks.check_tank_alerts")
def check_tank_alerts() -> dict:
    """Hourly check of all tanks for alert conditions.

    Iterates all tanks, loads latest state + last fill event,
    runs the enhanced alert engine, and logs results.
    """
    from app.common.dependencies import get_tank_repo, get_tenant_repo
    from app.common.enums import TenantStatus
    from app.domain.engines.tank_engine import TankEngine

    tank_repo = get_tank_repo()
    engine = TankEngine()
    # REQ-056 §5.2 — a tenant that is not ``active`` is left alone: its tanks are not checked and
    # nothing about them is reported. MT-032 (#2128): the active tenants' tanks are selected in AQL and
    # read one page at a time. A tenantless tank keeps the installation sweep, as before #2128
    # (review W1): the check only reads and logs, it writes into no tenant.
    active_tenants = get_tenant_repo().keys_in_status({TenantStatus.ACTIVE})

    tanks_checked = 0
    total_alerts = 0
    critical_count = 0

    for tank in itertools.chain(tank_repo.iter_for_tenants(active_tenants), tank_repo.iter_without_tenant()):
        if not tank.key:
            continue

        state = tank_repo.get_latest_state(tank.key)
        if state is None:
            continue

        last_fill = tank_repo.get_latest_full_change(tank.key)
        alerts = engine.check_alerts(tank, state, last_fill)

        tanks_checked += 1
        total_alerts += len(alerts)
        critical_count += sum(1 for a in alerts if a.get("severity") == "critical")

        if alerts:
            logger.info(
                "tank_alerts_detected",
                tank_key=tank.key,
                tank_name=tank.name,
                alert_count=len(alerts),
                alert_types=[a["type"] for a in alerts],
            )

    logger.info(
        "tank_alert_check_completed",
        tanks_checked=tanks_checked,
        total_alerts=total_alerts,
        critical_count=critical_count,
    )
    return {
        "tanks_checked": tanks_checked,
        "total_alerts": total_alerts,
        "critical_count": critical_count,
    }


@celery_app.task(name="app.tasks.tank_maintenance_tasks.check_runoff_trends")
def check_runoff_trends() -> dict:
    """Daily check for runoff EC trend anomalies.

    For each active plant (VEGETATIVE or FLOWERING), inspects the last 5
    FeedingEvents with runoff_ec of the last ``RUNOFF_TREND_WINDOW_DAYS`` days,
    taken after the plant's last flush task was completed or skipped. If 3+
    events have runoff_ratio > 1.3, creates a flush task, at most one open per
    plant.
    """
    from datetime import UTC, datetime, timedelta

    from app.common.datetimes import ensure_aware_utc
    from app.common.dependencies import get_feeding_repo, get_task_repo, get_tenant_repo
    from app.common.enums import PhaseName, TaskCategory, TaskPriority, TaskStatus
    from app.data_access.arango.species_phases import phase_name_of
    from app.domain.models.task import Task
    from app.tasks.task_notifications import announce_task
    from app.tasks.tenant_gate import ActiveTenants

    feeding_repo = get_feeding_repo()
    task_repo = get_task_repo()
    tenant_is_active = ActiveTenants(get_tenant_repo())

    # Get all active plant instances in vegetative or flowering phase.
    # Removed plants must not spawn flush tasks.
    #
    # The owning tenant is projected alongside the key (#927): the feeding
    # lookup below is tenant-scoped since the cross-tenant fix, and reading the
    # tenant off the very document that selected the plant keeps producer and
    # consumer on the same row. It also replaces the per-plant
    # ``get_plant_repo().get_by_key()`` round-trip this task used to make just to
    # stamp the resulting task with a tenant.
    #
    # The phase name is read in both key spaces (#3433): looked up in ``growth_phases``
    # alone, a plant driven by a phase sequence matched nothing and was never checked.
    query = f"""
    FOR doc IN plant_instances
      FILTER doc.removed_on == null
      FILTER {phase_name_of("doc")} IN @phases
      RETURN {{ key: doc._key, tenant_key: doc.tenant_key, label: doc.plant_name || doc.instance_id }}
    """
    from app.common.dependencies import get_db

    db = get_db()
    cursor = db.aql.execute(
        query,
        bind_vars={
            "phases": [PhaseName.VEGETATIVE.value, PhaseName.FLOWERING.value],
        },
    )
    plants = list(cursor)

    created = 0
    skipped = 0
    now = datetime.now(UTC)
    window_start = now - timedelta(days=RUNOFF_TREND_WINDOW_DAYS)

    for plant in plants:
        plant_key = plant["key"]
        plant_tenant_key = plant.get("tenant_key") or ""
        if not plant_tenant_key:
            # Fail closed. A plant without a tenant would force an unscoped
            # feeding read — precisely the cross-tenant scan #927 removes — so
            # the sweep skips it and says so instead of widening the query.
            logger.warning("runoff_trend_check_skipped_tenantless_plant", plant_key=plant_key)
            skipped += 1
            continue
        if not tenant_is_active(plant_tenant_key):
            # #2166 — a suspended, pending-deletion or orphaned tenant resolves for nobody: no flush task.
            skipped += 1
            continue

        # The deterministic key of this plant's flush task, as in ``generate_tank_maintenance_tasks``.
        task_name = f"flush:runoff_trend:{plant_key}"
        # The last flush answered every reading up to its completion, its own included: a reading carries no
        # reference to the flush it was taken in, only its time.
        last_flush = task_repo.find_last_settled_task_by_name(task_name, tenant_key=plant_tenant_key)
        answered_until = ensure_aware_utc(last_flush.completed_at) if last_flush else None
        since = max(window_start, answered_until) if answered_until else window_start

        events = feeding_repo.get_recent_runoff_events(plant_key, limit=5, tenant_key=plant_tenant_key, since=since)
        if len(events) < 3:
            continue

        # Calculate runoff ratios
        high_ratio_count = 0
        for ev in events:
            if ev.runoff_ec and ev.measured_ec_before and ev.measured_ec_before > 0:
                ratio = ev.runoff_ec / ev.measured_ec_before
                if ratio > 1.3:
                    high_ratio_count += 1

        if high_ratio_count < 3:
            continue

        # Idempotency: is one of THIS plant's tenant's flush tasks still open?
        # Same repair as in ``generate_tank_maintenance_tasks`` above (#1533): the
        # tenant-less, 200-row page narrowed in Python is replaced by the predicate
        # the query carries.
        if task_repo.find_open_task_by_name(task_name, tenant_key=plant_tenant_key) is not None:
            skipped += 1
            continue

        label = plant.get("label") or plant_key
        task = Task(
            name=task_name,
            name_de=f"Substrat spülen: {label}"[:200],
            instruction=(
                f"Salt accumulation detected for {label}: {high_ratio_count} of the last {len(events)} runoff EC "
                "readings exceed 1.3× the input EC. Perform a flush to reduce salt buildup."
            ),
            instruction_de=(
                f"Salzansammlung bei {label}: {high_ratio_count} der letzten {len(events)} Messungen der Abfluss-EC "
                "liegen über dem 1,3-Fachen der Eingabe-EC. Spüle das Substrat, um die Salze auszuwaschen."
            ),
            category=TaskCategory.MAINTENANCE,
            entity_type="plant_instance",
            entity_key=plant_key,
            tenant_key=plant_tenant_key,
            due_date=now,
            status=TaskStatus.PENDING,
            priority=TaskPriority.HIGH,
        )
        announce_task(task_repo.create_task(task))
        created += 1

    logger.info(
        "runoff_trend_check_completed",
        plants_checked=len(plants),
        flush_tasks_created=created,
        skipped=skipped,
    )
    return {"plants_checked": len(plants), "created": created, "skipped": skipped}
