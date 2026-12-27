"""Assert the REQ-003 E4 engine branch is activated by seed data.

The engine logic for E4 (``growth_determinacy`` suppresses auto-advance out of a
productive phase for indeterminate species) is implemented and unit-tested
elsewhere. This module guards that seed data actually *activates* that branch —
otherwise it can never fire in production. Premature bolting (E6) is guarded in
``test_no_trigger_leads_to_premature_bolting.py``.

The checks are performed at the seed-data + loader level without touching the
database: the override map is fed through the exact model construction the
loaders use.
"""

from __future__ import annotations

from pathlib import Path

import yaml

import app.migrations
from app.common.enums import GrowthDeterminacy
from app.domain.models.lifecycle import LifecycleConfig

_SEED = Path(app.migrations.__file__).parent / "seed_data"

# Spec-named indeterminate species (REQ-003 E4). Only those actually carrying a
# lifecycle seed are asserted here.
_EXPECTED_INDETERMINATE = {
    "Solanum lycopersicum",
    "Capsicum annuum",
    "Cucumis sativus",
}


def _lifecycle_overrides() -> dict[str, dict]:
    data = yaml.safe_load((_SEED / "species.yaml").read_text()) or {}
    return data.get("lifecycle_overrides", {}) or {}


# ── E4: growth_determinacy activation ────────────────────────────────────────


def test_expected_species_marked_indeterminate_in_overrides() -> None:
    overrides = _lifecycle_overrides()
    for species in _EXPECTED_INDETERMINATE:
        assert species in overrides, f"{species} missing a lifecycle_overrides entry"
        assert overrides[species].get("growth_determinacy") == "indeterminate", (
            f"{species} is not marked growth_determinacy=indeterminate"
        )


def test_override_determinacy_builds_indeterminate_lifecycle() -> None:
    """The override value flows into a valid LifecycleConfig with the enum set —
    this is exactly what the seed loaders construct."""
    overrides = _lifecycle_overrides()
    for species in _EXPECTED_INDETERMINATE:
        determinacy = overrides[species].get("growth_determinacy")
        lc = LifecycleConfig(
            species_key="dummy",
            growth_determinacy=GrowthDeterminacy(determinacy) if determinacy else None,
        )
        assert lc.growth_determinacy is GrowthDeterminacy.INDETERMINATE


def test_determinacy_not_mass_annotated() -> None:
    """Guard against over-annotation: determinacy is only set where intended."""
    overrides = _lifecycle_overrides()
    annotated = {name for name, ov in overrides.items() if ov.get("growth_determinacy")}
    assert annotated == _EXPECTED_INDETERMINATE, (
        f"unexpected growth_determinacy annotations: {annotated ^ _EXPECTED_INDETERMINATE}"
    )
