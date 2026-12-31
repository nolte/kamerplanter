"""#3456: a starter kit warns when a plant in it is called toxic, and never promises safety nobody has shown.

The warning needs less proof than a seeded toxicity value: the fact sheet is enough (REQ-020). A promise of safety needs
all three groups of every species seeded as "not toxic". The kits have no write path but the seed (no API or service
caller), so the seed keeps every stored kit equal to the file.
"""

from __future__ import annotations

import re
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.domain.calculators.scientific_name import normalize_scientific_name
from app.migrations import seed_starter_kits
from app.migrations.yaml_loader import load_yaml
from tests.unit.migrations.test_fact_sheet_toxicity_reaches_the_seeds import _seeded, _sheets

_PROMISE = re.compile(
    r"pet[\s_-]?friendly|haustierfreundlich|tierfreundlich|kinderfreundlich|child[\s_-]?friendly|\bsafe\b|\bsicher\b"
    r"|ungiftig|nicht giftig|non[\s-]?toxic|not toxic|unbedenklich|harmlos|harmless",
    re.IGNORECASE,
)


def _kits() -> dict[str, dict[str, Any]]:
    return {kit["kit_id"]: kit for kit in load_yaml("starter_kits.yaml")["starter_kits"]}


def _shown(kit: dict[str, Any]) -> str:
    """Every text of a kit a person or an agent reads. The key is an identifier and stays."""
    return " | ".join([*kit["name_i18n"].values(), *kit["description_i18n"].values(), kit["icon"], *kit["tags"]])


@pytest.mark.parametrize("kit_id", sorted(_kits()))
def test_a_kit_with_a_plant_called_toxic_warns(kit_id: str) -> None:
    kit, sheets, (_, stated) = _kits()[kit_id], _sheets(), _seeded()
    toxic = []
    for name in map(normalize_scientific_name, kit["species_names"]):
        value = stated.get(name)
        seeded = value is not None and True in (value.is_toxic_cats, value.is_toxic_dogs, value.is_toxic_children)
        if seeded or sheets[name] & {"cats", "dogs", "children"}:
            toxic.append(name)
    assert kit["toxicity_warning"] or not toxic, f"{kit_id} holds {toxic} and carries no warning"


@pytest.mark.parametrize("kit_id", sorted(_kits()))
def test_a_kit_promises_safety_only_with_every_group_cleared(kit_id: str) -> None:
    kit, (_, stated) = _kits()[kit_id], _seeded()
    promise = _PROMISE.search(_shown(kit))
    if promise is None:
        return
    for name in map(normalize_scientific_name, kit["species_names"]):
        value = stated.get(name)
        groups = None if value is None else (value.is_toxic_cats, value.is_toxic_dogs, value.is_toxic_children)
        assert groups == (False, False, False), f"{kit_id} promises '{promise.group()}', but {name} is {groups}"


@pytest.mark.parametrize("text", ["Pet-Friendly Houseplants", "sicher für Katzen und Hunde", "pet_friendly", "safe"])
def test_a_promise_is_recognised(text: str) -> None:
    assert _PROMISE.search(text)


def _seed(monkeypatch: pytest.MonkeyPatch, stored: list[dict[str, Any]]) -> MagicMock:
    """Run the kit seed over *stored*; returns the collection the updates go to."""
    db, repo = MagicMock(), MagicMock()
    repo.find_by_field.side_effect = lambda _field, kit_id: [kit for kit in stored if kit["kit_id"] == kit_id]
    monkeypatch.setattr(seed_starter_kits, "get_db", lambda: db)
    monkeypatch.setattr(seed_starter_kits, "BaseArangoRepository", lambda *_a, **_k: repo)
    names = {name for kit in _kits().values() for name in kit["species_names"]}
    monkeypatch.setattr(seed_starter_kits, "load_species_key_map", lambda _db: {name: f"sp:{name}" for name in names})
    seed_starter_kits.run_seed_starter_kits()
    return db.collection.return_value


def _as_stored(kit: dict[str, Any], **changed: Any) -> dict[str, Any]:
    fields = {k: v for k, v in kit.items() if k != "species_names"}
    return {"_key": kit["kit_id"], **fields, "species_keys": [f"sp:{n}" for n in kit["species_names"]], **changed}


def test_a_stored_kit_gets_the_warning_and_the_texts_of_the_file(monkeypatch: pytest.MonkeyPatch) -> None:
    kits = _kits()
    pets = "zimmerpflanzen-haustierfreundlich"
    old = {"name_i18n": {"de": "Haustierfreundliche Zimmerpflanzen"}, "tags": ["safe"]}
    changed = {"balkon-tomaten": {"toxicity_warning": False}, pets: old}
    stored = [_as_stored(kit, **changed.get(kit_id, {})) for kit_id, kit in kits.items()]

    writes = {c.args[0]["_key"]: c.args[0] for c in _seed(monkeypatch, stored).update.call_args_list}

    assert writes == {
        "balkon-tomaten": {"_key": "balkon-tomaten", "toxicity_warning": True},
        pets: {"_key": pets, "name_i18n": kits[pets]["name_i18n"], "tags": kits[pets]["tags"]},
    }


def test_an_unchanged_kit_is_not_written(monkeypatch: pytest.MonkeyPatch) -> None:
    stored = [_as_stored(kit) for kit in _kits().values()]
    assert _seed(monkeypatch, stored).update.call_args_list == []
