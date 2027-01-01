"""REQ-055 PS-SOC-070, F-40 — a list of terms the operator names and nobody can read stops the start of the API."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app import main
from app.common.dependencies import get_social_blocklist
from app.config.settings import settings


@pytest.fixture(autouse=True)
def _before_the_list_is_read(monkeypatch: pytest.MonkeyPatch):
    for name in ("setup_logging", "get_connection", "ensure_collections", "record_client_event_indexes"):
        monkeypatch.setattr(main, name, MagicMock())
    monkeypatch.setattr(main, "get_soil_hazard_knowledge_source", MagicMock())
    monkeypatch.setattr(main, "enforce_default_secret_gate", MagicMock(return_value=[]))
    monkeypatch.setattr("app.migrations.framework.runner.run_pending_migrations", MagicMock())
    monkeypatch.setattr("app.migrations.seeds.registry.run_seeds", MagicMock())
    get_social_blocklist.cache_clear()
    yield
    get_social_blocklist.cache_clear()


async def test_the_api_does_not_start_without_the_list_it_was_given(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "social_blocklist_file", str(tmp_path / "gone.txt"))
    with pytest.raises(FileNotFoundError):
        async with main.lifespan(main.app):
            pytest.fail("the API started")


def test_the_services_get_the_terms_of_the_file(monkeypatch, tmp_path) -> None:
    file = tmp_path / "terms.txt"
    file.write_text("Gewinnspiel\n", encoding="utf-8")
    monkeypatch.setattr(settings, "social_blocklist_file", str(file))
    assert get_social_blocklist().occur_in("Ein Gewinnspiel!")
