"""What a request answers when a stored document it needs no longer satisfies its model."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager

import structlog
from pydantic import ValidationError as PydanticValidationError

from app.common.exceptions import StoredDocumentInvalidError

logger = structlog.get_logger(__name__)


def broken_fields(exc: PydanticValidationError) -> list[str]:
    """Names only: the values of a broken document stay out of every log and answer."""
    return sorted({".".join(str(part) for part in error["loc"]) for error in exc.errors()})


def read_if_owned[T](read: Callable[[], T | None], is_owned: Callable[[], bool]) -> T | None:
    """``read()``; a document that no longer satisfies its model raises only for its owner and is absent for others.

    The model refuses the document before a caller can compare its tenant. Passed on, that refusal told a foreign
    tenant that the key exists and which field is broken, where a readable foreign document answers like an unknown
    key (#1061). ``is_owned`` therefore asks the document as it is stored; only for one that cannot be read.
    """
    try:
        return read()
    except PydanticValidationError, StoredDocumentInvalidError:
        if not is_owned():
            return None
        raise


def owned_or_conflict[T](
    read: Callable[[], T | None], is_owned: Callable[[], bool], *, entity: str, key: str
) -> T | None:
    """:func:`read_if_owned` for a read by key: the owner's unreadable document is the 409, not the model's error."""
    try:
        return read_if_owned(read, is_owned)
    except PydanticValidationError as exc:
        fields = broken_fields(exc)
        logger.warning("stored_document.unreadable", entity=entity, key=key, fields=fields)
        raise StoredDocumentInvalidError(entity, key, fields) from None


@contextmanager
def naming_what_it_was_needed_for(needed_for: str) -> Iterator[None]:
    """Turn a stored document the block cannot read into the typed 409, naming *needed_for* (``task 'k1'``).

    For a write that depends on many documents: the raw validation error is a 500 that says neither which record is
    broken nor which of the answered tasks needed it. Log and answer name the model and the fields, never a value.
    """
    try:
        yield
    except PydanticValidationError as exc:
        fields = broken_fields(exc)
        logger.warning("stored_document.unreadable", entity=exc.title, needed_for=needed_for, fields=fields)
        raise StoredDocumentInvalidError(exc.title, "", fields, needed_for=needed_for) from None
