"""Seed the hydro and coco nutrient plans and the products they dose (#3427).

Loads seed_data/nutrient_plans_hydro.yaml. The four plans whose text contradicts their own weeks stay in
seed_data/nutrient_plans_hydro_unverified.yaml, which nothing loads.
"""

import structlog

from app.common.dependencies import get_db, get_fertilizer_repo, get_nutrient_plan_repo
from app.migrations.seed_fertilizers import _build_fertilizer
from app.migrations.seed_nutrient_plans_ro import _build_nutrient_plan, _build_phase_entries
from app.migrations.yaml_loader import load_yaml

logger = structlog.get_logger()


def run_seed_nutrient_plans_hydro() -> None:
    """Create or converge the global hydro/coco products and plans; a tenant's own rows are never matched."""
    from app.migrations.seed_upsert_helpers import (
        global_fertilizer_keys,
        global_plan_map,
        load_species_key_map,
        resolve_plan_species_keys,
        upsert_fertilizers,
        upsert_nutrient_plan_with_entries,
    )

    data = load_yaml("nutrient_plans_hydro.yaml")
    fert_repo = get_fertilizer_repo()
    plan_repo = get_nutrient_plan_repo()

    upsert_fertilizers(fert_repo, [_build_fertilizer(f) for f in data["fertilizers"]])
    # Global products only (#2000); "CalMag" is shipped by fertilizers.yaml.
    fert_keys = global_fertilizer_keys(fert_repo)
    dosed = {
        dosage["product_name"]
        for plan in data["nutrient_plans"]
        for entry in plan["phase_entries"]
        for channel in entry["delivery_channels"]
        for dosage in channel.get("fertilizer_dosages", [])
    }
    if missing := dosed - set(fert_keys):
        # The builders skip a dosage they cannot resolve; a plan without its CalMag is worse than no plan.
        logger.warning("missing_fertilizers_for_hydro_plans", missing=sorted(missing))
        return

    species_key_map = load_species_key_map(get_db())
    existing_plan_map = global_plan_map(plan_repo)
    for raw_plan in data["nutrient_plans"]:
        plan = _build_nutrient_plan(raw_plan)
        entries = _build_phase_entries(raw_plan["phase_entries"], fert_keys)
        species_keys = resolve_plan_species_keys(
            raw_plan.get("species_names", []), species_key_map, plan_name=plan.name
        )
        upsert_nutrient_plan_with_entries(plan_repo, plan, entries, existing_plan_map, species_keys=species_keys)

    logger.info("seed_nutrient_plans_hydro_complete", plans=len(data["nutrient_plans"]))


if __name__ == "__main__":
    from app.config.logging import setup_logging

    setup_logging()
    from app.migrations.arango_setup import run_setup

    run_setup()
    run_seed_nutrient_plans_hydro()
