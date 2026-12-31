"""The nine catalogues with a natural key (F-55), each with the calls the application writes a row by."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from arango.database import StandardDatabase

from app.common.enums import SharedCatalogue, SubstrateType
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.nutrient_plan_repository import ArangoNutrientPlanRepository
from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.data_access.arango.substrate_repository import ArangoSubstrateRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.nutrient_plan import NutrientPlan
from app.domain.models.phase_sequence import PhaseDefinition, PhaseSequence, PhaseSequenceEntry
from app.domain.models.species import Cultivar, Species
from app.domain.models.substrate import Substrate
from app.domain.models.task import TaskTemplate, WorkflowPhase, WorkflowTemplate

GARDEN = "garden_a"


@dataclass(frozen=True)
class Parents:
    """The shared rows the others hang on, and the garden's counterparts."""

    species: str
    other_species: str
    lifecycle: str
    sequence: str
    definitions: tuple[str, ...]
    workflow: str
    garden_species: str
    garden_workflow: str


@dataclass(frozen=True)
class Catalogue:
    """``name`` stands for whatever tells two rows apart: a species or a phase where the row has no name."""

    create: Callable[[str], Any]
    update: Callable[[str, str], Any]
    #: A garden's own row of the name; ``None`` for a catalogue without rows of gardens.
    create_own: Callable[[str], Any] | None = None


def parents(db: StandardDatabase) -> Parents:
    species, sequences, tasks = (
        ArangoSpeciesRepository(db),
        ArangoPhaseSequenceRepository(db),
        ArangoTaskRepository(db),
    )
    lifecycles = ArangoLifecycleRepository(db)
    first = species.create(Species(scientific_name="Prima communis")).key or ""
    return Parents(
        species=first,
        other_species=species.create(Species(scientific_name="Altera communis")).key or "",
        lifecycle=lifecycles.create_lifecycle(LifecycleConfig(species_key=first)).key or "",
        sequence=sequences.create_sequence(PhaseSequence(name="parent", display_name="Parent")).key or "",
        definitions=tuple(
            sequences.create_definition(PhaseDefinition(name=name, display_name=name)).key or ""
            for name in ("d_one", "d_two", "d_three")
        ),
        workflow=tasks.create_workflow_template(WorkflowTemplate(name="Shared plan")).key or "",
        garden_species=species.create(Species(scientific_name="Hortus proprius", tenant_key=GARDEN)).key or "",
        garden_workflow=tasks.create_workflow_template(WorkflowTemplate(name="Own plan", tenant_key=GARDEN)).key or "",
    )


def catalogues(db: StandardDatabase, on: Parents) -> dict[SharedCatalogue, Catalogue]:
    species, sequences, tasks = (
        ArangoSpeciesRepository(db),
        ArangoPhaseSequenceRepository(db),
        ArangoTaskRepository(db),
    )
    lifecycles, substrates, plans = (
        ArangoLifecycleRepository(db),
        ArangoSubstrateRepository(db),
        ArangoNutrientPlanRepository(db),
    )

    def cultivar(name: str, owner: str = "", species_key: str = on.species) -> Cultivar:
        return Cultivar(name=name, species_key=species_key, tenant_key=owner)

    def substrate(name: str, owner: str = "") -> Substrate:
        return Substrate(type=SubstrateType.SOIL, brand="Marke", name_de=name, tenant_key=owner)

    def step(name: str, workflow: str = on.workflow, owner: str = "") -> TaskTemplate:
        return TaskTemplate(name=name, workflow_template_key=workflow, tenant_key=owner)

    order = iter(range(1, 1000))
    # A reference stands for the name; blanks and letter case cannot vary in it.
    definition_of = {"Eins": on.definitions[0], "Zwei": on.definitions[1], "Drei": on.definitions[2]}
    species_of = {"Eins": on.species, "Zwei": on.other_species}

    def named(table: dict[str, str], name: str) -> str:
        return table[name.strip().capitalize()]

    def entry(name: str) -> PhaseSequenceEntry:
        return PhaseSequenceEntry(
            phase_sequence_key=on.sequence, phase_definition_key=named(definition_of, name), sequence_order=next(order)
        )

    def lifecycle(name: str) -> LifecycleConfig:
        return LifecycleConfig(species_key=named(species_of, name))

    def phase(name: str) -> GrowthPhase:
        return GrowthPhase(name=name, lifecycle_key=on.lifecycle, typical_duration_days=7, sequence_order=next(order))

    c = SharedCatalogue
    return {
        c.CULTIVARS: Catalogue(
            lambda n: species.create_cultivar(cultivar(n)),
            lambda k, n: species.update_cultivar(k, cultivar(n)),
            lambda n: species.create_cultivar(cultivar(n, GARDEN)),
        ),
        c.SUBSTRATES: Catalogue(
            lambda n: substrates.create_substrate(substrate(n)),
            lambda k, n: substrates.update_substrate(k, substrate(n)),
            lambda n: substrates.create_substrate(substrate(n, GARDEN)),
        ),
        c.PHASE_SEQUENCES: Catalogue(
            lambda n: sequences.create_sequence(PhaseSequence(name=n, display_name=n)),
            lambda k, n: sequences.update_sequence(k, PhaseSequence(name=n, display_name=n)),
        ),
        c.PHASE_SEQUENCE_ENTRIES: Catalogue(
            lambda n: sequences.create_entry(entry(n)), lambda k, n: sequences.update_entry(k, entry(n))
        ),
        c.LIFECYCLE_CONFIGS: Catalogue(
            lambda n: lifecycles.create_lifecycle(lifecycle(n)),
            lambda k, n: lifecycles.update_lifecycle(k, lifecycle(n)),
        ),
        c.GROWTH_PHASES: Catalogue(
            lambda n: lifecycles.create_phase(phase(n)), lambda k, n: lifecycles.update_phase(k, phase(n))
        ),
        c.NUTRIENT_PLANS: Catalogue(
            lambda n: plans.create(NutrientPlan(name=n)),
            lambda k, n: plans.update(k, NutrientPlan(name=n)),
            lambda n: plans.create(NutrientPlan(name=n, tenant_key=GARDEN)),
        ),
        c.WORKFLOW_PHASES: Catalogue(
            lambda n: tasks.create_phase(WorkflowPhase(name=n, workflow_template_key=on.workflow)),
            lambda k, n: tasks.update_phase(k, WorkflowPhase(name=n, workflow_template_key=on.workflow)),
            lambda n: tasks.create_phase(WorkflowPhase(name=n, workflow_template_key=on.garden_workflow)),
        ),
        c.TASK_TEMPLATES: Catalogue(
            lambda n: tasks.create_task_template(step(n)),
            lambda k, n: tasks.update_task_template(k, step(n)),
            lambda n: tasks.create_task_template(step(n, on.garden_workflow, GARDEN)),
        ),
    }
