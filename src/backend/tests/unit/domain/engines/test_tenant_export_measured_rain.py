"""F-28 acceptance-9 — the tenant archive carries the rain bindings, never the grants.

The bound Home Assistant entity ids of a site's weather source travel with the tenant export
(full restore, R-19); the per-tenant entity grants (``tenant_ha_entity_grants``) do not. An
archive written before F-28 (no ``precipitation_yesterday_entity``) and one written after it
both pass the import's model check, and the binding reaches the target tenant unchanged — it
is then inert until a platform admin grants it (the fetch side is pinned in
``tests/unit/tasks/test_weather_tasks_measured_rain.py``).
"""

from __future__ import annotations

import json
from itertools import count

import pytest

from app.domain.engines.tenant_export_engine import TenantExportEngine, archive_document
from app.domain.engines.tenant_import_engine import TenantImportEngine
from app.domain.models.tenant_export import TenantArchive

SOURCE, TARGET = "ten-src", "ten-new"


def _weather_config(*, with_yesterday: bool) -> dict:
    mapping = {"precipitation_entity": "sensor.rain_today", "temp_current_entity": "sensor.outside"}
    if with_yesterday:
        mapping["precipitation_yesterday_entity"] = "sensor.rain_yesterday"
    return {
        "_key": "w1",
        "_rev": "r1",
        "site_key": "s1",
        "tenant_key": SOURCE,
        "enabled": True,
        "sources": [
            {
                "source_name": "ha_weather",
                "kind": "home_assistant",
                "enabled": True,
                "config": {"mode": "sensor_mapping", "weather_entity_id": None, "sensor_mapping": mapping},
            },
            {"source_name": "open-meteo", "kind": "public", "enabled": True, "config": None},
        ],
    }


class TestExportScope:
    def test_the_entity_ids_of_the_weather_source_are_exported(self) -> None:
        exported = archive_document(_weather_config(with_yesterday=True), collection="weather_source_configs")

        text = json.dumps(exported)
        for entity_id in ("sensor.rain_today", "sensor.rain_yesterday", "sensor.outside"):
            assert entity_id in text

    def test_the_grants_are_not_exported(self) -> None:
        assert "tenant_ha_entity_grants" in TenantExportEngine.EXCLUDED
        assert "weather_source_configs" not in TenantExportEngine.EXCLUDED
        assert "tenant_ha_entity_grants" not in {entry.collection for entry in TenantExportEngine.exported_entries()}


class TestImport:
    @pytest.mark.parametrize("with_yesterday", [False, True], ids=["archive-before-f28", "archive-after-f28"])
    def test_the_binding_is_imported_unchanged_under_the_target_tenant(self, with_yesterday: bool) -> None:
        exported = archive_document(_weather_config(with_yesterday=with_yesterday), collection="weather_source_configs")
        archive = TenantArchive(
            format="kamerplanter-tenant-export/1",
            source_tenant_key=SOURCE,
            tenant={"name": "Garden", "slug": "garden", "settings": {}},
            collections={
                "sites": [{"_key": "s1", "tenant_key": SOURCE, "name": "Beet", "type": "outdoor"}],
                "weather_source_configs": [exported],
            },
            edges={},
        )
        keys = count(1)
        engine = TenantImportEngine(
            archive, target_tenant_key=TARGET, member_accounts={}, key_factory=lambda: f"new-{next(keys)}"
        )

        TenantImportEngine.validate_structure(archive)
        engine.validate_documents()
        engine.validate_models(existing_global=set())
        written = engine.remap_document("weather_source_configs", exported, existing_global=set())

        assert written["tenant_key"] == TARGET
        mapping = written["sources"][0]["config"]["sensor_mapping"]
        assert mapping["precipitation_entity"] == "sensor.rain_today"
        assert mapping.get("precipitation_yesterday_entity") == ("sensor.rain_yesterday" if with_yesterday else None)
