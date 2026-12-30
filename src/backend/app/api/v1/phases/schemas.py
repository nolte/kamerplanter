from datetime import date, datetime

from pydantic import BaseModel


class TransitionRequest(BaseModel):
    target_phase_key: str
    reason: str = "manual"
    force: bool = False


class CurrentPhaseResponse(BaseModel):
    phase: str
    phase_key: str | None
    days_in_phase: int
    next_phase: str | None
    cycle_type: str | None = None
    cycle_number: int = 1
    has_harvest_phase: bool = False
    is_off_path: bool = False
    #: The day the plant's harvest is expected to open (REQ-003, #3433); ``None`` = no single day to name.
    expected_harvest_date: date | None = None
    #: The plant stands in a phase whose harvest has opened. ``False`` with a past date: the phase change is due.
    is_harvest_open: bool = False


class PhaseHistoryResponse(BaseModel):
    key: str
    phase_name: str
    entered_at: datetime
    exited_at: datetime | None
    actual_duration_days: int | None
    transition_reason: str
    performance_score: float | None
    undone_at: datetime | None = None


class PhaseHistoryDateUpdate(BaseModel):
    entered_at: datetime | None = None
    exited_at: datetime | None = None
