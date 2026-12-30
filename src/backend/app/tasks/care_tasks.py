from __future__ import annotations

from typing import TYPE_CHECKING, Any

import structlog

from app.common.datetimes import today_utc
from app.common.log_privacy import log_tenant
from app.tasks import celery_app

if TYPE_CHECKING:
    from app.migrations.framework.report import MigrationReport

logger = structlog.get_logger()


@celery_app.task(name="app.tasks.care_tasks.generate_due_care_reminders")
def generate_due_care_reminders(tenant_key: str | None = None) -> dict:
    """Generate Task objects for due care reminders.

    Every 24 h, at no fixed time (an interval beat). Idempotent: checks if a task already exists
    for plant + reminder_type + date before creating.

    For profiles with auto_create_watering_task=True, ensures exactly
    one pending watering task exists (even if the due date is in the future).

    ``tenant_key`` bounds the run to one tenant (#1204). The Celery beat calls
    this without an argument for the installation-wide sweep; the manual
    trigger at ``POST /t/{slug}/tasks/generate-care-reminders`` passes the
    caller's tenant, so a permission granted in one tenant stops writing rows
    in the others and the returned counts stop describing their volume.

    The predicate hangs on the PLANT, not on the profile. ``CareProfile``
    carries no ``tenant_key`` — it is tenant-anchored through the plant it
    belongs to, the same shape ``Location``/``Slot`` have through their site.
    The plant document is already this module's authority on its own tenant
    (see the ``has_nutrient_plan`` scoping from #927), so reading the tenant
    anywhere else would create a second owner of the same fact.

    A plant with no ``tenant_key`` belongs to no tenant and therefore not to
    this one: it is skipped for a scoped run and processed by the sweep, which
    is the pre-#1204 behaviour for both.
    """
    from datetime import UTC, datetime

    from app.common.dependencies import (
        get_care_reminder_service,
        get_lifecycle_repo,
        get_membership_repo,
        get_nutrient_plan_repo,
        get_phase_sequence_repo,
        get_plant_repo,
        get_planting_run_repo,
        get_season_state_repo,
        get_task_repo,
        get_tenant_repo,
    )
    from app.common.enums import ReminderType, TaskPriority
    from app.domain.services.care_reminder_service import (
        PlantInPhase,
        build_care_reminder_task,
        create_care_reminder_task,
    )
    from app.tasks.notification_tasks import ActiveMembers
    from app.tasks.plan_watering import plants_watered_by_a_plan
    from app.tasks.tenant_gate import ActiveTenants

    care_service = get_care_reminder_service()
    task_repo = get_task_repo()
    run_repo = get_planting_run_repo()
    plant_repo = get_plant_repo()
    nutrient_plan_repo = get_nutrient_plan_repo()
    lifecycle_repo = get_lifecycle_repo()
    phase_seq_repo = get_phase_sequence_repo()
    season_repo = get_season_state_repo()
    tenant_is_active = ActiveTenants(get_tenant_repo())
    is_active_member = ActiveMembers(get_membership_repo(), get_tenant_repo())

    # UTC (#812): the stamped `due_date` carries a UTC label, and the dedup
    # rule that reads it back moved to UTC in #772 — a local date here made
    # producer and deduplicator run on different calendar days.
    today = today_utc()
    created_count = 0
    skipped_count = 0
    closed_tenant_count = 0

    # Plants their run's plan waters today (Gießplan-Guard); without an applying entry the reminders go on (#3450).
    plants_with_schedule = plants_watered_by_a_plan(run_repo, nutrient_plan_repo, tenant_key=tenant_key)

    # Get all care profiles
    profiles = care_service._repo.get_all_profiles()

    # #1444 — say out loud how many plants this loop CANNOT reach.
    #
    # The loop below iterates stored profiles. A plant that has none is therefore
    # not "skipped": it never enters the iteration, no counter here is reached by
    # it, and the run reports `created`/`skipped` figures that describe only the
    # profiled population. Plants created before #1440 can be in that state — until
    # then a profile appeared as a side effect of somebody opening the care
    # dashboard, and #1422 removed that write.
    #
    # Reported, NOT repaired: creating the missing profiles is a migration's job
    # (#1444 step 2), and a nightly beat that writes profiles would be the same
    # "a read path persists on the side" shape #1422 was filed over — only moved
    # into a task nobody watches. The warning exists so the gap is visible in the
    # log until that migration runs.
    #
    # Best-effort: the count is diagnostics. A count that fails must not cost the
    # installation a night of reminders, so it is logged as an error and the
    # generation run continues.
    try:
        unprofiled_plants = care_service._repo.count_plants_without_profile(tenant_key=tenant_key)
    except Exception:  # noqa: BLE001 — never fail a generation run over diagnostics
        logger.error("care_profile_gap_count_failed", tenant=log_tenant(tenant_key), exc_info=True)
    else:
        if unprofiled_plants:
            logger.warning(
                "plants_without_care_profile",
                count=unprofiled_plants,
                tenant=log_tenant(tenant_key),
                scope="tenant" if tenant_key is not None else "installation",
                impact="these plants receive no REQ-022 reminder and are absent from created/skipped",
                remedy="run scripts/audit_care_profiles.py, then the #1444 backfill migration",
            )

    # Per-run caches for the winter-reminder context (REQ-022 §3.2, B1).
    species_cache: dict[tuple[str, str], object] = {}
    cultivar_cache: dict[tuple[str, str], list[str]] = {}
    # Per-site SeasonState phase cache (REQ-047 §3.2, C2): a site with a SeasonState
    # drives its winter reminders by phase, so the month-based path here is only the
    # fallback for sites without one — no double firing.
    season_phase_cache: dict = {}
    # Many plants share a phase; its name is read once per run (#3446).
    phase_names: dict[str | None, str | None] = {}

    def _season_phase_for(p) -> object | None:  # noqa: ANN001 — PlantInstance
        site_key = p.site_key
        if not site_key:
            return None
        if site_key not in season_phase_cache:
            state = season_repo.get_by_site(site_key, p.tenant_key)
            season_phase_cache[site_key] = state.phase if state is not None else None
        return season_phase_cache[site_key]

    for profile in profiles:
        plant_key = profile.plant_key
        if not plant_key:
            continue

        # Skip removed plants: their care profiles must not keep spawning tasks.
        plant = plant_repo.get_by_key(plant_key)
        if plant is None or plant.removed_on is not None:
            skipped_count += 1
            continue

        # Tenant bound (#1204). Not counted as "skipped": a scoped run never
        # considered these profiles, and folding them into the tally would put
        # another tenant's volume back into the number this fix removes it from.
        if tenant_key is not None and plant.tenant_key != tenant_key:
            continue

        # #2166 — a tenant that is suspended, scheduled for deletion, orphaned or gone gets no
        # new care task: it resolves for nobody, while its memberships stay active on purpose.
        # Not counted as "skipped" either, for the reason above. A tenantless plant keeps the sweep.
        if plant.tenant_key and not tenant_is_active(plant.tenant_key):
            closed_tenant_count += 1
            continue

        has_plan = plant_key in plants_with_schedule
        if has_plan:
            care_service.close_care_tasks_replaced_by_the_plan(plant_key, tenant_key=plant.tenant_key)
        # Tenant-scoped since #927; the plant document is the authority on its own
        # tenant. A tenantless plant answers ``False`` instead of forcing an
        # unscoped read across every tenant's plan assignments.
        has_nutrient_plan = bool(plant.tenant_key) and (
            nutrient_plan_repo.get_plant_plan(plant_key, tenant_key=plant.tenant_key) is not None
        )

        # REQ-022 §3.2 winter-reminder gating context (B1): without the
        # overwintering profile + frost sensitivity the engine suppresses every
        # winter-protection reminder, so they would never spawn a task.
        overwintering_profile = care_service.resolve_overwintering_profile(plant_key)
        species = care_service._resolve_species(plant.species_key, species_cache, plant.tenant_key)
        frost_sensitivity = species.frost_sensitivity if species else None
        cultivar_traits = care_service._resolve_cultivar_traits(plant.cultivar_key, cultivar_cache, plant.tenant_key)
        season_phase = _season_phase_for(plant)

        # #3446 — the phase silences the same reminders here as on the dashboard; a task still open from before the
        # plant entered it is closed first.
        if plant.current_phase_key not in phase_names:
            phase_names[plant.current_phase_key] = care_service.current_phase_name(plant)
        current = PlantInPhase(plant, phase_names[plant.current_phase_key])
        care_service.close_silenced_care_tasks(current, profile, tenant_key=plant.tenant_key)

        # Always ensure next watering task exists (unless plant has active run schedule)
        if not has_plan:
            # Resolve phase-specific watering interval — prefer PhaseSequence, fallback to LifecycleConfig
            phase_interval = None
            if plant.current_phase_key:
                # Try PhaseSequence first
                resolved = False
                if phase_seq_repo:
                    entry = phase_seq_repo.get_entry_by_key(plant.current_phase_key)
                    if entry:
                        defn = phase_seq_repo.get_definition_by_key(entry.phase_definition_key)
                        if defn and defn.watering_interval_days:
                            phase_interval = defn.watering_interval_days
                            resolved = True
                # Fallback to LifecycleConfig
                if not resolved:
                    phase = lifecycle_repo.get_phase_by_key(plant.current_phase_key)
                    if phase and phase.watering_interval_days:
                        phase_interval = phase.watering_interval_days
            # The tenant of the plant this iteration loaded and gated above (#2107):
            # the sweep spans tenants, each plant is processed for its own.
            # #3135 — announced on the plant's care reminder row like every other creator.
            task = care_service.ensure_and_announce_next_watering_task(
                profile,
                phase_watering_interval=phase_interval,
                tenant_key=plant.tenant_key,
                is_active_member=is_active_member,
                current=current,
            )
            if task is not None:
                created_count += 1
                logger.info("auto_watering_task_created", plant_key=plant_key, due_date=str(task.due_date))

        for rt in ReminderType:
            # Watering always handled above via ensure_next_watering_task
            if rt == ReminderType.WATERING:
                continue

            if not care_service._engine.should_generate_reminder(
                profile,
                rt,
                current_phase=current.phase_name,
                has_active_watering_plan=has_plan,
                has_nutrient_plan=has_nutrient_plan,
                overwintering_profile=overwintering_profile,
                frost_sensitivity=frost_sensitivity,
                cultivar_traits=cultivar_traits,
                season_phase=season_phase,
            ):
                continue

            last = care_service._repo.get_last_confirmation(plant_key, rt)
            due_date = care_service._engine.calculate_due_date(
                profile,
                rt,
                last,
                overwintering_profile=overwintering_profile,
            )
            urgency = care_service._engine.calculate_urgency(due_date)

            if urgency not in ("overdue", "due_today"):
                continue

            # Single tenant-aware dedup (#509): skip if an equivalent care task is
            # already PENDING/IN_PROGRESS or was completed today. The lookup is
            # scoped by the plant's tenant, so it can never collide across tenants.
            if task_repo.find_open_care_task(plant_key, rt, plant.tenant_key) is not None:
                skipped_count += 1
                continue

            # Resolve plant name and tenant for user-friendly display
            plant_label = plant.plant_name or plant.instance_id or plant_key
            plant_tenant_key = plant.tenant_key

            # Shared factory + instruction source (P4): identical task shape and
            # wording as the service path, so the two can never drift.
            task = build_care_reminder_task(
                plant_key=plant_key,
                plant_label=plant_label,
                tenant_key=plant_tenant_key,
                reminder_type=rt,
                due_date=datetime(today.year, today.month, today.day, tzinfo=UTC),
                priority=TaskPriority.MEDIUM if urgency == "due_today" else TaskPriority.HIGH,
            )
            # Shared creator, not a bare ``create``: it resolves a lost creation
            # race to ``None`` against the unique open-care-task index instead of
            # letting the beat abort a whole tenant's generation run with a
            # DuplicateError (#1301). It also routes through ``create_task``, so
            # this producer finally writes the ``has_task`` edge the service paths
            # have always written — it was the one care-task producer that did not.
            if create_care_reminder_task(task_repo, task, reminder_type=rt) is None:
                skipped_count += 1
                continue
            created_count += 1

    logger.info(
        "care_reminders_generated",
        created=created_count,
        skipped=skipped_count,
        closed_tenant_profiles=closed_tenant_count,
    )
    return {"created": created_count, "skipped": skipped_count}


@celery_app.task(name="app.tasks.care_tasks.type_untyped_care_tasks")  # type: ignore[untyped-decorator]
def type_untyped_care_tasks() -> dict[str, int]:
    """Give care tasks written without a ``reminder_type`` the type their name spells (#3398).

    v0117 did that for the rows it found. While a deployment rolls, a replica or worker of the previous version keeps
    writing tasks that state their type in the name only, and no reader parses the name. This runs the very same
    migration step again: it is idempotent, reads the field first, and its frozen list of types is the right one,
    because only a version older than v0117 writes such a row. A name that spells no type is counted, never guessed.
    """
    from app.common.dependencies import get_db
    from app.migrations.versions.v0117_care_task_reminder_type import CareTaskReminderTypeMigration

    migration: CareTaskReminderTypeMigration = CareTaskReminderTypeMigration()
    report: MigrationReport = migration.up(get_db())
    found: dict[str, Any] = report.details.get("unreadable", {})
    unreadable = int(found.get("count", 0))
    if report.changed:
        # Rows an older version wrote after the migration: expected during a rollout, a stale worker afterwards.
        logger.warning("untyped_care_tasks_typed", typed=report.changed, unreadable=unreadable)
    return {"typed": report.changed, "unreadable": unreadable}
