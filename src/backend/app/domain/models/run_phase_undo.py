"""What the undo of a planting run's last phase change reads, decides and answers (REQ-013 §4.3b, #3420)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.common.enums import PlantingRunStatus
from app.domain.models.phase import PhaseHistory, RunTransitionRecord


class RunPhaseUndoRefusal(StrEnum):
    """Why the last phase change of a run cannot be undone; ``run.undo_<value>`` is the error code of the API."""

    RUN_ENDED = "run_ended"
    NOTHING_TO_UNDO = "nothing_to_undo"
    ALREADY_UNDONE = "already_undone"
    NOT_RECORDED = "not_recorded"
    EXPIRED = "expired"
    PHASE_CHANGED = "phase_changed"
    PLANT_LEFT = "plant_left"
    TASK_CHANGED = "task_changed"
    DATA_RECORDED = "data_recorded"


class RecordedKind(StrEnum):
    """User records about a moved plant that belong to the phase the undo would take away."""

    HARVEST_BATCH = "harvest_batch"
    HARVEST_OBSERVATION = "harvest_observation"
    TREATMENT = "treatment"
    MEASUREMENT = "measurement"


class RunHistoryState(BaseModel):
    """The run and its own history; ``entries`` holds the undone ones too, in the order they began."""

    status: PlantingRunStatus
    current_phase_key: str | None = None
    entries: list[PhaseHistory] = Field(default_factory=list)
    #: False when a legacy entry of the history cannot be read; ``entries`` is empty then.
    readable: bool = True


class MovedPlantState(BaseModel):
    """What became of a plant since the transition moved it."""

    plant_key: str
    #: Still an attached member of the run, and not removed.
    in_run: bool
    current_phase_key: str | None = None
    #: The plant's entries that were not undone.
    entries: list[PhaseHistory] = Field(default_factory=list)


class StartedTaskState(BaseModel):
    task_key: str
    status: str
    due_date: datetime | None = None
    #: The tenant's task on the plant it was recorded for.
    owned: bool = True


class RunMembersState(BaseModel):
    #: False when a legacy history entry of a moved plant cannot be read.
    readable: bool = True
    plants: list[MovedPlantState] = Field(default_factory=list)
    #: Attached plants the transition did not move, whose phase changed after it.
    changed_plant_keys: list[str] = Field(default_factory=list)
    #: The started tasks that still exist.
    tasks: list[StartedTaskState] = Field(default_factory=list)
    recorded: list[RecordedKind] = Field(default_factory=list)


class RunPhaseUndoPlan(BaseModel):
    """The entry whose transition is undone, and what the transition had changed."""

    entry: PhaseHistory
    record: RunTransitionRecord
    #: The started tasks that still exist and wait again; one deleted since stays deleted.
    returning_task_keys: list[str] = Field(default_factory=list)
    #: Plant key -> the phase the undo takes it out of.
    undone_phase_keys: dict[str, str | None] = Field(default_factory=dict)


class RunPhaseUndoOutcome(BaseModel):
    run_key: str
    undone_phase_name: str
    restored_phase_key: str | None = None
    restored_phase_name: str = ""
    restored_phase_started_at: datetime | None = None
    undone_at: datetime
    restored_plant_keys: list[str] = Field(default_factory=list)
    returned_task_keys: list[str] = Field(default_factory=list)


class LastRunPhaseUndo(BaseModel):
    """The latest undo in the run's history; ``undone_by`` is a display name, never an account key."""

    undone_at: datetime
    undone_by: str | None = None
    undone_phase_name: str = ""


class RunPhaseUndoStatus(BaseModel):
    """Whether the last phase change can be undone now. It says nothing about the caller's role."""

    available: bool
    #: The end of the period while the undo is available.
    available_until: datetime | None = None
    unavailable_reason: RunPhaseUndoRefusal | None = None
    #: What the undo would do; set only while it is available.
    undoes_phase_name: str | None = None
    restores_phase_name: str | None = None
    moved_plant_count: int = 0
    last_undo: LastRunPhaseUndo | None = None
