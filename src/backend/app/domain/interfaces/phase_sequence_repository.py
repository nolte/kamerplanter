from abc import ABC, abstractmethod
from collections.abc import Collection, Mapping

from app.domain.models.phase_sequence import (
    PhaseDefinition,
    PhaseEntryOverride,
    PhaseSequence,
    PhaseSequenceEntry,
)


class IPhaseSequenceRepository(ABC):
    """Abstract repository for phase sequence management."""

    # ── PhaseDefinition CRUD ──

    @abstractmethod
    def get_all_definitions(
        self,
        offset: int,
        limit: int,
        name_filter: str | None = None,
    ) -> tuple[list[PhaseDefinition], int]: ...

    @abstractmethod
    def list_definitions_window(
        self,
        offset: int,
        limit: int,
        name_filter: str | None = None,
    ) -> list[PhaseDefinition]:
        """The page of :meth:`get_all_definitions` without its count query (MT-035, #2131)."""
        ...

    @abstractmethod
    def get_definition_by_key(self, key: str) -> PhaseDefinition | None: ...

    @abstractmethod
    def get_definition_by_name(self, name: str) -> PhaseDefinition | None: ...

    @abstractmethod
    def create_definition(self, defn: PhaseDefinition) -> PhaseDefinition: ...

    @abstractmethod
    def update_definition(self, key: str, defn: PhaseDefinition) -> PhaseDefinition: ...

    @abstractmethod
    def delete_definition(self, key: str) -> bool: ...

    @abstractmethod
    def get_definition_usage_count(self, key: str) -> int: ...

    @abstractmethod
    def get_sequences_for_definition(self, key: str) -> list[PhaseSequence]: ...

    # ── PhaseSequence CRUD ──

    @abstractmethod
    def get_sequence_by_species(self, species_key: str) -> PhaseSequence | None:
        """The sequence the species is bound to, with the binding's ``entry_overrides`` (#3402)."""

    @abstractmethod
    def set_entry_overrides(self, species_key: str, seq_key: str, overrides: Mapping[str, PhaseEntryOverride]) -> bool:
        """Replace the overrides on the species' machine-made binding to ``seq_key``; whether anything changed.

        No write when the species is bound elsewhere or by hand. The caller validates the overrides
        (:func:`~app.domain.engines.phase_entry_overrides.validate_entry_overrides`).
        """

    @abstractmethod
    def clear_entry_overrides_except(self, scientific_names: Collection[str]) -> int:
        """Take the overrides off every catalogue species not named; how many bindings lost theirs.

        Bindings made by hand and a tenant's own species are left alone.
        """

    @abstractmethod
    def get_species_for_sequence(self, seq_key: str, *, tenant_key: str) -> list[dict]: ...

    @abstractmethod
    def set_species_sequence(self, species_key: str, seq_key: str) -> str | None:
        """Bind ``species_key`` to ``seq_key``, replacing any existing binding.

        The binding that :meth:`get_sequence_by_species` reads is the
        ``HAS_PHASE_SEQUENCE`` **edge**, not the ``PhaseSequence.species_key``
        field — writing the field alone changes nothing anyone reads (issue #949).
        This is the one write that actually moves a species onto a sequence.

        Returns the key of the sequence that was previously bound, or ``None``
        when the species had no binding, so a caller can report what it replaced.
        """
        ...

    @abstractmethod
    def get_all_sequences(
        self,
        offset: int,
        limit: int,
    ) -> tuple[list[PhaseSequence], int]: ...

    @abstractmethod
    def list_sequences_window(self, offset: int, limit: int) -> list[PhaseSequence]:
        """The page of :meth:`get_all_sequences` without its count query (MT-035, #2131)."""
        ...

    @abstractmethod
    def get_sequence_by_key(self, key: str) -> PhaseSequence | None: ...

    @abstractmethod
    def create_sequence(self, seq: PhaseSequence) -> PhaseSequence: ...

    @abstractmethod
    def update_sequence(self, key: str, seq: PhaseSequence) -> PhaseSequence: ...

    @abstractmethod
    def delete_sequence(self, key: str) -> bool: ...

    @abstractmethod
    def get_sequence_usage_count(self, key: str) -> int: ...

    @abstractmethod
    def clone_sequence(self, source_key: str, new_name: str) -> PhaseSequence: ...

    # ── PhaseSequenceEntry CRUD ──

    @abstractmethod
    def get_entries_for_sequence(self, seq_key: str) -> list[PhaseSequenceEntry]: ...

    @abstractmethod
    def get_premature_bolting_phases(self, species_key: str, *, tenant_key: str) -> list[str]:
        """Phase names premature bolting can start from for the species (REQ-003 E6); empty when it declares none."""

    @abstractmethod
    def get_entry_by_key(self, key: str) -> PhaseSequenceEntry | None: ...

    @abstractmethod
    def create_entry(self, entry: PhaseSequenceEntry) -> PhaseSequenceEntry: ...

    @abstractmethod
    def update_entry(self, key: str, entry: PhaseSequenceEntry) -> PhaseSequenceEntry: ...

    @abstractmethod
    def delete_entry(self, key: str) -> bool: ...

    @abstractmethod
    def reorder_entries(
        self,
        seq_key: str,
        orders: list[dict],
    ) -> list[PhaseSequenceEntry]: ...
