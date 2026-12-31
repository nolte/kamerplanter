"""What a request answers when a stored document it needs no longer satisfies its model."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import structlog
from pydantic import ValidationError as PydanticValidationError

from app.common.exceptions import StoredDocumentInvalidError

logger = structlog.get_logger(__name__)


def _broken_fields(exc: PydanticValidationError) -> list[str]:
    return sorted({".".join(str(part) for part in error["loc"]) for error in exc.errors()})


@contextmanager
def naming_what_it_was_needed_for(needed_for: str) -> Iterator[None]:
    """Turn a stored document the block cannot read into the typed 409, naming *needed_for* (``task 'k1'``).

    For a write that depends on many documents: the raw validation error is a 500 that says neither which record is
    broken nor which of the answered tasks needed it. Log and answer name the model and the fields, never a value.
    """
    try:
        yield
    except PydanticValidationError as exc:
        fields = _broken_fields(exc)
        logger.warning("stored_document.unreadable", entity=exc.title, needed_for=needed_for, fields=fields)
        raise StoredDocumentInvalidError(exc.title, "", fields, needed_for=needed_for) from None
