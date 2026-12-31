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
    #: Whether :func:`describe` says it; not for an enum value, which is a word of the code.
    spoken: bool = True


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
        parts=(KeyPart("type", spoken=False), KeyPart("brand"), KeyPart("name_de")),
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


class SeedRows[Row]:
    """The shared rows of one catalogue as the code and the seed files look for them: by the name in the seed file.

    Two questions, because the answers differ. :meth:`shipped` is the row a seed loader wrote and may write again;
    :meth:`linked` is the row a seed or the code refers to by that name. Everything else that stands for the name is
    **someone's own entry**: a shipped row a person renamed, letter case included, from then on, and a row that has
    the name in another spelling or took it over in a rename. It holds the name, so no second one is shipped, and it
    is linked - but no loader writes it, or writes or deletes what belongs to it (F-55, #3393).
    """

    def __init__(
        self,
        rows: Iterable[Row],
        name_of: Callable[[Row], str] = _named,
        folded: Callable[[str], str] = comparison_key,
    ) -> None:
        self._name_of = name_of
        self._folded = folded
        self._marked: dict[str, Row] = {}
        self._renamed: set[str] = set()
        self._exact: dict[str, Row] = {}
        self._holders: dict[str, Row] = {}
        for row in rows:
            self.add(row)

    def add(self, row: Row) -> None:
        """Take in a row; of several rows of one name the first counts."""
        name = self._name_of(row)
        shipped_as: str | None = getattr(row, SHIPPED_FIELD, None)
        if shipped_as:
            place = self._folded(shipped_as)
            if place not in self._marked:
                self._marked[place] = row
                if name != shipped_as:
                    self._renamed.add(place)
        else:
            self._exact.setdefault(name, row)
        self._holders.setdefault(self._folded(name), row)

    def shipped(self, name: str) -> Row | None:
        """The row a loader may write for ``name``; a row from before the mark is known by its exact name."""
        place = self._folded(name)
        if place in self._renamed:
            return None
        return self._marked.get(place) or self._exact.get(name)

    def marked(self, name: str) -> Row | None:
        """The row that was shipped as ``name``, whatever it is called now."""
        return self._marked.get(self._folded(name))

    def linked(self, name: str) -> Row | None:
        """The row ``name`` stands for: the one shipped as it, also after a rename, else the entry that holds it."""
        return self.marked(name) or self._exact.get(name) or self._holders.get(self._folded(name))


@dataclass(frozen=True)
class SpokenPart:
    """One name of a natural key: as stored, and the display names of a row that has some beside it.

    The server words nothing: the client picks by its language, as for every phase (#2889). ``display_name_de`` is
    empty where the catalogue holds none. A name the platform admin can change has no display name here: what clashes
    is the name itself.
    """

    code: str
    display_name: str = ""
    display_name_de: str = ""


def spoken_parts(collection: str, row: Mapping[str, Any], load: Load) -> list[SpokenPart]:
    """A shared row as a person knows it: the names its natural key consists of, never a key."""
    declared = NATURAL_KEYS[collection]
    parts: list[SpokenPart] = []
    for part in declared.parts:
        if not part.spoken:
            continue
        source: Mapping[str, Any] = row
        if part.through is not None:
            source = load(part.through[1], str(row.get(part.through[0]) or "")) or {}
        named, value = source, source.get(part.field)
        if part.refers_to and value:
            named = load(part.refers_to, str(value)) or {}
            value = named.get("scientific_name") or named.get("name")
        if not value:
            continue
        code: str = str(value)
        # Only a row called by its ``name`` has a display name of its own; a species is called by its botanical one.
        shown = named if declared.resolved_by == "remove" and named.get("name") == value else {}
        parts += [
            SpokenPart(code.strip(), str(shown.get("display_name") or ""), str(shown.get("display_name_de") or ""))
        ]
    return parts


def describe(parts: Iterable[SpokenPart]) -> str:
    """The stored names in one string."""
    return " / ".join(part.code for part in parts)
