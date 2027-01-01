"""Who uses a species, and what each answer means for deleting a garden's own one (#3505, REQ-001 §3).

Every stored field that names a species is in :data:`SPECIES_FIELDS` with one decision;
``tests/unit/guards/test_what_hangs_on_a_species_is_decided.py`` derives the list from the models. Edges need none: they
are cut with the species. The one that says what a field says as well (``entry_for_species``) has its field here.

**The gap between check and write.** A plant is written in another transaction than the one that deletes its species,
and ArangoDB refuses neither: they write different documents. Both therefore lock ``species``: the deletion exclusively,
whoever writes a row that names a species shared (:func:`holding_species`). Whichever comes second sees what the first
one did.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from typing import Any, Final, NamedTuple, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.exceptions import NotFoundError
from app.data_access.arango import collections as col
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.query_builder import aql_field
from app.data_access.arango.transactions import StreamTransaction, lock_timeout_as_conflict, stream_transaction


class SpeciesField(NamedTuple):
    """What deleting an own species means for the rows that name it in this field."""

    #: ``blocks``: the deletion is refused. ``goes``: the rows go with it. ``cleared``: the row stays and the field is
    #: emptied. ``stays``: nothing happens.
    decision: str
    reason: str
    #: What the refusal calls such a row (``details[].used_by``).
    kind: str = ""
    #: A condition on ``row`` in AQL without which it does not count.
    only_if: str = ""


SPECIES_FIELDS: Final[dict[tuple[str, str], SpeciesField]] = {
    (col.PLANT_INSTANCES, "species_key"): SpeciesField(
        "blocks", "a plant, standing or removed, loses its name, its phases and its history's meaning", "plants"
    ),
    (col.PLANTING_RUN_ENTRIES, "species_key"): SpeciesField(
        "blocks", "a run states what it plants here", "planting_runs"
    ),
    (col.SUCCESSION_PLANS, "species_key"): SpeciesField("blocks", "a plan sows it again", "succession_plans"),
    (col.NUTRIENT_PLANS, "species_keys"): SpeciesField("blocks", "a plan states what it is for", "nutrient_plans"),
    (col.WORKFLOW_TEMPLATES, "species_key"): SpeciesField(
        "blocks", "a plan states what it is for", "workflow_templates"
    ),
    (col.PHASE_CONTROL_PROFILES, "species_key"): SpeciesField(
        "blocks", "an actuator takes its targets from the species' phase", "phase_control_profiles"
    ),
    (col.CULTIVARS, "species_key"): SpeciesField(
        "blocks", "a cultivar has its own seed stock and plants; deleting it is a decision of its own", "cultivars"
    ),
    (col.PROPAGATION_EVENTS, "species_key"): SpeciesField(
        "blocks", "the success rates are counted by species", "propagation_events"
    ),
    (col.ROOTING_PROTOCOLS, "recommended_species_keys"): SpeciesField(
        "blocks", "a protocol states what it is for", "rooting_protocols"
    ),
    (col.CARE_EVENTS, "rotation_entry.species_key"): SpeciesField(
        "blocks",
        "an entry of the crop rotation: the pause of the bed is counted from it, unless it was voided or replaced",
        "crop_rotation",
        # As rotation_history_repository reads them.
        only_if="row.voided_at == null AND row.superseded_by_key == null",
    ),
    (col.LIFECYCLE_CONFIGS, "species_key"): SpeciesField("goes", "what the species grows by (species_tree)"),
    (col.HARVEST_INDICATORS, "species_key"): SpeciesField("goes", "what the species grows by (species_tree)"),
    (col.GARDEN_PHASE_TARGETS, "species_key"): SpeciesField("goes", "a garden's targets for this species alone"),
    (col.IDENTIFICATION_REQUESTS, "results.matched_species_key"): SpeciesField(
        "cleared", "a past suggestion; empty says that the catalogue has no such species, which is true then"
    ),
    (col.ONBOARDING_STATES, "favorite_species_keys"): SpeciesField(
        "stays", "what an account chose in the wizard; a species that is gone is skipped there"
    ),
    (col.ONBOARDING_STATES, "plant_configs.species_key"): SpeciesField(
        "stays", "what an account chose in the wizard; a species that is gone is skipped there"
    ),
    (col.PHASE_SEQUENCES, "species_key"): SpeciesField(
        "stays", "a note of the platform admin on a shared row; the binding is the edge, and that goes"
    ),
    (col.EXTERNAL_MAPPINGS, "internal_key"): SpeciesField(
        "stays", "the enrichment writes one for shared species only (EnrichmentEngine)"
    ),
    (col.OVERWINTERING_PROFILE_TEMPLATES, "species_key"): SpeciesField(
        "stays", "written by the seed alone, for shared species"
    ),
    (col.REFERENCE_IMAGE_JOBS, "species_key"): SpeciesField(
        "stays", "the image search runs for shared species only (#2173)"
    ),
    (col.STARTER_KITS, "species_keys"): SpeciesField("stays", "written by the seed alone, for shared species"),
}

#: Collection -> field of the rows that cannot be stored for a species that is not there. Two that block are left out,
#: propagation events and care events: they take the species over from a plant or a past year, and what happened is
#: recorded even if the species is gone.
HELD: Final[dict[str, str]] = {
    collection: path
    for (collection, path), field in SPECIES_FIELDS.items()
    if field.decision == "blocks" and collection not in {col.PROPAGATION_EVENTS, col.CARE_EVENTS}
}

#: More than any body may take: a row that is stored must not be answered as an error because its guard ran out of time.
_HOLD_SECONDS = 30.0


def kinds_using(txn: StreamTransaction, key: str) -> dict[str, set[str]]:
    """``kind -> the gardens`` whose rows keep the species from being deleted; ``""`` stands for a shared row."""
    found: dict[str, set[str]] = {}
    for (collection, path), field in SPECIES_FIELDS.items():
        if field.decision != "blocks":
            continue
        value = f"row.{aql_field(path)}"
        named = f"@key IN {value}" if path.endswith("_keys") else f"{value} == @key"
        if field.only_if:
            named = f"{named} AND {field.only_if}"
        owners = txn.aql.execute(
            f"FOR row IN @@collection FILTER {named} RETURN DISTINCT row.tenant_key",
            bind_vars={"@collection": collection, "key": key},
        )
        for owner in cast("Cursor", owners):
            found.setdefault(field.kind, set()).add(owner or "")
    return found


def clear_matches(txn: StreamTransaction, key: str) -> None:
    """Empty the field of every recognition that suggested the species (``cleared`` above)."""
    txn.aql.execute(
        """
        FOR request IN @@requests
          FILTER @key IN request.results[*].matched_species_key
          UPDATE request WITH {
            results: (FOR r IN request.results
              RETURN r.matched_species_key == @key ? MERGE(r, { matched_species_key: null }) : r)
          } IN @@requests
        """,
        bind_vars={"@requests": col.IDENTIFICATION_REQUESTS, "key": key},
    )


def _missing(txn: StreamTransaction, keys: set[str]) -> list[str]:
    cursor = txn.aql.execute(
        "FOR key IN @keys FILTER DOCUMENT(@species, key) == null SORT key RETURN key",
        bind_vars={"species": col.SPECIES, "keys": sorted(keys)},
    )
    return list(cast("Cursor", cursor))


@contextmanager
def holding_species(db: StandardDatabase | StreamTransaction, keys: Iterable[str | None]) -> Iterator[None]:
    """Keep the species from being deleted until the body has stored what names them.

    In an open transaction only their existence is checked; ``species`` has to be declared as written there.

    Raises:
        NotFoundError: one of the species is not there.
        WriteConflictError: a deletion held the lock for the whole wait.
    """
    wanted = {key for key in keys if key}
    if not wanted:
        yield
        return
    with (
        lock_timeout_as_conflict("Species"),
        stream_transaction(db, write=[col.SPECIES], entity="Species", time_budget_seconds=_HOLD_SECONDS) as txn,
    ):
        if missing := _missing(txn, wanted):
            raise NotFoundError("Species", missing[0])
        yield


def _named(path: str, row: Mapping[str, Any] | None) -> set[str]:
    value = (row or {}).get(path)
    return {value} if isinstance(value, str) and value else set(value or ())


def write_holding_species(
    db: StandardDatabase, collection: str, data: dict[str, Any], write: Callable[[], Any], *, key: str | None
) -> Any:
    """Run ``write``; a row of :data:`HELD` is stored only while the species it names are there.

    An edit that names none the stored row does not name already needs no lock: that row keeps its species, and one
    whose species is gone since (before #3505) has to stay editable.
    """
    path = HELD.get(collection)
    added = _named(path, data) if path else set()
    if path and added and key:
        added -= _named(path, get_document(db.collection(collection), key))
    if not added:
        return write()
    with holding_species(db, added):
        return write()
