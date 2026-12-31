"""What names a shared catalogue row: one declaration per catalogue, one comparison rule (F-55, #3393).

A key of ArangoDB says nothing outside the installation that assigned it. :data:`NATURAL_KEYS` declares, for the
catalogues that had no unique name, the fields that name a shared row instead. The same declaration drives

* the refusal of a second shared row with the same name and the unique index behind it (``data_access/arango/
  catalogue_identity.py``), over the stored :data:`IDENTITY_FIELD`,
* the list of existing duplicates of the platform administration,
* migration v0124, and
* the seed loaders (:func:`comparison_key`).

A row a garden owns has no identity here: gardens may use a name as often as they like.
"""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

#: Stored on shared rows only: :func:`shared_identity` of the row. A sparse unique index spans it.
IDENTITY_FIELD = "catalogue_identity"

#: Stored on rows a seed file ships: the name the file states, which stays when the platform admin renames the row.
SHIPPED_FIELD = "shipped_as"

#: ``(collection, key) -> document``: how :func:`shared_identity` reads the rows a row refers to.
Load = Callable[[str, str], Mapping[str, Any] | None]


@dataclass(frozen=True)
class KeyPart:
    """One field of a natural key."""

    field: str
    #: The collection whose key the field holds; ``None`` for a text or an enum value of the row itself.
    refers_to: str | None = None
    #: ``(field, collection)`` of the parent row that carries :attr:`field`; ``None`` when the row does.
    through: tuple[str, str] | None = None


@dataclass(frozen=True)
class NaturalKey:
    """The fields that name a shared row of one catalogue, and how a duplicate of it is resolved."""

    parts: tuple[KeyPart, ...]
    #: ``rename``: the platform admin gives the row another name. ``remove``: the row has no name of its own to change.
    resolved_by: Literal["rename", "remove"]
    #: The name the platform admin changes.
    name_field: str | None = None
    #: The fields a row is named by; one that has none of them filled has no identity. Empty: named by references only.
    named_by: tuple[str, ...] = ()
    #: Whether the row carries its own ``tenant_key`` (a hybrid catalogue).
    carries_tenant: bool = False
    #: ``(field, collection)`` steps to the row that owns this one. A row below a garden's row is the garden's.
    owner_through: tuple[tuple[str, str], ...] = ()


_SPECIES = KeyPart("species_key", refers_to="species")
_BY_NAME = ("name",)

NATURAL_KEYS: dict[str, NaturalKey] = {
    "cultivars": NaturalKey(
        parts=(_SPECIES, KeyPart("name")),
        resolved_by="rename",
        name_field="name",
        named_by=_BY_NAME,
        carries_tenant=True,
        owner_through=(("species_key", "species"),),
    ),
    "substrates": NaturalKey(
        parts=(KeyPart("type"), KeyPart("brand"), KeyPart("name_de")),
        resolved_by="rename",
        name_field="name_de",
        named_by=("brand", "name_de"),
        carries_tenant=True,
    ),
    "phase_sequences": NaturalKey(parts=(KeyPart("name"),), resolved_by="rename", name_field="name", named_by=_BY_NAME),
    "phase_sequence_entries": NaturalKey(
        parts=(
            KeyPart("phase_sequence_key", refers_to="phase_sequences"),
            KeyPart("phase_definition_key", refers_to="phase_definitions"),
        ),
        resolved_by="remove",
    ),
    "lifecycle_configs": NaturalKey(
        parts=(_SPECIES,), resolved_by="remove", owner_through=(("species_key", "species"),)
    ),
    "growth_phases": NaturalKey(
        parts=(
            KeyPart("species_key", refers_to="species", through=("lifecycle_key", "lifecycle_configs")),
            KeyPart("name"),
        ),
        resolved_by="remove",
        named_by=_BY_NAME,
        owner_through=(("lifecycle_key", "lifecycle_configs"), ("species_key", "species")),
    ),
    "nutrient_plans": NaturalKey(
        parts=(KeyPart("name"),), resolved_by="rename", name_field="name", named_by=_BY_NAME, carries_tenant=True
    ),
    "workflow_phases": NaturalKey(
        parts=(KeyPart("workflow_template_key", refers_to="workflow_templates"), KeyPart("name")),
        resolved_by="rename",
        name_field="name",
        named_by=_BY_NAME,
        owner_through=(("workflow_template_key", "workflow_templates"),),
    ),
    # A template without a workflow has no identity: nothing says whose it was (F-61), so nobody can read it either.
    "task_templates": NaturalKey(
        parts=(
            KeyPart("workflow_template_key", refers_to="workflow_templates"),
            KeyPart("workflow_phase_key", refers_to="workflow_phases"),
            KeyPart("name"),
        ),
        resolved_by="rename",
        name_field="name",
        named_by=_BY_NAME,
        carries_tenant=True,
        owner_through=(("workflow_template_key", "workflow_templates"),),
    ),
}


def comparison_key(text: object) -> str:
    """How names are compared everywhere: letter case and blanks at the ends do not count."""
    return "" if text is None else unicodedata.normalize("NFC", str(text)).strip().lower()


def shared_identity(collection: str, row: Mapping[str, Any], load: Load) -> str | None:
    """The comparable natural key of a **shared** row; ``None`` for a garden's row and for one nothing names."""
    declared = NATURAL_KEYS[collection]
    if declared.carries_tenant and row.get("tenant_key"):
        return None
    if declared.named_by and not any(comparison_key(row.get(name)) for name in declared.named_by):
        return None
    owner: Mapping[str, Any] = row
    for field, parent_collection in declared.owner_through:
        parent = load(parent_collection, str(owner.get(field) or ""))
        if parent is None:
            return None
        owner = parent
    if declared.owner_through and owner.get("tenant_key"):
        return None
    values: list[str] = []
    for part in declared.parts:
        source: Mapping[str, Any] = row
        if part.through is not None:
            source = load(part.through[1], str(row.get(part.through[0]) or "")) or {}
        value = source.get(part.field)
        values.append(str(value or "") if part.refers_to else comparison_key(value))
    if not any(values):
        return None
    return json.dumps(values, ensure_ascii=False)


def _named(row: Any) -> str:
    return str(row.name)


def rows_by_seed_name[Row](rows: Iterable[Row], name_of: Callable[[Row], str] = _named) -> dict[str, Row]:
    """Shared rows by the :func:`comparison_key` of the name the code and the seed files know them by.

    That is the name they were shipped under, also after the platform admin renamed them; a row no seed file ships goes
    by its own name. Of several rows the shipped one wins, then the first.
    """
    found: dict[str, Row] = {}
    shipped: dict[str, Row] = {}
    for row in rows:
        found.setdefault(comparison_key(name_of(row)), row)
        shipped_as: str | None = getattr(row, SHIPPED_FIELD, None)
        if shipped_as:
            shipped.setdefault(comparison_key(shipped_as), row)
    return found | shipped


def describe(collection: str, row: Mapping[str, Any], load: Load) -> str:
    """A shared row as a person reads it: the names its natural key consists of, never a key."""
    names: list[str] = []
    for part in NATURAL_KEYS[collection].parts:
        source: Mapping[str, Any] = row
        if part.through is not None:
            source = load(part.through[1], str(row.get(part.through[0]) or "")) or {}
        value = source.get(part.field)
        if part.refers_to and value:
            referred = load(part.refers_to, str(value)) or {}
            value = referred.get("scientific_name") or referred.get("name")
        if value:
            text: str = str(value)
            names.append(text.strip())
    return " / ".join(names)
