"""Unit tests for ArangoNotificationRepository.

Solitary unit tests: the injected ``StandardDatabase`` is the owned I/O
boundary and is doubled with MagicMock. No real ArangoDB connection. Assertions
target the public interface (returned ``Notification`` models, counts) and the
AQL query/bind_vars and edges the repository emits to its collaborator.
"""

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from arango.exceptions import DocumentUpdateError

from app.data_access.arango.notification_repository import (
    NOTIFICATIONS,
    ArangoNotificationRepository,
)
from app.domain.models.notification import (
    DUE_DATE_SHAPE,
    Notification,
    NotificationStatus,
    NotificationUrgency,
)


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def repo(mock_db):
    return ArangoNotificationRepository(mock_db)


def _notif_doc(**kwargs) -> dict:
    doc = {
        "_key": "n1",
        "user_key": "u1",
        "tenant_key": "t1",
        "notification_type": "care.watering.due",
        "title": "Watering due",
        "body": "Your tomato needs water",
        "urgency": NotificationUrgency.NORMAL.value,
        "status": NotificationStatus.PENDING.value,
        "escalation_level": 0,
    }
    doc.update(kwargs)
    return doc


def _notif_model(**kwargs) -> Notification:
    defaults = {
        # Every writer names its recipient; the repository refuses one without (MT-045.8, #2144).
        "user_key": "u1",
        "notification_type": "care.watering.due",
        "title": "Watering due",
        "body": "Your tomato needs water",
    }
    defaults.update(kwargs)
    return Notification(**defaults)


class TestCrud:
    def test_create_returns_notification_with_timestamps(self, repo, mock_db):
        coll = mock_db.collection.return_value
        coll.insert.return_value = {"new": _notif_doc()}

        result = repo.create(_notif_model())

        assert isinstance(result, Notification)
        assert result.key == "n1"
        inserted = coll.insert.call_args.args[0]
        assert "created_at" in inserted
        assert "updated_at" in inserted

    def test_get_returns_model_when_found(self, repo, mock_db):
        mock_db.collection.return_value.get.return_value = _notif_doc()

        result = repo.get("n1")

        assert isinstance(result, Notification)
        assert result.title == "Watering due"

    def test_get_returns_none_when_missing(self, repo, mock_db):
        mock_db.collection.return_value.get.return_value = None

        assert repo.get("n1") is None

    def test_update_returns_model(self, repo, mock_db):
        coll = mock_db.collection.return_value
        coll.update.return_value = {"new": _notif_doc(title="Changed")}

        result = repo.update("n1", _notif_model(title="Changed"))

        assert result.title == "Changed"
        assert coll.update.call_args.args[0]["_key"] == "n1"


class TestListForUser:
    def test_filters_by_user_only_by_default(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([_notif_doc()])

        result = repo.list_for_user("u1")

        assert len(result) == 1
        assert isinstance(result[0], Notification)
        call = mock_db.aql.execute.call_args
        query = call.args[0]
        bind_vars = call.kwargs["bind_vars"]
        assert "doc.user_key == @user_key" in query
        assert bind_vars["user_key"] == "u1"
        assert bind_vars["limit"] == 50
        assert bind_vars["offset"] == 0
        # No optional filters present.
        assert "tenant_key" not in bind_vars
        assert "notification_type" not in bind_vars

    def test_tenant_filter_adds_clause_and_bind(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        repo.list_for_user("u1", tenant_key="t1")

        call = mock_db.aql.execute.call_args
        assert "doc.tenant_key == @tenant_key" in call.args[0]
        assert call.kwargs["bind_vars"]["tenant_key"] == "t1"

    def test_status_filter_adds_read_at_null_clause_without_bind(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        repo.list_for_user("u1", status=NotificationStatus.DELIVERED)

        call = mock_db.aql.execute.call_args
        assert "doc.read_at == null" in call.args[0]
        # The status filter is a literal clause, not a bind var.
        assert "status" not in call.kwargs["bind_vars"]

    def test_type_filter_adds_clause_and_bind(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        repo.list_for_user("u1", notification_type="care.watering.due")

        call = mock_db.aql.execute.call_args
        assert "doc.notification_type == @notification_type" in call.args[0]
        assert call.kwargs["bind_vars"]["notification_type"] == "care.watering.due"

    def test_custom_pagination_passed_through(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        repo.list_for_user("u1", limit=10, offset=20)

        bind_vars = mock_db.aql.execute.call_args.kwargs["bind_vars"]
        assert bind_vars["limit"] == 10
        assert bind_vars["offset"] == 20


class TestListForUserSince:
    def test_filters_by_user_and_since_sorted_desc(self, repo, mock_db):
        since = datetime(2026, 6, 13, 7, 0, 0, tzinfo=UTC)
        mock_db.aql.execute.return_value = iter([_notif_doc(created_at=since.isoformat())])

        result = repo.list_for_user_since("u1", since)

        assert len(result) == 1
        assert isinstance(result[0], Notification)
        call = mock_db.aql.execute.call_args
        query = call.args[0]
        bind_vars = call.kwargs["bind_vars"]
        assert "doc.user_key == @user_key" in query
        assert "DATE_TIMESTAMP(doc.created_at) >= DATE_TIMESTAMP(@since)" in query
        assert "SORT DATE_TIMESTAMP(doc.created_at) DESC" in query
        assert bind_vars["user_key"] == "u1"
        assert bind_vars["since"] == since.isoformat()
        assert bind_vars["limit"] == 100

    def test_respects_custom_limit(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        repo.list_for_user_since("u1", datetime(2026, 6, 13, tzinfo=UTC), limit=25)

        assert mock_db.aql.execute.call_args.kwargs["bind_vars"]["limit"] == 25

    def test_empty_result_returns_empty_list(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        assert repo.list_for_user_since("u1", datetime(2026, 6, 13, tzinfo=UTC)) == []


def _gone() -> DocumentUpdateError:
    error = DocumentUpdateError.__new__(DocumentUpdateError)
    error.error_code = 1202
    return error


class TestMarkRead:
    def test_returns_updated_model_and_isoformats_timestamp(self, repo, mock_db):
        read_at = datetime(2026, 6, 14, 9, 0, 0, tzinfo=UTC)
        update = mock_db.collection.return_value.update
        update.return_value = {"new": _notif_doc(read_at=read_at.isoformat())}

        result = repo.mark_read("n1", read_at)

        assert isinstance(result, Notification)
        written = update.call_args.args[0]
        written.pop("updated_at")
        assert written == {"_key": "n1", "read_at": read_at.isoformat()}

    def test_returns_none_when_not_found(self, repo, mock_db):
        mock_db.collection.return_value.update.side_effect = _gone()

        assert repo.mark_read("missing", datetime(2026, 6, 14, tzinfo=UTC)) is None


class TestMarkActed:
    @pytest.mark.parametrize("action", [None, "confirm"])
    def test_returns_updated_model(self, repo, mock_db, action):
        acted_at = datetime(2026, 6, 14, 10, 0, 0, tzinfo=UTC)
        update = mock_db.collection.return_value.update
        update.return_value = {"new": _notif_doc(acted_at=acted_at.isoformat())}

        result = repo.mark_acted("n1", acted_at, action)

        assert isinstance(result, Notification)
        written = update.call_args.args[0]
        assert written["acted_at"] == acted_at.isoformat()
        assert ("acted_action_id" in written) == (action is not None)  # closing keeps what the reader chose

    def test_returns_none_when_not_found(self, repo, mock_db):
        mock_db.collection.return_value.update.side_effect = _gone()

        assert repo.mark_acted("n1", datetime(2026, 6, 14, tzinfo=UTC)) is None


class TestFindOverdueWatering:
    def test_filters_by_cutoff_and_level(self, repo, mock_db):
        cutoff = datetime(2026, 6, 12, tzinfo=UTC)
        mock_db.aql.execute.return_value = iter([_notif_doc(escalation_level=1)])

        result = repo.find_overdue_watering(overdue_since=cutoff, escalation_level=1, tenant_key="t1")

        assert len(result) == 1
        call = mock_db.aql.execute.call_args
        # #3135: the exact type (no prefix — escalation rows are not candidates) and the
        # announced due date, as instants; the selection itself is measured against
        # ArangoDB in tests/integration/test_overdue_watering_candidates.py.
        assert "STARTS_WITH(doc.notification_type" not in call.args[0]
        assert "doc.notification_type == @notification_type" in call.args[0]
        assert "STARTS_WITH(doc.group_key, @group_prefix)" in call.args[0]
        assert "DATE_TIMESTAMP(doc.data.due_date) < DATE_TIMESTAMP(@cutoff)" in call.args[0]
        assert "created_at" not in call.args[0]
        assert "doc.tenant_key == @tenant_key" in call.args[0]
        assert call.kwargs["bind_vars"] == {
            "cutoff": cutoff.isoformat(),
            "due_shape": DUE_DATE_SHAPE,
            "group_prefix": "care.watering:",
            "level": 1,
            "notification_type": "care.watering",
            "tenant_key": "t1",
        }

    def test_empty_result_returns_empty_list(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        assert repo.find_overdue_watering(datetime(2026, 6, 12, tzinfo=UTC), 0, tenant_key="t1") == []

    def test_an_empty_tenant_reads_nothing(self, repo, mock_db):
        assert repo.find_overdue_watering(datetime(2026, 6, 12, tzinfo=UTC), 0, tenant_key="") == []
        mock_db.aql.execute.assert_not_called()


class TestUpdateLeavesTheLevelAlone:
    def test_the_written_document_names_no_escalation_level(self, repo, mock_db):
        """#3135: the full-model refresh must not write the level a claim may have raised meanwhile."""
        collection = mock_db.collection.return_value
        collection.update.return_value = {"new": _notif_doc(escalation_level=2)}

        repo.update("n1", _notif_model(escalation_level=0, title="refreshed"))

        written = collection.update.call_args.args[0]
        assert written["_key"] == "n1"
        assert written["title"] == "refreshed"
        assert "escalation_level" not in written


class TestClaimEscalationLevel:
    def test_one_conditional_partial_update(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([_notif_doc(escalation_level=1)])

        claimed = repo.claim_escalation_level("n1", tenant_key="t1", escalation_level=1, due_date="2026-11-10")

        assert claimed is not None
        query = mock_db.aql.execute.call_args.args[0]
        assert "doc._key == @key AND doc.tenant_key == @tenant_key" in query
        assert "NOT_NULL(doc.escalation_level, 0) == @previous_level" in query  # exactly one step (#3135)
        assert "doc.acted_at == null AND doc.data.due_date == @due_date" in query  # the selected occurrence
        assert "UPDATE doc WITH { escalation_level: @level, updated_at: @now }" in query
        assert "REPLACE" not in query

    def test_no_row_back_is_no_claim(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        assert repo.claim_escalation_level("n1", tenant_key="t1", escalation_level=1, due_date="2026-11-10") is None

    def test_an_empty_tenant_claims_nothing(self, repo, mock_db):
        assert repo.claim_escalation_level("n1", tenant_key="", escalation_level=1, due_date="2026-11-10") is None
        mock_db.aql.execute.assert_not_called()


class TestCountUnread:
    def test_counts_by_user(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([4])

        assert repo.count_unread("u1") == 4
        query = mock_db.aql.execute.call_args.args[0]
        assert "doc.read_at == null" in query

    def test_counts_with_tenant_filter(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([2])

        assert repo.count_unread("u1", tenant_key="t1") == 2
        assert mock_db.aql.execute.call_args.kwargs["bind_vars"]["tenant_key"] == "t1"

    def test_empty_cursor_yields_zero(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        assert repo.count_unread("u1") == 0


class TestExistsByGroupKey:
    def test_returns_true_when_a_row_exists(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([1])

        assert repo.exists_by_group_key("frost-forecast:s1:2026-07-09", tenant_key="t1") is True
        call = mock_db.aql.execute.call_args
        query = call.args[0]
        assert "LIMIT 1" in query
        assert "RETURN 1" in query
        assert "doc.group_key == @group_key" in query
        assert "doc.tenant_key == @tenant_key" in query
        assert call.kwargs["bind_vars"] == {
            "group_key": "frost-forecast:s1:2026-07-09",
            "tenant_key": "t1",
        }

    def test_returns_false_when_absent(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        assert repo.exists_by_group_key("g1", tenant_key="t1") is False

    def test_is_tenant_scoped(self, repo, mock_db):
        # A foreign tenant sees no match — the tenant_key is bound into the filter.
        mock_db.aql.execute.return_value = iter([])

        assert repo.exists_by_group_key("g1", tenant_key="other-tenant") is False
        assert mock_db.aql.execute.call_args.kwargs["bind_vars"]["tenant_key"] == "other-tenant"


class TestListByGroupKey:
    def test_returns_models_scoped_by_group_and_tenant(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([_notif_doc(group_key="task.due:t1")])

        result = repo.list_by_group_key("task.due:t1", tenant_key="t1")

        assert len(result) == 1
        assert isinstance(result[0], Notification)
        call = mock_db.aql.execute.call_args
        query = call.args[0]
        assert "doc.group_key == @group_key" in query
        assert "doc.tenant_key == @tenant_key" in query
        assert "SORT DATE_TIMESTAMP(doc.created_at) DESC" in query
        assert call.kwargs["bind_vars"] == {"group_key": "task.due:t1", "tenant_key": "t1"}

    def test_is_tenant_scoped(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        repo.list_by_group_key("g1", tenant_key="other-tenant")
        assert mock_db.aql.execute.call_args.kwargs["bind_vars"]["tenant_key"] == "other-tenant"

    def test_empty_result_is_empty_list(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        assert repo.list_by_group_key("g1", tenant_key="t1") == []


class TestFindNotifiedUserKeys:
    def test_returns_distinct_user_key_set(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter(["u1", "u2"])

        result = repo.find_notified_user_keys("g1", tenant_key="t1")

        assert result == {"u1", "u2"}
        call = mock_db.aql.execute.call_args
        query = call.args[0]
        assert "RETURN DISTINCT doc.user_key" in query
        assert "doc.group_key == @group_key" in query
        assert "doc.tenant_key == @tenant_key" in query
        assert call.kwargs["bind_vars"] == {"group_key": "g1", "tenant_key": "t1"}

    def test_empty_result_is_empty_set(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        assert repo.find_notified_user_keys("g1", tenant_key="t1") == set()

    def test_drops_falsy_user_keys(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter(["u1", None, "", "u2"])

        assert repo.find_notified_user_keys("g1", tenant_key="t1") == {"u1", "u2"}

    def test_is_tenant_scoped(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])

        repo.find_notified_user_keys("g1", tenant_key="other-tenant")
        assert mock_db.aql.execute.call_args.kwargs["bind_vars"]["tenant_key"] == "other-tenant"


class TestCreateEdges:
    def test_creates_task_and_plant_edges(self, repo, mock_db):
        coll = mock_db.collection.return_value
        coll.insert.return_value = {"new": {}}

        repo.create_edges("n1", task_keys=["task1"], plant_keys=["plant1", "plant2"])

        # One edge per task + one per plant = 3 inserts.
        assert coll.insert.call_count == 3
        inserted_edges = [c.args[0] for c in coll.insert.call_args_list]
        task_edge = inserted_edges[0]
        assert task_edge["_from"] == f"{NOTIFICATIONS}/n1"
        assert task_edge["_to"] == "tasks/task1"
        plant_edge = inserted_edges[1]
        assert plant_edge["_to"] == "plant_instances/plant1"

    def test_no_keys_creates_no_edges(self, repo, mock_db):
        coll = mock_db.collection.return_value

        repo.create_edges("n1", task_keys=[], plant_keys=[])

        coll.insert.assert_not_called()
