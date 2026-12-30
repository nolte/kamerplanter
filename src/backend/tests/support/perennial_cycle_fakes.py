"""In-memory phase, sequence and plant repositories for tests that move plants through a perennial cycle."""

from __future__ import annotations

from collections.abc import Collection

from app.common.enums import CycleType, PhotoperiodType
from app.domain.models.phase import PhaseHistory
from app.domain.models.phase_sequence import PhaseDefinition, PhaseSequence, PhaseSequenceEntry
from app.domain.models.plant_instance import PlantInstance
from tests.support.tenant_walk import TenantRows


class FakePhaseSequenceRepo:
    """In-memory PhaseSequence repo covering the methods PhaseService/engine touch."""

    def __init__(self) -> None:
        self._sequences: dict[str, PhaseSequence] = {}
        self._entries: dict[str, PhaseSequenceEntry] = {}
        self._definitions: dict[str, PhaseDefinition] = {}
        self._species_to_seq: dict[str, str] = {}
        self._defs_by_name: dict[str, str] = {}

    def add_sequence(
        self,
        name: str,
        blueprint: list[tuple[str, int, int, bool, bool, bool]],
        *,
        cycle_restart_entry_order: int,
        species_keys: list[str],
    ) -> str:
        seq_key = f"seq-{name}"
        self._sequences[seq_key] = PhaseSequence(
            _key=seq_key,
            name=name,
            cycle_type=CycleType.PERENNIAL,
            is_repeating=True,
            cycle_restart_entry_order=cycle_restart_entry_order,
            photoperiod_type=PhotoperiodType.DAY_NEUTRAL,
        )
        for phase_name, order, duration, is_terminal, is_recurring, allows_harvest in blueprint:
            def_key = self._defs_by_name.get(phase_name)
            if def_key is None:
                def_key = f"def-{phase_name}"
                self._definitions[def_key] = PhaseDefinition(
                    _key=def_key, name=phase_name, typical_duration_days=max(duration, 1)
                )
                self._defs_by_name[phase_name] = def_key
            entry_key = f"e-{name}-{order}"
            self._entries[entry_key] = PhaseSequenceEntry(
                _key=entry_key,
                phase_sequence_key=seq_key,
                phase_definition_key=def_key,
                sequence_order=order,
                override_duration_days=duration,
                is_terminal=is_terminal,
                is_recurring=is_recurring,
                allows_harvest=allows_harvest,
            )
        for sp in species_keys:
            self._species_to_seq[sp] = seq_key
        return seq_key

    def entry_key(self, seq_name: str, order: int) -> str:
        return f"e-{seq_name}-{order}"

    # ── interface subset ──
    def get_sequence_by_species(self, species_key: str) -> PhaseSequence | None:
        seq_key = self._species_to_seq.get(species_key)
        return self._sequences.get(seq_key) if seq_key else None

    def get_sequence_by_key(self, key: str) -> PhaseSequence | None:
        return self._sequences.get(key)

    def get_entries_for_sequence(self, seq_key: str) -> list[PhaseSequenceEntry]:
        return [e for e in self._entries.values() if e.phase_sequence_key == seq_key]

    def get_entry_by_key(self, key: str) -> PhaseSequenceEntry | None:
        return self._entries.get(key)

    def get_definition_by_key(self, key: str) -> PhaseDefinition | None:
        return self._definitions.get(key)


class FakePhaseRepo:
    """In-memory phase repo: histories are mutable, everything sequence-driven."""

    def __init__(self) -> None:
        self._histories: list[PhaseHistory] = []
        self._seq = 0

    def get_phase_history(self, plant_key: str) -> list[PhaseHistory]:
        return [h for h in self._histories if h.plant_instance_key == plant_key and h.undone_at is None]

    def get_active_phase_histories(self, plant_keys: Collection[str]) -> dict[str, PhaseHistory]:
        """The batched read the scan uses (MT-032, #2128): the earliest open entry per plant."""
        active: dict[str, PhaseHistory] = {}
        for key in plant_keys:
            open_entries = [h for h in self.get_phase_history(key) if h.exited_at is None]
            if open_entries:
                active[key] = min(open_entries, key=lambda h: h.entered_at)
        return active

    def create_phase_history(self, history: PhaseHistory) -> PhaseHistory:
        self._seq += 1
        history.key = f"h-{self._seq}"
        self._histories.append(history)
        return history

    def update_phase_history(self, key: str, history: PhaseHistory, *, before: PhaseHistory) -> PhaseHistory:
        for i, h in enumerate(self._histories):
            if h.key == key:
                history.key = key
                self._histories[i] = history
                return history
        return history

    def get_transition_rules(self, from_phase_key: str) -> list:
        return []

    def get_phase_by_key(self, key: str):
        return None  # sequence-driven only

    def get_lifecycle_by_key(self, key: str):
        return None

    def get_lifecycle_by_species(self, species_key: str):
        # These plants are pure Weg-B (sequence-driven), so the engine's
        # effective-cycle gate has no LifecycleConfig here and falls through to the
        # sequence cycle_type / the per-instance override. The task layer already
        # suppresses annual-grown perennials before the engine is reached.
        return None

    def get_phases_by_lifecycle(self, lifecycle_key: str) -> list:
        return []


class FakePlantRepo:
    def __init__(self, plants: list[PlantInstance]) -> None:
        self._plants = {p.key: p for p in plants}

    def get_by_key(self, key: str) -> PlantInstance | None:
        return self._plants.get(key)

    def get_or_raise(self, key: str) -> PlantInstance:
        return self._plants[key]

    def find_by_field(self, field: str, value: object, *, extra_filters: list[tuple[str, str, object]]) -> list:
        assert all(op == "==" for _, op, _ in extra_filters)
        wanted = [(field, value), *((name, expected) for name, _, expected in extra_filters)]
        return [p for p in self._plants.values() if all(getattr(p, name) == expected for name, expected in wanted)]

    def write_phase(self, key: str, plant: PlantInstance) -> PlantInstance:
        self._plants[key] = plant
        return plant

    def iter_for_tenants(self, tenant_keys, *, filters=None, page_size: int = 1000):  # noqa: ANN001, ANN201
        """The tenant walk the task reads through (MT-032, #2128)."""
        return TenantRows(list(self._plants.values())).iter_for_tenants(
            tenant_keys, filters=filters, page_size=page_size
        )
