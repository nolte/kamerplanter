"""How the plant-info seeders fill a stored species: only what is empty, never a stored value (REQ-001).

``toxicity`` is filled group by group (#3456): a group is either known or unknown, so one known group must not keep a
sourced value for another one out.

**Correcting a shipped value needs a migration.** A stored value may be an operator's entry, and the row does not say
which it is. So a changed seed value (``false`` to ``true``, a higher ``severity``) reaches new installations only;
existing ones keep the old value until a migration rewrites it.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.common.enums import ToxicitySeverity
from app.domain.models.species import Species, Toxicity

_GROUPS = ("is_toxic_cats", "is_toxic_dogs", "is_toxic_children")


def fill_empty_fields(species: Species, updates: Mapping[str, Any]) -> bool:
    """Set every field of *updates* that *species* has no value for; returns whether anything changed."""
    changed = False
    for field, value in updates.items():
        if field == "toxicity":
            changed = fill_unknown_toxicity(species, value) or changed
            continue
        current = getattr(species, field, None)
        if current is None or current == "" or current == []:
            setattr(species, field, value)
            changed = True
    return changed


def fill_unknown_toxicity(species: Species, shipped: Toxicity | Mapping[str, Any] | None) -> bool:
    """Fill the unknown parts of the species' toxicity from the seed file; returns whether anything changed.

    ``severity: none`` is not added to a species with a toxic group: it would contradict it.
    """
    if shipped is None:
        return False
    source = Toxicity.model_validate(shipped)
    if source.states_nothing:
        return False
    if species.toxicity is None:
        species.toxicity = source
        return True
    stored = species.toxicity
    updates: dict[str, Any] = {
        field: getattr(source, field)
        for field in (*_GROUPS, "severity", "toxic_parts", "toxic_compounds")
        if getattr(stored, field) in (None, []) and getattr(source, field) not in (None, [])
    }
    toxic = any(updates.get(group, getattr(stored, group)) is True for group in _GROUPS)
    if toxic and updates.get("severity") is ToxicitySeverity.NONE:
        del updates["severity"]
    if not updates:
        return False
    species.toxicity = stored.model_copy(update=updates)
    return True


def keep_known_toxicity(shipped: Species, stored: Species) -> None:
    """Let a full write of *shipped* over *stored* follow the same rule: known parts stay, unknown ones are filled.

    Without it, the entry's empty ``toxic_parts`` and its groups would replace what an operator entered, on every start.
    """
    merged = stored.model_copy()
    fill_unknown_toxicity(merged, shipped.toxicity)
    shipped.toxicity = merged.toxicity
