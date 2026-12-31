"""v0121 (#3456): which stored "not toxic" the migration keeps. The AQL runs in ``tests/integration``."""

from __future__ import annotations

import pytest

from app.domain.calculators.scientific_name import normalize_scientific_name
from app.migrations import seed_adventskalender, seed_plant_info, seed_plant_info_extended
from app.migrations.versions.v0121_toxicity_unknown import ToxicityUnknownMigration, migration
from app.migrations.yaml_loader import load_yaml

#: Species whose shipped "not toxic" was corrected after v0121. The frozen table stays as it was applied; name the
#: species here instead.
CORRECTED_SINCE: frozenset[str] = frozenset({"cornus mas"})


def _shipped_all_clear() -> dict[str, tuple[str, ...]]:
    sources = [
        ("plant_info.yaml", seed_plant_info),
        *((name, seed_plant_info_extended) for name in seed_plant_info_extended.YAML_FILES),
        ("adventskalender.yaml", seed_adventskalender),
    ]
    shipped: dict[str, tuple[str, ...]] = {}
    for filename, seeder in sources:
        data = load_yaml(filename)
        stated = [(s.scientific_name, s.toxicity) for s in seeder._build_species(data)]
        stated += [(name, fields.get("toxicity")) for name, fields in seeder._build_enrichment(data).items()]
        for name, toxicity in stated:
            groups = tuple(g for g in migration.GROUPS if getattr(toxicity, g, None) is False)
            if groups:
                shipped[normalize_scientific_name(name)] = groups
    return shipped


def test_every_supported_value_is_one_the_seeds_state() -> None:
    shipped = _shipped_all_clear()
    assert len(ToxicityUnknownMigration.SUPPORTED) == 20
    unsourced = {
        name: groups
        for name, groups in ToxicityUnknownMigration.SUPPORTED.items()
        if name not in CORRECTED_SINCE and shipped.get(name) != groups
    }
    assert not unsourced, f"v0121 keeps a 'not toxic' the seed files do not state: {unsourced}"


@pytest.mark.parametrize(
    ("name", "stored", "made_unknown"),
    [
        ("adiantum raddianum", (False, False, False), ()),
        # The seed says "mildly irritant sap" beside its "not toxic": no support.
        ("aphelandra squarrosa", (False, False, False), ("is_toxic_cats", "is_toxic_dogs", "is_toxic_children")),
        ("allium cepa", (True, True, False), ()),
        ("allium cepa", (False, True, False), ("is_toxic_cats",)),
        ("aloe vera", (True, True, False), ("is_toxic_children",)),
        ("hedera helix", (False, False, False), ("is_toxic_cats", "is_toxic_dogs", "is_toxic_children")),
        ("hedera helix", (True, None, None), ()),
        (None, (False, None, None), ("is_toxic_cats",)),
    ],
)
def test_the_rule(name: str | None, stored: tuple[bool | None, ...], made_unknown: tuple[str, ...]) -> None:
    toxicity = dict(zip(migration.GROUPS, stored, strict=True))
    assert migration.unsupported(name, toxicity) == made_unknown


def test_it_declares_its_way_back() -> None:
    assert (migration.version, migration.reversible) == ("0121", True)
