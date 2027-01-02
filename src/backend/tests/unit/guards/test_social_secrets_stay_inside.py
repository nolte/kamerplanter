"""REQ-055 PS-SEC-002, PS-ACC-050, PS-AP-010 (F-46) — where a secret of a linked account must not turn up.

What the guard does not see: a secret under a harmless name, and a model outside ``app/api/v1/social``.
"""

from __future__ import annotations

import ast
import importlib
import inspect
import pkgutil
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel

import app.api.v1.social as social_api
from app.config.settings import Settings
from app.data_access.external.registration import register_external_adapters
from app.domain.models.social_connection import SocialConnection, SocialProviderApp
from app.domain.services.social_provider_registry import SocialProviderRegistry

_APP = Path(__file__).parents[3] / "app"
_SECRET = re.compile(r"token|secret|encrypted|password|client_id", re.IGNORECASE)


def _answers() -> set[type[BaseModel]]:
    modules = [
        importlib.import_module(f"{social_api.__name__}.{found.name}")
        for found in pkgutil.iter_modules(social_api.__path__)
    ]
    return {
        model
        for module in modules
        for name, model in inspect.getmembers(module, inspect.isclass)
        if name.endswith("Response") and issubclass(model, BaseModel)
    }


def _names(schema: Any) -> set[str]:
    """Every field of a model and of all models in it."""
    if isinstance(schema, list):
        return {name for item in schema for name in _names(item)}
    if not isinstance(schema, dict):
        return set()
    return set(schema.get("properties", {})) | {name for item in schema.values() for name in _names(item)}


def test_no_answer_about_linked_accounts_has_a_field_for_a_secret() -> None:
    answers = _answers()
    assert {"SocialConnectionResponse", "SocialProvidersResponse"} <= {model.__name__ for model in answers}
    found = {
        (model.__name__, name)
        for model in answers
        for name in _names(model.model_json_schema())
        if _SECRET.search(name)
    }
    assert found == set()


def test_the_guard_sees_the_fields_of_the_stored_models() -> None:
    """Were one of them ever an answer, the guard above would say so."""
    for model in (SocialConnection, SocialProviderApp):
        assert [name for name in _names(model.model_json_schema()) if _SECRET.search(name)]


def test_nothing_of_a_linked_account_is_written_to_the_system_settings() -> None:
    """The services and repositories of linked accounts do not know that collection, and it has no field for them."""
    files = [path for path in _APP.rglob("*.py") if "social" in path.name and "versions" not in path.parts]
    assert len(files) > 8
    for path in files:
        names = {n.id for n in ast.walk(ast.parse(path.read_text())) if isinstance(n, ast.Name)} | {
            n.attr for n in ast.walk(ast.parse(path.read_text())) if isinstance(n, ast.Attribute)
        }
        assert not names & {"SYSTEM_SETTINGS", "SystemSettings", "ISystemSettingsRepository"}, path
    stored = importlib.import_module("app.domain.models.system_settings")
    fields = {
        name
        for _, model in inspect.getmembers(stored, inspect.isclass)
        if issubclass(model, BaseModel)
        for name in model.model_fields
    }
    assert fields
    assert [name for name in fields if "social" in name or "mastodon" in name] == []


def test_the_service_of_the_tests_is_in_no_installation() -> None:
    register_external_adapters()
    asked: list[Any] = []
    for names in ("fake", "fake,mastodon", Settings.model_fields["social_providers"].default):
        available = SocialProviderRegistry.available(asked.append, enabled=True, names=names)
        assert "fake" not in available
    trees = [ast.parse(path.read_text()) for path in _APP.rglob("*.py")]
    nodes = [node for tree in trees for node in ast.walk(tree)]
    assert "FakeSocialProvider" not in {node.name for node in nodes if isinstance(node, ast.ClassDef)}
    assert [n.module for n in nodes if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("tests")] == []
