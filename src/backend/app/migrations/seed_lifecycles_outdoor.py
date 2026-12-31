"""Seed lifecycle configs and growth phases for outdoor species from YAML."""

from typing import Any

import structlog

from app.common.dependencies import get_db, get_lifecycle_repo, get_phase_sequence_repo
from app.common.enums import CycleType, PhotoperiodType, StressTolerance, TransitionTriggerType
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import read_all_pages
from app.domain.engines.catalogue_identity import SeedRows
from app.domain.engines.resource_profile_generator import ResourceProfileGenerator
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.phase import PhaseTransitionRule
from app.domain.models.phase_sequence import PhaseSequence
from app.migrations.seed_photoperiod_source import fill_unspecified_photoperiod
from app.migrations.seed_upsert_helpers import load_species_key_map
from app.migrations.shipped_rows import mark_shipped
from app.migrations.yaml_loader import load_yaml

logger = structlog.get_logger()


def _build_species_name_map() -> dict[str, str]:
    """Build a scientific_name -> _key lookup for the global catalogue species.

    A tenant's own species is left out (#2857 SEC-001): a catalogue entry here must never update its lifecycle.
    """
    return load_species_key_map(get_db())


def _stored_sequences() -> SeedRows[PhaseSequence]:
    """The phase sequences by the name in the seed files."""
    ps_repo = get_phase_sequence_repo()
    return SeedRows(read_all_pages(ps_repo.get_all_sequences))  # not the first 200 (#2025)


def _linked_key(rows: SeedRows[Any], name: str) -> str:
    """The key of the row a seed refers to as ``name``; empty when there is none."""
    row = rows.linked(name)
    return (row.key or "") if row is not None else ""


def _ensure_has_phase_sequence_edge(
    species_key: str,
    phase_sequence_key: str,
) -> bool:
    """Create HAS_PHASE_SEQUENCE edge if it does not exist yet.

    Returns True if a new edge was created, False if it already existed.
    """
    db = get_db()
    species_id = f"{col.SPECIES}/{species_key}"
    seq_id = f"{col.PHASE_SEQUENCES}/{phase_sequence_key}"

    existing = list(
        db.aql.execute(
            "FOR e IN @@edge_col FILTER e._from == @from_id AND e._to == @to_id RETURN 1",
            bind_vars={
                "@edge_col": col.HAS_PHASE_SEQUENCE,
                "from_id": species_id,
                "to_id": seq_id,
            },
        )
    )
    if existing:
        return False

    edge_col = db.collection(col.HAS_PHASE_SEQUENCE)
    edge_col.insert({"_from": species_id, "_to": seq_id})
    return True


def _seed_transition_rules(
    repo: IPhaseRepository,
    lifecycle_key: str,
    entry: dict[str, Any],
) -> int:
    """Create explicit phase-transition rules for a lifecycle (idempotent).

    Rules reference this lifecycle's own growth phases by name (resolved to the
    per-species GrowthPhase keys). A rule is skipped when one with the same
    ``to_phase`` already governs the ``from_phase``, so re-runs never duplicate. A rule belongs to its phases: one of
    a phase that is someone's own is left to them (F-55).
    Returns the number of newly created rules.
    """
    rules_data = entry.get("transition_rules", [])
    if not rules_data:
        return 0

    phases = SeedRows(repo.get_phases_by_lifecycle(lifecycle_key))

    created = 0
    for rule_data in rules_data:
        from_name = rule_data["from_phase"]
        to_name = rule_data["to_phase"]
        from_key = _linked_key(phases, from_name)
        to_key = _linked_key(phases, to_name)
        if not from_key or not to_key:
            logger.warning(
                "transition_rule_phase_not_found",
                scientific_name=entry["scientific_name"],
                from_phase=from_name,
                to_phase=to_name,
            )
            continue

        if phases.shipped(from_name) is None or phases.shipped(to_name) is None:
            continue

        # Idempotency: skip if a rule to the same target phase already exists.
        if any(r.to_phase_key == to_key for r in repo.get_transition_rules(from_key)):
            continue

        rule = PhaseTransitionRule(
            from_phase_key=from_key,
            to_phase_key=to_key,
            trigger_type=TransitionTriggerType(rule_data.get("trigger_type", "manual")),
            auto_transition_after_days=rule_data.get("auto_transition_after_days"),
            notification_before_days=rule_data.get("notification_before_days", 3),
            priority=rule_data.get("priority", 0),
            is_reversion=rule_data.get("is_reversion", False),
        )
        repo.create_transition_rule(rule)
        created += 1

    return created


def _cleanup_orphaned_lifecycles() -> int:
    """Remove lifecycle_configs and their edges/phases that reference non-existent species.

    Returns the number of orphaned lifecycle configs removed.
    """
    db = get_db()
    removed = 0

    # Find lifecycle configs whose species_key does not match any species document
    orphaned_lcs = list(
        db.aql.execute(
            """
            FOR lc IN @@lc_col
                LET species_exists = (
                    FOR s IN @@species_col
                        FILTER s._key == lc.species_key
                        LIMIT 1
                        RETURN 1
                )
                FILTER LENGTH(species_exists) == 0
                RETURN lc
            """,
            bind_vars={
                "@lc_col": col.LIFECYCLE_CONFIGS,
                "@species_col": col.SPECIES,
            },
        )
    )

    for lc_doc in orphaned_lcs:
        lc_key = lc_doc["_key"]
        lc_id = f"{col.LIFECYCLE_CONFIGS}/{lc_key}"
        species_key = lc_doc.get("species_key", "unknown")

        # Remove HAS_LIFECYCLE edges pointing to this lifecycle
        db.aql.execute(
            "FOR e IN @@edge_col FILTER e._to == @lc_id REMOVE e IN @@edge_col",
            bind_vars={"@edge_col": col.HAS_LIFECYCLE, "lc_id": lc_id},
        )

        # Remove CONSISTS_OF edges from this lifecycle (to growth phases)
        phase_keys = list(
            db.aql.execute(
                "FOR e IN @@edge_col FILTER e._from == @lc_id RETURN PARSE_IDENTIFIER(e._to).key",
                bind_vars={"@edge_col": col.CONSISTS_OF, "lc_id": lc_id},
            )
        )
        db.aql.execute(
            "FOR e IN @@edge_col FILTER e._from == @lc_id REMOVE e IN @@edge_col",
            bind_vars={"@edge_col": col.CONSISTS_OF, "lc_id": lc_id},
        )

        # Remove orphaned growth phases + their profiles
        for phase_key in phase_keys:
            # Remove requirement profiles linked to this phase
            db.aql.execute(
                """
                FOR rp IN @@rp_col
                    FILTER rp.phase_key == @phase_key
                    REMOVE rp IN @@rp_col
                """,
                bind_vars={"@rp_col": col.REQUIREMENT_PROFILES, "phase_key": phase_key},
            )
            # Remove nutrient profiles linked to this phase
            db.aql.execute(
                """
                FOR np IN @@np_col
                    FILTER np.phase_key == @phase_key
                    REMOVE np IN @@np_col
                """,
                bind_vars={"@np_col": col.NUTRIENT_PROFILES, "phase_key": phase_key},
            )
            # Remove the growth phase itself
            db.aql.execute(
                "REMOVE @key IN @@col",
                bind_vars={"@col": col.GROWTH_PHASES, "key": phase_key},
            )

        # Remove the lifecycle config itself
        db.aql.execute(
            "REMOVE @key IN @@col",
            bind_vars={"@col": col.LIFECYCLE_CONFIGS, "key": lc_key},
        )

        removed += 1
        logger.info(
            "orphaned_lifecycle_removed",
            lifecycle_key=lc_key,
            species_key=species_key,
        )

    return removed


def run_seed_lifecycles_outdoor() -> None:
    """Create lifecycle configs + growth phases for species that don't have one yet."""
    repo = get_lifecycle_repo()
    species_data = load_yaml("species.yaml")
    profile_gen = ResourceProfileGenerator.from_yaml_phases(species_data.get("default_phases", []))
    data = load_yaml("lifecycles_outdoor.yaml")
    sequences = _stored_sequences()
    species_name_map = _build_species_name_map()

    # Cleanup orphaned lifecycle configs from previous seeds with stale keys
    orphaned = _cleanup_orphaned_lifecycles()
    if orphaned:
        logger.info("orphaned_lifecycles_cleanup_complete", removed=orphaned)

    entries = data.get("lifecycles", [])
    created = 0
    skipped = 0

    for entry in entries:
        scientific_name = entry["scientific_name"]
        species_key = species_name_map.get(scientific_name)

        if not species_key:
            logger.warning(
                "species_not_found_for_lifecycle",
                scientific_name=scientific_name,
            )
            continue

        # Skip lifecycle creation if already exists, but still ensure edge
        existing = repo.get_lifecycle_by_species(species_key)
        if existing:
            if fill_unspecified_photoperiod(existing, entry):
                repo.update_lifecycle(existing.key or "", existing)
                logger.info(
                    "lifecycle_photoperiod_stated",
                    scientific_name=scientific_name,
                    photoperiod_type=existing.photoperiod_type.value,
                )
            ps_name = entry.get("phase_sequence")
            if ps_name:
                ps_key = _linked_key(sequences, ps_name)
                if ps_key:
                    if not existing.phase_sequence_key:
                        existing.phase_sequence_key = ps_key
                        repo.update_lifecycle(existing.key or "", existing)
                    _ensure_has_phase_sequence_edge(species_key, ps_key)
            stored_phases = SeedRows(repo.get_phases_by_lifecycle(existing.key or ""))
            for phase_data in entry.get("phases", []):
                stored_phase = stored_phases.shipped(phase_data["name"])
                if stored_phase is not None:
                    mark_shipped(stored_phase, phase_data["name"], repo.update_phase)
            # Transition rules are seeded idempotently even for pre-existing lifecycles.
            _seed_transition_rules(repo, existing.key or "", entry)
            skipped += 1
            continue

        lc = LifecycleConfig(
            species_key=species_key,
            cycle_type=CycleType(entry["cycle_type"]),
            typical_lifespan_years=entry.get("typical_lifespan_years"),
            dormancy_required=entry.get("dormancy_required", False),
            vernalization_required=entry.get("vernalization_required", False),
            vernalization_min_days=entry.get("vernalization_min_days"),
            photoperiod_type=PhotoperiodType(entry.get("photoperiod_type", PhotoperiodType.UNSPECIFIED)),
            cycle_restart_phase_order=entry.get("cycle_restart_phase_order"),
        )
        created_lc = repo.create_lifecycle(lc)
        lc_key = created_lc.key or ""

        # Link to phase sequence if specified
        ps_name = entry.get("phase_sequence")
        ps_key: str = ""
        if ps_name:
            ps_key = _linked_key(sequences, ps_name)
            if ps_key:
                created_lc.phase_sequence_key = ps_key
                repo.update_lifecycle(lc_key, created_lc)
            else:
                logger.warning(
                    "phase_sequence_not_found",
                    scientific_name=scientific_name,
                    phase_sequence=ps_name,
                )

        # Create HAS_PHASE_SEQUENCE edge (species -> phase_sequence)
        if ps_key and _ensure_has_phase_sequence_edge(species_key, ps_key):
            logger.info(
                "has_phase_sequence_edge_created",
                scientific_name=scientific_name,
                sequence=ps_name,
            )

        for phase_data in entry.get("phases", []):
            phase = GrowthPhase(
                name=phase_data["name"],
                display_name=phase_data.get("display_name", ""),
                lifecycle_key=lc_key,
                typical_duration_days=phase_data["typical_duration_days"],
                sequence_order=phase_data["sequence_order"],
                is_terminal=phase_data.get("is_terminal", False),
                allows_harvest=phase_data.get("allows_harvest", False),
                is_recurring=phase_data.get("is_recurring", False),
                stress_tolerance=StressTolerance(phase_data.get("stress_tolerance", "medium")),
                shipped_as=phase_data["name"],
            )
            created_phase = repo.create_phase(phase)
            phase_key = created_phase.key or ""

            req = profile_gen.generate_requirement_profile(phase_data["name"], phase_key)
            repo.create_requirement_profile(req)

            nut = profile_gen.generate_nutrient_profile(phase_data["name"], phase_key)
            repo.create_nutrient_profile(nut)

        # Seed explicit branching transition rules.
        _seed_transition_rules(repo, lc_key, entry)

        created += 1
        logger.info(
            "lifecycle_outdoor_created",
            scientific_name=scientific_name,
            phases=len(entry.get("phases", [])),
        )

    logger.info("seed_lifecycles_outdoor_complete", created=created, skipped=skipped)
