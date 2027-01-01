from datetime import datetime

from pydantic import BaseModel, Field


class ExistingEntryPart(BaseModel):
    """One name of a shared catalogue entry; a display name is empty where the catalogue holds none."""

    code: str
    display_name: str = ""
    display_name_de: str = ""


class ErrorDetail(BaseModel):
    """One entry of the NFR-006 ``details`` list.

    ``field``/``reason``/``code`` describe *where* and *why*. ``entity`` is the
    optional structured name of the missing resource, set by ``NotFoundError`` and
    every subclass of it (#1437): two 404s on the same route — the parent is gone
    versus the child is gone — otherwise carry an identical ``ENTITY_NOT_FOUND``
    and differ only in the English ``message``, which a client may not parse.
    """

    field: str | None = None
    reason: str
    code: str
    entity: str | None = None
    #: Set by ``STEP_UP_LOCKED`` (429, #1816): the minutes until a locked step-up
    #: confirmation may be tried again, as a decimal string, so a client can
    #: render the wait in its own language instead of parsing ``message``.
    retry_after_minutes: str | None = None
    #: Set by ``CONSENT_REQUIRED`` (403): the key of the missing consent purpose
    #: (``ConsentEngine.PURPOSES``), so a client can ask for exactly that consent
    #: instead of parsing ``message``.
    purpose: str | None = None
    #: Set by ``reminder_not_due`` (422, #3397): the UTC calendar day the reminder is due (``YYYY-MM-DD``).
    due_date: str | None = None
    #: Set by ``NIGHT_NOT_COOLER`` (422, #3460): the refused value and the one it was compared with, so a client can
    #: state both in its own language instead of parsing ``reason``.
    value: float | None = None
    reference_value: float | None = None
    #: Set by ``catalogue_entry_in_use`` (409, F-55): how many entries refer to the shared catalogue entry.
    references: int | None = None
    #: Set by ``catalogue_entry_in_use`` (409, #3505) for a garden's own species: the kinds of the garden's own rows
    #: that name it, e.g. ``plants``. Missing when only another garden uses it.
    used_by: list[str] | None = None
    #: Set by ``identity.text_hints`` (409, F-40): what the text of ``field`` may contain, and what stands for exactly
    #: this text. Sent back in ``confirm_hints`` they keep it.
    hint: str | None = None
    digest: str | None = None
    #: Set by ``DUPLICATE_ENTRY`` (409) in a shared catalogue (F-55): the names of the entry that holds the name.
    existing: str | None = None
    #: The same names one by one, each with the display names the catalogue holds for it.
    existing_parts: list[ExistingEntryPart] | None = None


class ErrorResponse(BaseModel):
    error_id: str = Field(description="Unique tracking ID (format: err_<uuid4>)")
    error_code: str = Field(description="Machine-readable error code")
    message: str = Field(description="Human-readable error description")
    details: list[ErrorDetail] = Field(default_factory=list)
    timestamp: datetime
    path: str
    method: str
