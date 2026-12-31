"""F-55: the card of duplicated catalogue entries has a word for everything the list can send.

The list sends the fields in which entries differ, whatever they are, so the labels follow the models: a new field of a
catalogue model needs a label in German and English, an enum field also the translations of its values.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from enum import Enum
from pathlib import Path
from typing import Any, get_args

import pytest
import yaml
from pydantic import BaseModel

from app.data_access.arango.catalogue_duplicate_repository import _compared
from app.data_access.arango.collection_entity_names import COLLECTION_ENTITY_MODELS
from app.domain.engines.catalogue_identity import CATALOGUE_KEYS, NATURAL_KEYS
from app.domain.models.tenant_export import CatalogueRefusalReason
from tests.support.repo_scripts import find_repo_root

ROOT = find_repo_root(Path(__file__).resolve())
if ROOT is None:  # pragma: no cover - only outside a full checkout
    pytest.skip("checkout root not found", allow_module_level=True)

FRONTEND = ROOT / "src/frontend/src"
SPOKEN = json.loads((FRONTEND / "components/admin/catalogueEntryFields.json").read_text(encoding="utf-8"))
LANGUAGES = ("de", "en")


def _types(annotation: Any) -> Iterator[Any]:
    yield annotation
    for part in get_args(annotation):
        yield from _types(part)


def _fields(model: type[BaseModel]) -> Iterator[tuple[str, Any]]:
    """Every field that can appear, also those of an object inside a field."""
    for name, declared in model.model_fields.items():
        if name == "key" or not _compared(name):
            continue
        yield name, declared.annotation
        for part in _types(declared.annotation):
            if isinstance(part, type) and issubclass(part, BaseModel):
                yield from _fields(part)


FIELDS = sorted({name for c in NATURAL_KEYS for name, _ in _fields(COLLECTION_ENTITY_MODELS[c])})
ENUMS = sorted(
    {
        (name, part)
        for c in NATURAL_KEYS
        for name, annotation in _fields(COLLECTION_ENTITY_MODELS[c])
        for part in _types(annotation)
        if isinstance(part, type) and issubclass(part, Enum)
    },
    key=lambda pair: (pair[0], pair[1].__name__),
)


def _translations(language: str) -> dict[str, Any]:
    folder = FRONTEND / "i18n/locales" / language
    merged: dict[str, Any] = {}
    for name in ("enums", "pages"):
        merged |= json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
    return merged


def _at(translations: dict[str, Any], path: str) -> dict[str, Any]:
    for segment in path.split("."):
        translations = translations.get(segment, {})
    return translations


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_field_that_can_differ_has_a_label(language: str) -> None:
    labels = _at(_translations(language), "pages.catalogueDuplicates.fields")

    assert [name for name in FIELDS if not labels.get(name)] == []
    assert sorted(set(labels) - set(FIELDS) - {"other"}) == [], "a label for a field no model has"
    assert [name for name, label in labels.items() if "_" in label] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_enum_value_that_can_differ_has_a_translation(language: str) -> None:
    translations = _translations(language)
    missing = [
        f"{name}: {member.value}"
        for name, enum in ENUMS
        for member in enum
        if member.value not in _at(translations, SPOKEN["values"].get(name, "nowhere"))
    ]

    assert ENUMS
    assert missing == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_shipped_substrate_material_has_a_translation(language: str) -> None:
    seeds = yaml.safe_load((ROOT / "src/backend/app/migrations/seed_data/substrates.yaml").read_text(encoding="utf-8"))
    materials = {name for row in seeds["substrates"] for name in row.get("composition") or {}}
    known = _at(_translations(language), SPOKEN["keys"]["composition"])

    assert materials
    assert sorted(materials - set(known)) == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_catalogue_an_archive_may_name_has_a_word(language: str) -> None:
    """F-56: an export or import that names an entry says what it is; ``other`` is for a catalogue from elsewhere."""
    kinds = _translations(language)["enums"]["catalogueEntryKind"]
    assert kinds.keys() == {*CATALOGUE_KEYS, "other"}
    assert all(kinds.values())


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_reason_of_a_refused_entry_has_its_texts(language: str) -> None:
    texts = _translations(language)
    reasons = set(get_args(CatalogueRefusalReason.__value__))
    assert texts["enums"]["catalogueRefusalReason"].keys() == reasons
    assert texts["pages"]["tenantImports"]["status"]["catalogueAdvice"].keys() == reasons
    assert texts["pages"]["tenants"]["export"]["notes"]["reason"].keys() == reasons
