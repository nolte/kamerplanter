"""REQ-045 §3.2 — how ``change_dashboards`` uses its transaction, against a mocked driver.

What the lock does under contention is the integration tier's (``test_user_dashboard_repository.py`` there).
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from arango.exceptions import TransactionInitError

from app.common.exceptions import LastDashboardError, WriteConflictError
from app.data_access.arango.user_dashboard_repository import ArangoUserDashboardRepository
from app.domain.models.user_dashboard import UserDashboard


def _init_error(code: int) -> TransactionInitError:
    response = SimpleNamespace(
        error_code=code, error_message="x", status_code=409, status_text="x", method="post", url="x", headers={}
    )
    return TransactionInitError(response, SimpleNamespace())  # type: ignore[arg-type]


def test_it_locks_the_collection_exclusively_and_commits_once() -> None:
    db = MagicMock()
    transaction = db.begin_transaction.return_value
    transaction.aql.execute.return_value = []

    ArangoUserDashboardRepository(db).change_dashboards("ana", lambda dashboards: dashboards, tenant_key="t1")

    assert db.begin_transaction.call_args.kwargs["exclusive"] == ["dashboards"]
    transaction.commit_transaction.assert_called_once()
    db.aql.execute.assert_not_called()


def test_a_refused_change_is_aborted() -> None:
    db = MagicMock()
    transaction = db.begin_transaction.return_value
    transaction.aql.execute.return_value = []

    def _refuse(_: list[UserDashboard]) -> list[UserDashboard]:
        raise LastDashboardError

    with pytest.raises(LastDashboardError):
        ArangoUserDashboardRepository(db).change_dashboards("ana", _refuse, tenant_key="t1")
    transaction.abort_transaction.assert_called_once()
    transaction.commit_transaction.assert_not_called()


@pytest.mark.parametrize(("code", "raised"), [(18, WriteConflictError), (1203, TransactionInitError)])
def test_only_a_lock_not_granted_is_a_conflict(code: int, raised: type[Exception]) -> None:
    db = MagicMock()
    db.begin_transaction.side_effect = _init_error(code)

    with pytest.raises(raised):
        ArangoUserDashboardRepository(db).change_dashboards("ana", lambda dashboards: dashboards, tenant_key="t1")
