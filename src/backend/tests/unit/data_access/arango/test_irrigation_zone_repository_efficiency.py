"""F-29 security review — ``ArangoIrrigationZoneRepository.zone_application_efficiency``.

The soil-water balance needs one attribute of a zone. The read projects it in the query, so the zone document is
never built as a model: a stored document violating another field's pattern (``flow_rate_ha_entity_id``) cannot
put its Home Assistant entity id into a ``ValidationError`` text. Pinned against a recording fake (no database):
the projection, the tenant predicate on the zone document, bind variables only, and the refused empty tenant.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from app.data_access.arango.irrigation_zone_repository import ArangoIrrigationZoneRepository


def _repo(rows: list[Any] | None = None) -> tuple[ArangoIrrigationZoneRepository, MagicMock]:
    db = MagicMock()
    db.aql.execute.return_value = iter(rows or [])
    return ArangoIrrigationZoneRepository(db), db


class TestZoneApplicationEfficiency:
    def test_projects_the_efficiency_under_the_tenant(self) -> None:
        repo, db = _repo([{"application_efficiency": 0.85}])
        assert repo.zone_application_efficiency("z1", tenant_key="t1") == 0.85
        query, bind = db.aql.execute.call_args.args[0], db.aql.execute.call_args.kwargs["bind_vars"]
        assert "z.tenant_key == @tenant_key" in query
        assert "RETURN { application_efficiency: z.application_efficiency }" in query
        assert "RETURN z\n" not in query and not query.rstrip().endswith("RETURN z")
        assert "ha_entity" not in query
        assert bind == {"zones": "irrigation_zones/", "key": "z1", "tenant_key": "t1"}

    def test_an_absent_or_foreign_zone_is_none(self) -> None:
        repo, _db = _repo([])
        assert repo.zone_application_efficiency("z1", tenant_key="t1") is None

    def test_the_value_comes_back_unchecked(self) -> None:
        """The caller decides what is readable; the repository builds no model that could raise."""
        repo, _db = _repo([{"application_efficiency": "0.9"}])
        assert repo.zone_application_efficiency("z1", tenant_key="t1") == "0.9"

    def test_no_read_without_a_tenant(self) -> None:
        repo, db = _repo()
        with pytest.raises(ValueError, match="tenant"):
            repo.zone_application_efficiency("z1", tenant_key="")
        db.aql.execute.assert_not_called()
