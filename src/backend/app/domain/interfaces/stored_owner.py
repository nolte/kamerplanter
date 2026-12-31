"""Whose a stored document is, asked of the document as it is stored."""

from abc import ABC


class IStoredOwner(ABC):  # noqa: B024 - a double that never holds an unreadable document needs none of it
    """A repository whose documents name their tenant."""

    def stored_owner(self, key: str) -> str | None:
        """The ``tenant_key`` stored on the document ``key``, also when it no longer satisfies its model.

        ``None`` for an absent document, and here, where nothing is known: whoever asks treats that as not owned.
        For :func:`~app.common.stored_documents.read_if_owned`; a readable document is asked itself.
        """
        return None
