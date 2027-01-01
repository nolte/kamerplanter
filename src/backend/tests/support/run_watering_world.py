"""A planting run with its plan, tasks, reminders and notifications in a real database, to confirm its watering in."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from app.common.datetimes import today_utc
from app.data_access.arango import collections as col

T, OTHER, USER, RUN, PLAN = "ten_a", "ten_b", "u1", "run_1", "plan_1"
CHANNEL = "tank"

#: What a confirmation names when it names no task: the run tab sends the day.
A_DAY = today_utc().isoformat()


def day(days: int) -> str:
    return f"{(today_utc() + timedelta(days=days)).isoformat()}T00:00:00+00:00"


@dataclass(frozen=True)
class RunWorld:
    plants: int = 1
    #: ``None``: the run has no plan; ``""``: a plan without channels; else the channel its watering task is for.
    channel: str | None = ""

    @property
    def named_task(self) -> str:
        return "plan_today"

    @property
    def plant_keys(self) -> list[str]:
        return [f"p{number}" for number in range(self.plants)]

    def fill(self, db: Any) -> None:
        clear(db)
        for tenant in (T, OTHER):
            insert(
                db,
                col.TENANTS,
                _key=tenant,
                name=tenant,
                slug=tenant.replace("_", "-"),
                tenant_type="personal",
                owner_user_key=USER,
                status="active",
            )
        insert(db, col.USERS, _key=USER, email="u1@example.com", display_name="U")
        insert(
            db, col.MEMBERSHIPS, _key="m1", user_key=USER, tenant_key=T, role="lead", admin_scopes=[], is_active=True
        )
        insert(db, col.SITES, _key="S1", tenant_key=T, name="Site")
        insert(db, col.LOCATIONS, _key="L1", site_key="S1", name="Bed", area_m2=2.0)
        insert(db, col.PLANTING_RUNS, _key=RUN, tenant_key=T, name="Run", run_type="monoculture", status="active")
        self._plan(db)
        self._tasks_of_the_run(db)
        rows = [self._plant(number, key) for number, key in enumerate(self.plant_keys)]
        for collection in (col.SLOTS, col.PLANT_INSTANCES, col.RUN_CONTAINS, col.CARE_PROFILES, col.HAS_CARE_PROFILE):
            db.collection(collection).insert_many([row[collection] for row in rows], raise_on_document_error=True)
        for collection in (col.TASKS, col.NOTIFICATIONS):
            db.collection(collection).insert_many([row[collection] for row in rows], raise_on_document_error=True)

    def _plan(self, db: Any) -> None:
        if self.channel is None:
            return
        insert(
            db,
            col.NUTRIENT_PLANS,
            _key=PLAN,
            tenant_key=T,
            name="Plan",
            watering_schedule={"schedule_mode": "interval", "interval_days": 3, "application_method": "drench"},
        )
        insert(db, col.RUN_FOLLOWS_PLAN, _from=f"{col.PLANTING_RUNS}/{RUN}", _to=f"{col.NUTRIENT_PLANS}/{PLAN}")
        insert(
            db,
            col.NUTRIENT_PLAN_PHASE_ENTRIES,
            _key="entry_1",
            plan_key=PLAN,
            tenant_key=T,
            phase_name="vegetative",
            sequence_order=1,
            week_start=1,
            week_end=52,
            delivery_channels=[{"channel_id": self.channel, "application_method": "fertigation"}]
            if self.channel
            else [],
        )

    def _tasks_of_the_run(self, db: Any) -> None:
        prefix = f"watering:{RUN}:{f'{self.channel}:' if self.channel else ''}"
        for key, days in ((self.named_task, 0), ("plan_older", -3)):
            insert(
                db,
                col.TASKS,
                _key=key,
                tenant_key=T,
                name=f"{prefix}{(today_utc() + timedelta(days=days)).isoformat()}",
                category="feeding",
                planting_run_key=RUN,
                status="pending",
                due_date=day(days),
            )
            for kind in ("task.due", "task.assigned"):
                insert(db, col.NOTIFICATIONS, **_note(f"{kind}-{key}", kind, key, key))

    def _plant(self, number: int, key: str) -> dict[str, dict[str, Any]]:
        plant_id, profile_id = f"{col.PLANT_INSTANCES}/{key}", f"{col.CARE_PROFILES}/cp_{key}"
        return {
            col.SLOTS: {"_key": f"s{number}", "location_key": "L1", "slot_id": f"BED_A{number}"},
            col.PLANT_INSTANCES: {
                "_key": key,
                "tenant_key": T,
                "instance_id": key.upper(),
                "species_key": "sp1",
                "site_key": "S1",
                "location_key": "L1",
                "slot_key": f"s{number}",
                "planted_on": "2026-01-01",
            },
            col.RUN_CONTAINS: {"_from": f"{col.PLANTING_RUNS}/{RUN}", "_to": plant_id},
            col.CARE_PROFILES: {
                "_key": f"cp_{key}",
                "plant_key": key,
                "watering_interval_days": 7,
                "watering_interval_source": "template",
                "winter_watering_multiplier": 1.0,
            },
            col.HAS_CARE_PROFILE: {"_from": plant_id, "_to": profile_id},
            col.TASKS: {
                "_key": f"water_{key}",
                "tenant_key": T,
                "name": f"{key} - watering",
                "category": "care_reminder",
                "reminder_type": "watering",
                "entity_type": "plant_instance",
                "entity_key": key,
                "source": "care_automation",
                "status": "pending",
                "due_date": day(0),
            },
            col.NOTIFICATIONS: _note(f"n_water_{key}", "care.watering", key, f"water_{key}"),
        }


def _note(key: str, kind: str, source: str, task_key: str) -> dict[str, Any]:
    return {
        "_key": key,
        "tenant_key": T,
        "user_key": USER,
        "notification_type": kind,
        "title": key,
        "body": "",
        "urgency": "normal",
        "status": "delivered",
        "group_key": f"{kind}:{source}",
        "data": {"task_key": task_key, "due_date": day(0)},
        "created_at": day(-1),
    }


def insert(db: Any, collection: str, **document: Any) -> None:
    db.collection(collection).insert(document)


_FILLED = "FOR c IN COLLECTIONS() FILTER LEFT(c.name, 1) != '_' AND COLLECTION_COUNT(c.name) > 0 RETURN c.name"


def clear(db: Any) -> None:
    for name in list(db.aql.execute(_FILLED)):
        db.collection(name).truncate()


def everything(db: Any) -> dict[str, list[dict[str, Any]]]:
    """Every document of every collection, so nothing a write could leave behind is overlooked."""
    return {
        name: sorted(db.collection(name).all(), key=lambda doc: doc["_key"]) for name in list(db.aql.execute(_FILLED))
    }
