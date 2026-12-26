"""F-29 — the reads and the delete of ``ArangoIrrigationDemandRepository`` (REQ-037 v1.6 §2.2, §3.3).

The statements run against a recording fake (no database); what the AQL does on a server is the integration tier's.
Pinned here, and mirrored by ``tests/support/soil_water_balance_doubles.py``:

* "the latest demand" is bounded by ``on_or_before`` **and** skips look-ahead records — a following day that has
  become today (before the day's computation, or while a site is skipped) is never read as the day's demand;
* the start of the balance skips look-ahead records and reads strictly before the day;
* the look-ahead delete removes look-ahead records outside the kept days only (a following day whose date has
  passed, a day beyond the horizon), with both edge collections, in one transaction;
* the repository is full replace, so a ``None`` clears a stored value (a location leaving the store);
* every read refuses the empty tenant.

What the same AQL selects on a server — a look-ahead record dated today as the only or beside a real record of the
day before, a record written before F-29 without the flag — is run in
``tests/integration/test_irrigation_demand_lookahead_reads.py``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.data_access.arango import collections as col
from app.data_access.arango import irrigation_demand_repository as module
from app.data_access.arango.irrigation_demand_repository import ArangoIrrigationDemandRepository
from app.domain.models.irrigation_demand import IrrigationDemand

DAY = date(2026, 7, 6)


def _repo(rows: list[dict[str, Any]] | None = None) -> tuple[ArangoIrrigationDemandRepository, MagicMock]:
    db = MagicMock()
    db.aql.execute.return_value = iter(rows or [])
    return ArangoIrrigationDemandRepository(db), db


class TestReads:
    def test_the_latest_for_a_run_is_bounded_by_the_day(self) -> None:
        repo, db = _repo()
        assert repo.get_latest_for_run("run1", "t1", on_or_before=DAY) is None
        query, bind = db.aql.execute.call_args.args[0], db.aql.execute.call_args.kwargs["bind_vars"]
        assert "d.demand_date <= @on_or_before" in query
        assert "d.tenant_key == @tenant_key" in query
        assert bind["on_or_before"] == "2026-07-06"

    def test_the_latest_for_a_run_skips_look_ahead_records(self) -> None:
        """Review M1: a following day dated today must not be "today's demand"; a record without the flag counts."""
        repo, db = _repo()
        repo.get_latest_for_run("run1", "t1", on_or_before=DAY)
        query = db.aql.execute.call_args.args[0]
        filters = query[query.index("FILTER") : query.index("SORT")]
        assert "d.is_lookahead != true" in filters  # ``!= true``: null (a pre-F-29 record) passes

    def test_the_start_skips_look_ahead_records(self) -> None:
        repo, db = _repo()
        repo.get_latest_actual_before("site1", "run1", "t1", before=DAY)
        query, bind = db.aql.execute.call_args.args[0], db.aql.execute.call_args.kwargs["bind_vars"]
        assert "d.demand_date < @before" in query
        assert "d.is_lookahead != true" in query  # a record written before F-29 has no flag and counts
        assert "SORT d.demand_date DESC" in query
        assert (bind["tenant_key"], bind["site_key"], bind["run_key"], bind["before"]) == (
            "t1",
            "site1",
            "run1",
            "2026-07-06",
        )

    def test_the_site_list_is_bound_to_tenant_and_site_and_keeps_look_ahead_days(self) -> None:
        """F-31: the water balance reads today and the following days, so the flag is not filtered here."""
        repo, db = _repo()
        assert repo.list_for_site_from("site1", tenant_key="t1", from_day=DAY) == []
        query, bind = db.aql.execute.call_args.args[0], db.aql.execute.call_args.kwargs["bind_vars"]
        assert "d.tenant_key == @tenant_key AND d.site_key == @site_key AND d.demand_date >= @from_day" in query
        assert "is_lookahead" not in query
        assert (bind["tenant_key"], bind["site_key"], bind["from_day"]) == ("t1", "site1", "2026-07-06")

    @pytest.mark.parametrize(
        "call",
        [
            lambda repo: repo.get_latest_for_run("run1", "", on_or_before=DAY),
            lambda repo: repo.get_latest_actual_before("site1", "run1", "", before=DAY),
            lambda repo: repo.list_for_site_from("site1", tenant_key="", from_day=DAY),
            lambda repo: repo.delete_stale_lookahead("site1", "run1", "", keep_from=DAY, keep_to=DAY),
        ],
        ids=["latest", "actual-before", "site-list", "delete"],
    )
    def test_no_read_without_a_tenant(self, call) -> None:  # noqa: ANN001
        repo, db = _repo()
        with pytest.raises(ValueError, match="tenant"):
            call(repo)
        db.aql.execute.assert_not_called()

    def test_no_upsert_without_a_tenant(self) -> None:
        """Security review: an empty tenant neither matches an existing record nor inserts an ownerless one."""
        repo, db = _repo()
        demand = IrrigationDemand(
            site_key="site1",
            run_key="run1",
            demand_date=DAY,
            et0_mm=1.0,
            et_method="hargreaves",
            kc_used=1.0,
            etc_mm=1.0,
            net_demand_mm=0.0,
            net_demand_mm_capped=0.0,
            recommended_volume_liters=0.0,
        )
        with pytest.raises(ValueError, match="tenant"):
            repo.upsert(demand)
        with pytest.raises(ValueError, match="tenant"):
            repo._find_existing(demand)  # noqa: SLF001 — the match is the second door to the same rows
        db.aql.execute.assert_not_called()
        db.collection.assert_not_called()

    def test_the_repository_is_full_replace(self) -> None:
        assert ArangoIrrigationDemandRepository._update_is_full_replace is True


class _Txn:
    def __init__(self, ids: list[str]) -> None:
        self.ids = ids
        self.statements: list[tuple[str, dict[str, Any]]] = []
        self.aql = self

    def execute(self, query: str, bind_vars: dict[str, Any] | None = None, **_: Any) -> Iterator[Any]:
        self.statements.append((query, bind_vars or {}))
        return iter(self.ids if "RETURN d._id" in query else ())


@pytest.fixture
def txn(monkeypatch: pytest.MonkeyPatch):  # noqa: ANN201
    holder: dict[str, Any] = {}

    def _factory(ids: list[str]) -> _Txn:
        fake = _Txn(ids)

        @contextmanager
        def _stream(_db: Any, *, write: Any, entity: str, **__: Any) -> Iterator[_Txn]:
            holder["write"], holder["entity"] = write, entity
            yield fake

        monkeypatch.setattr(module, "stream_transaction", _stream)
        return fake

    return _factory, holder


class TestDeleteLookahead:
    def test_removes_look_ahead_records_outside_the_kept_days_with_both_edges(self, txn) -> None:  # noqa: ANN001
        factory, holder = txn
        fake = factory(["irrigation_demands/a", "irrigation_demands/b"])
        repo, _db = _repo()

        assert repo.delete_stale_lookahead("site1", "run1", "t1", keep_from=DAY, keep_to=date(2026, 7, 9)) == 2

        select, edges_site, edges_run, remove = fake.statements
        assert "d.is_lookahead == true" in select[0]
        # A past following day (review M1) and a day beyond the horizon both go; the kept days stay.
        assert "(d.demand_date < @keep_from OR d.demand_date > @keep_to)" in select[0]
        assert (select[1]["keep_from"], select[1]["keep_to"]) == ("2026-07-06", "2026-07-09")
        assert (edges_site[1]["@edges"], edges_run[1]["@edges"]) == (col.HAS_IRRIGATION_DEMAND, col.DEMAND_FOR_RUN)
        assert edges_site[1]["ids"] == ["irrigation_demands/a", "irrigation_demands/b"]
        assert "REMOVE PARSE_IDENTIFIER(doc_id).key IN @@collection" in remove[0]
        assert set(holder["write"]) == {col.IRRIGATION_DEMANDS, col.HAS_IRRIGATION_DEMAND, col.DEMAND_FOR_RUN}

    def test_nothing_to_remove_writes_nothing(self, txn) -> None:  # noqa: ANN001
        factory, _holder = txn
        fake = factory([])
        repo, _db = _repo()
        assert repo.delete_stale_lookahead("site1", "run1", "t1", keep_from=DAY, keep_to=DAY) == 0
        assert len(fake.statements) == 1
