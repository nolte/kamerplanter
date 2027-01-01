"""One shared row per catalogue a garden archive may name (F-56, #3393), and the archive lines that name them."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from app.domain.engines.tenant_catalogue_names import CatalogueNamer, SharedRows

type Rows = dict[str, dict[str, dict[str, Any]]]


def shared_rows() -> Rows:
    """``collection -> key -> row``: every catalogue of ``CATALOGUE_KEYS``, each row with the parents it needs."""
    rows: dict[str, dict[str, Any]] = {
        "species/sp-known": {"scientific_name": "Solanum lycopersicum"},
        "cultivars/cv": {"species_key": "sp-known", "name": "Matina"},
        "botanical_families/fam": {"name": "Solanaceae"},
        "pests/pest": {"scientific_name": "Tetranychus urticae"},
        "diseases/disease": {"scientific_name": "Botrytis cinerea"},
        "treatments/treatment": {"name": "Neem oil"},
        "beneficials/beneficial": {"slug": "phytoseiulus-persimilis"},
        "fertilizers/fert": {"product_name": "CalMag", "brand": "Acme"},
        "substrates/sub": {"type": "coco", "brand": "Acme", "name_de": "Kokos"},
        "activities/activity": {"name": "Topping"},
        "phase_definitions/pd": {"name": "vegetative"},
        "phase_sequences/seq": {"name": "Annual"},
        "phase_sequence_entries/pse-1": {"phase_sequence_key": "seq", "phase_definition_key": "pd"},
        "lifecycle_configs/lc": {"species_key": "sp-known"},
        "growth_phases/gp": {"lifecycle_key": "lc", "name": "vegetative"},
        "nutrient_plans/np": {"name": "Tomato on coco"},
        "workflow_templates/wt": {"name": "Tomato care"},
        "workflow_phases/wp": {"workflow_template_key": "wt", "name": "Spring"},
        "task_templates/tt": {"workflow_template_key": "wt", "workflow_phase_key": "wp", "name": "Prune"},
        "harvest_indicators/hi": {"species_key": "sp-known", "indicator_type": "color", "measurement_unit": "%"},
        "location_types/4711": {"name": "Cold frame"},
        "bed_templates/sys_bed_2x1": {"name": "Bed 2x1"},
        "fish_species/tilapia": {"common_name": "Tilapia"},
        "hardiness_zones/7b": {"zone": "7b"},
        "overwintering_profile_templates/dahlia": {"name": "Dahlia"},
        "starter_kits/kit": {"kit_id": "balcony"},
        "external_sources/gbif": {"source_key": "gbif"},
    }
    found: Rows = {}
    for number, (row_id, fields) in enumerate(rows.items()):
        collection, key = row_id.split("/")
        found.setdefault(collection, {})[key] = {
            "_key": key,
            "created_at": f"2026-01-01T00:00:00.{number:06d}+00:00",
            **fields,
        }
    return found


def reader(rows: Rows) -> SharedRows:
    return SharedRows(lambda collection: rows.get(collection, {}).values())


def lines(rows: Rows, ids: Iterable[str] | None = None) -> list[dict[str, Any]]:
    """The ``catalogue.jsonl`` an installation holding *rows* writes for *ids* (all of them when omitted)."""
    namer = CatalogueNamer(reader(rows), granted=lambda _collection, _key: None, own=lambda _collection, _key: False)
    for row_id in ids if ids is not None else [f"{name}/{key}" for name, held in rows.items() for key in held]:
        collection, key = row_id.split("/")
        namer.add([collection], key)
    return [entry.model_dump(mode="json") for entry in namer.entries]
