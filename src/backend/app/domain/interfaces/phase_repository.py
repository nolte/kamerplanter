from abc import ABC, abstractmethod
from collections.abc import Collection

from app.common.types import PhaseKey, PlantID, ProfileKey
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.phase import NutrientProfile, PhaseHistory, PhaseTransitionRule, RequirementProfile


class IPhaseRepository(ABC):
    @abstractmethod
    def get_lifecycle_by_key(self, key: str) -> LifecycleConfig | None: ...

    @abstractmethod
    def get_lifecycle_or_raise(self, key: str) -> LifecycleConfig: ...

    @abstractmethod
    def get_lifecycle_by_species(self, species_key: str) -> LifecycleConfig | None: ...

    @abstractmethod
    def create_lifecycle(self, config: LifecycleConfig) -> LifecycleConfig: ...

    @abstractmethod
    def update_lifecycle(self, key: str, config: LifecycleConfig) -> LifecycleConfig: ...

    @abstractmethod
    def get_phases_by_lifecycle(self, lifecycle_key: str) -> list[GrowthPhase]: ...

    @abstractmethod
    def get_phase_by_key(self, key: PhaseKey) -> GrowthPhase | None: ...

    @abstractmethod
    def get_phase_names(self, keys: Collection[PhaseKey]) -> dict[PhaseKey, str]:
        """``phase key → name`` of the growth phases among ``keys``, in one read.

        A key that names no growth phase (an absent one, a phase-sequence entry key) or a phase without a name is
        absent from the result. Built for the print (#2489), which needs the names of every distinct phase of a
        site and must not pay one read per key.
        """

    @abstractmethod
    def get_phase_or_raise(self, key: PhaseKey) -> GrowthPhase: ...

    @abstractmethod
    def create_phase(self, phase: GrowthPhase) -> GrowthPhase: ...

    @abstractmethod
    def update_phase(self, key: PhaseKey, phase: GrowthPhase) -> GrowthPhase: ...

    @abstractmethod
    def delete_phase(self, key: PhaseKey, *, refuse_used: bool = False) -> bool:
        """Delete the phase; with ``refuse_used`` only while no plant, run, history or template of any garden names it.

        Raises:
            CatalogueEntryInUseError: ``refuse_used`` and somebody does.
        """
        ...

    @abstractmethod
    def get_growth_phase_for_targets(
        self, phase_key: PhaseKey, *, species_key: str | None, tenant_key: str
    ) -> GrowthPhase | None:
        """The growth phase whose climate and nutrient targets apply to a plant of ``species_key`` in ``phase_key``.

        ``phase_key`` is a plant's phase key and may name a phase-sequence entry: then it is the growth phase of the
        same name in the species' lifecycles, if exactly one has it. Any other key names the growth phase itself, if it
        belongs to one of those lifecycles. ``None`` = the species has no unambiguous phase for the key, or
        ``tenant_key`` may not read the species.
        """

    @abstractmethod
    def get_growth_phase_by_name(self, phase_name: str, *, species_key: str, tenant_key: str) -> GrowthPhase | None:
        """The growth phase of that name in the species' lifecycles, if exactly one has it (the rule above, by name)."""

    @abstractmethod
    def has_two_growth_phases_named(self, phase_name: str, *, species_key: str, tenant_key: str) -> bool:
        """Whether more than one growth phase of the species has that name, so that the rule above finds none."""

    @abstractmethod
    def get_phase_names_of_species(self, species_key: str, *, tenant_key: str) -> frozenset[str]:
        """The names of every phase the species has: its growth phases and the entries of its phase sequence.

        Empty when ``tenant_key`` may not read the species.
        """

    @abstractmethod
    def get_requirement_profile(self, phase_key: PhaseKey) -> RequirementProfile | None: ...

    @abstractmethod
    def create_requirement_profile(self, profile: RequirementProfile) -> RequirementProfile: ...

    @abstractmethod
    def update_requirement_profile(self, key: ProfileKey, profile: RequirementProfile) -> RequirementProfile: ...

    @abstractmethod
    def get_nutrient_profile(self, phase_key: PhaseKey) -> NutrientProfile | None: ...

    @abstractmethod
    def create_nutrient_profile(self, profile: NutrientProfile) -> NutrientProfile: ...

    @abstractmethod
    def update_nutrient_profile(self, key: ProfileKey, profile: NutrientProfile) -> NutrientProfile: ...

    @abstractmethod
    def get_transition_rules(self, from_phase_key: PhaseKey) -> list[PhaseTransitionRule]: ...

    @abstractmethod
    def create_transition_rule(self, rule: PhaseTransitionRule) -> PhaseTransitionRule: ...

    @abstractmethod
    def get_phase_history(self, plant_key: PlantID, *, include_undone: bool = False) -> list[PhaseHistory]:
        """The phases a plant (or run) went through, in the order they began.

        An entry whose run transition was undone (REQ-013 §4.3b) is a record of the mistake and no phase the plant
        went through: only a reader that shows the record asks for it.
        """

    @abstractmethod
    def get_active_phase_histories(self, plant_keys: Collection[PlantID]) -> dict[PlantID, PhaseHistory]:
        """The active (open) phase-history entry of each plant in ``plant_keys``, in one read.

        "Active" is what :meth:`PhaseService.get_current_phase` picks out of
        :meth:`get_phase_history`: the earliest-entered entry without ``exited_at``.
        A plant without an open entry is absent from the result. Built for the
        auto-transition scan (MT-032, #2128), which reads one page of plants at a
        time and must not pay one history read per plant.
        """

    @abstractmethod
    def create_phase_history(self, history: PhaseHistory) -> PhaseHistory: ...

    @abstractmethod
    def update_phase_history(
        self, key: str, history: PhaseHistory, *, before: PhaseHistory, plant_key: PlantID | None = None
    ) -> PhaseHistory:
        """Store what ``history`` changes against ``before``, the entry as it was read.

        Refused with 409, and nothing written, when the entry was closed, reopened or undone since then: a run
        transition undone in between would otherwise leave two open entries (REQ-013 §4.3c). 404 when it is gone.

        ``plant_key`` names the plant that stands in the phase of this entry: its ``current_phase_started_at`` follows
        ``history.entered_at`` in the same transaction.
        """

    @abstractmethod
    def delete_phase_history(
        self,
        key: str,
        *,
        before: PhaseHistory,
        reopened: tuple[PhaseHistory, PhaseHistory] | None = None,
        plant_key: PlantID | None = None,
    ) -> None:
        """Delete the entry and store the one that runs again in its place: both or neither.

        ``before`` is the entry as it was read, ``reopened`` the other one as it was read and as it is to be stored.
        Refused like :meth:`update_phase_history` when either was closed, reopened or undone since then.

        ``plant_key`` names the plant that stood in the phase of the deleted entry: it goes back to the phase of the
        reopened one, or to none, in the same transaction.
        """
