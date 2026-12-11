"""F-29 review M1 — ``ArangoIrrigationZoneRepository.bed_demands`` never reads a look-ahead record.

The zone status (litres of the day) and the ``by_demand`` round read REQ-037's demand per bed through this one
statement. Since F-29 the task stores following days of the look-ahead as records of their own
(``is_lookahead == true``); before the day's computation runs (or while a site is skipped) yesterday's following day
carries today's date. The statement must leave it out; a record written before F-29 carries no flag and counts.

The statement runs against a recording fake here (no database); what it selects on a server is run in
``tests/integration/test_irrigation_demand_lookahead_reads.py``.
"""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock

import pytest

from app.data_access.arango.irrigation_zone_repository import ArangoIrrigationZoneRepository

DAY = date(2026, 7, 6)


def _query_of(**options: int) -> tuple[str, dict]:
    db = MagicMock()
    db.aql.execute.return_value = iter([])
    ArangoIrrigationZoneRepository(db).bed_demands("site1", ["bed1"], tenant_key="t1", on_date=DAY, **options)
    return db.aql.execute.call_args.args[0], db.aql.execute.call_args.kwargs["bind_vars"]


@pytest.mark.parametrize("lookback_days", [0, 2], ids=["status", "by-demand-window"])
def test_a_look_ahead_record_is_not_a_bed_demand(lookback_days: int) -> None:
    query, bind = _query_of(lookback_days=lookback_days)
    demand_filter = query[query.index("FILTER") : query.index("LET run")]
    assert "d.is_lookahead != true" in demand_filter  # ``!= true``: null (a pre-F-29 record) passes
    assert "d.tenant_key == @tenant_key" in demand_filter
    assert bind["on_date"] == "2026-07-06"
