"""#1664 — ``ArangoErasureExecutor`` runs the declared plan, in order, as declared.

The reach against a real server is measured in
``tests/integration/test_account_erasure_reach.py``. This tier pins what a server
cannot show cheaply: the *order* of the writes, the exact patch each rule
strategy writes, the bound (never interpolated) values, and that an
unexecutable plan is refused before the first write.

Expected values are derived from the engine's declared plan, so a new step is
covered without editing this file — but the ordering assertions compare
*positions*, which a reordered inventory changes.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.data_access.arango.erasure_executor import ArangoErasureExecutor, ErasurePlanError
from app.domain.engines.erasure_engine import ErasureEngine
from app.domain.models.privacy import ErasurePlan, ErasureStep

USER_KEY = "u-42"
TOMBSTONE = ErasureEngine.compute_tombstone_hash(USER_KEY, "s" * 32)


#: The one parent row every ``via`` lookup answers with (#1700).
PARENT_KEY = "p-1"


class _FakeAql:
    def __init__(
        self,
        calls: list[tuple[str, dict[str, Any]]],
        reads: list[tuple[str, dict[str, Any]]],
        fail_on: str | None,
    ) -> None:
        self._calls = calls
        self._reads = reads
        self._fail_on = fail_on

    def execute(self, query: str, bind_vars: dict[str, Any] | None = None):
        bind_vars = bind_vars or {}
        if self._fail_on is not None and bind_vars.get("@collection") == self._fail_on:
            raise RuntimeError(f"write to {self._fail_on} failed")
        if "REMOVE" not in query and "UPDATE" not in query:
            # A ``via`` parent lookup: not a write, answered with one parent row.
            self._reads.append((query, bind_vars))
            return iter([{"id": f"{bind_vars['@collection']}/{PARENT_KEY}", "key": PARENT_KEY}])
        self._calls.append((query, bind_vars))
        return iter([1])


class _FakeTransaction:
    def __init__(
        self,
        calls: list[tuple[str, dict[str, Any]]],
        reads: list[tuple[str, dict[str, Any]]],
        fail_on: str | None,
    ) -> None:
        self.aql = _FakeAql(calls, reads, fail_on)
        self.committed = False
        self.aborted = False

    def commit_transaction(self) -> None:
        self.committed = True

    def abort_transaction(self) -> None:
        self.aborted = True


class _FakeDb:
    def __init__(self, *, missing: frozenset[str] = frozenset(), fail_on: str | None = None) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.reads: list[tuple[str, dict[str, Any]]] = []
        self.missing = missing
        self.fail_on = fail_on
        self.transactions: list[_FakeTransaction] = []
        self.declared_write: list[str] = []

    def has_collection(self, name: str) -> bool:
        return name not in self.missing

    def begin_transaction(self, write: list[str], allow_implicit: bool) -> _FakeTransaction:
        assert allow_implicit is False, "every collection the run touches must be declared"
        self.declared_write = list(write)
        transaction = _FakeTransaction(self.calls, self.reads, self.fail_on)
        self.transactions.append(transaction)
        return transaction


def _plan() -> ErasurePlan:
    return ErasureEngine().build_erasure_plan(USER_KEY)


def _run(db: _FakeDb, plan: ErasurePlan | None = None, **kwargs: Any):
    kwargs.setdefault("tombstone", TOMBSTONE)
    return ArangoErasureExecutor(db).run_erasure_plan(plan or _plan(), **kwargs)  # type: ignore[arg-type]


def _written(db: _FakeDb) -> list[str]:
    return [binds["@collection"] for _, binds in db.calls]


def _expected_write_order(plan: ErasurePlan) -> list[str]:
    order: list[str] = []
    for step in plan.steps:
        if step.kind in ("edge", "document", "user"):
            order.append(step.collection)
        elif step.collection == ErasureEngine.ANONYMIZE_PHASE:
            order.extend(rule.collection for rule in plan.anonymize)
        elif step.collection == ErasureEngine.PSEUDONYMIZE_AUDIT_PHASE:
            order.extend(rule.collection for rule in plan.pseudonymize_audit)
    return order


class TestOrder:
    def test_writes_follow_the_declared_plan_order(self):
        db = _FakeDb()
        _run(db)
        assert _written(db) == _expected_write_order(_plan())

    def test_the_audit_hash_runs_after_every_key_filter_and_before_the_user(self):
        """The pseudonymisation rewrites the key; anything filtering on it after would find nothing."""
        db = _FakeDb()
        plan = _plan()
        _run(db, plan)
        written = _written(db)
        audit = {rule.collection for rule in plan.pseudonymize_audit}
        users = next(s.collection for s in plan.steps if s.kind == "user")
        audit_positions = [i for i, (_, b) in enumerate(db.calls) if b["@collection"] in audit and "patch" in b]
        other_positions = [i for i in range(len(written)) if i not in audit_positions and written[i] != users]
        assert audit_positions, "no audit pseudonymisation was written"
        assert max(other_positions) < min(audit_positions)
        assert written.index(users) == len(written) - 1

    def test_everything_runs_in_one_committed_transaction_over_every_touched_collection(self):
        db = _FakeDb()
        _run(db)
        assert len(db.transactions) == 1
        assert db.transactions[0].committed is True
        assert set(_written(db)) <= set(db.declared_write)
        vias = {s.via for s in _plan().steps if s.via}
        assert vias <= set(db.declared_write)


class TestStrategies:
    def test_tombstone_rules_write_the_hash_and_empty_their_display_fields(self):
        db = _FakeDb()
        plan = _plan()
        _run(db, plan)
        writes = {(b["@collection"], ".".join(b["path"])): b for _, b in db.calls if "patch" in b or "replacement" in b}
        for rule in plan.anonymize:
            expected_value = TOMBSTONE if rule.replacement_strategy == "tombstone_hash" else rule.anonymized_value
            head, *tail = rule.user_field.split(".")
            binds = writes[(rule.collection, rule.user_field)]
            if rule.in_list and not tail:
                # #3229: a list of keys — each element equal to the key is replaced (TestAKeyInAListOfKeys).
                assert binds["replacement"] == expected_value
                continue
            if rule.in_list:
                # F-17: the patch is merged into each element naming the subject (TestAKeyInAListOfObjects).
                assert binds["patch"] == {tail[0]: expected_value, **dict.fromkeys(rule.clear_fields, "")}
                continue
            # A field one object down is patched as a nested object, merged into the stored one (REQ-053).
            expected = {head: {tail[0]: expected_value} if tail else expected_value}
            for name in rule.clear_fields:
                # A companion inside the same object (``actor.label``, F-25) is part of the nested patch.
                parent, _, companion = name.partition(".")
                if companion:
                    expected[parent] = {**expected.get(parent, {}), companion: ""}
                else:
                    expected[name] = ""
            assert binds["patch"] == expected
            assert binds["rename_fields"] == rule.rename_fields
            assert binds["rename_when"] == rule.rename_when

    def test_a_rename_rule_is_declared_and_bound_with_its_prefix(self):
        """#1700 — the personal tenant's name/slug; otherwise the check above is vacuous for renames."""
        from app.domain.engines.erasure_engine import ANONYMIZED_KEY_PREFIX

        db = _FakeDb()
        plan = _plan()
        _run(db, plan)
        renaming = [rule for rule in plan.anonymize if rule.rename_fields]
        assert renaming
        for rule in renaming:
            (binds,) = [
                b
                for _, b in db.calls
                if b["@collection"] == rule.collection and ".".join(b.get("path", [])) == rule.user_field
            ]
            assert binds["rename_prefix"] == ANONYMIZED_KEY_PREFIX
            # #1700 review — the rename is keyed on the salted tombstone, not on
            # the guessable row key alone (the slug-squatting hole).
            assert binds["tombstone"] == TOMBSTONE

    def test_a_rename_value_is_not_derivable_from_the_row_key(self):
        value = ErasureEngine.anonymized_rename_value(TOMBSTONE, "100")
        assert value.startswith("anonymized-")
        assert value != "anonymized-100"
        assert value != ErasureEngine.anonymized_rename_value(TOMBSTONE, "101")
        other = ErasureEngine.compute_tombstone_hash(USER_KEY, "t" * 32)
        assert value != ErasureEngine.anonymized_rename_value(other, "100")

    def test_a_rename_value_refuses_a_guessable_seed(self):
        with pytest.raises(ValueError, match="tombstone"):
            ErasureEngine.anonymized_rename_value("100", "100")

    def test_a_tombstone_of_the_wrong_shape_is_refused_before_any_write(self):
        db = _FakeDb()
        with pytest.raises(ErasurePlanError, match="not a tombstone"):
            _run(db, tombstone="anonymized-100")
        assert db.calls == []

    def test_at_least_one_rule_of_each_strategy_is_declared(self):
        """Otherwise the test above would be vacuous for the missing strategy."""
        strategies = {rule.replacement_strategy for rule in _plan().anonymize}
        assert strategies == {"marker", "tombstone_hash"}

    def test_audit_rules_write_the_hash_and_empty_their_declared_clear_fields(self):
        """#1800 — a pseudonymisation rule may also clear a free-text companion (``consent_records.user_agent``).

        Most audit rules (``erasure_requests``, ``mcp_audit_log``) declare none,
        so this stays "write only the hash" for them; the assertion is built
        from each rule's own ``clear_fields`` rather than assuming an empty set.
        """
        db = _FakeDb()
        plan = _plan()
        _run(db, plan)
        for rule in plan.pseudonymize_audit:
            # A collection that names two accounts (``security_audit_log``: actor and target, #2111) has
            # one rule - and one patch - per field, so the patches are matched by the rule's own field.
            patches = [
                b["patch"]
                for _, b in db.calls
                if b["@collection"] == rule.collection and "patch" in b and rule.user_field in b["patch"]
            ]
            expected = {rule.user_field: TOMBSTONE, **dict.fromkeys(rule.clear_fields, "")}
            assert patches == [expected]

    def test_at_least_one_audit_rule_declares_a_clear_field(self):
        """Otherwise the test above would be vacuous for the clear_fields branch."""
        assert any(rule.clear_fields for rule in _plan().pseudonymize_audit)

    def test_an_edge_from_the_user_filters_on_the_user_vertex_id(self):
        db = _FakeDb()
        plan = _plan()
        _run(db, plan)
        users = next(s.collection for s in plan.steps if s.kind == "user")
        for step in plan.steps:
            if step.kind != "edge" or step.via:
                continue
            (binds,) = [b for _, b in db.calls if b["@collection"] == step.collection]
            assert binds["field"] == step.user_field
            assert binds["value"] == f"{users}/{USER_KEY}"

    def test_a_via_edge_filters_through_its_parent_documents_user_field(self):
        db = _FakeDb()
        plan = _plan()
        _run(db, plan)
        via_steps = [s for s in plan.steps if s.kind == "edge" and s.via]
        assert via_steps, "the inventory declares via edges; this test must not be vacuous"
        for step in via_steps:
            (binds,) = [b for _, b in db.calls if b["@collection"] == step.collection]
            assert binds["field"] == step.user_field
            # An edge points at its parent by ``_id``.
            assert binds["values"] == [f"{step.via}/{PARENT_KEY}"]

    def test_a_via_document_filters_on_its_parents_keys(self):
        """#1700 — ``location_assignments.membership_key`` holds the membership's ``_key``."""
        db = _FakeDb()
        plan = _plan()
        _run(db, plan)
        via_documents = [s for s in plan.steps if s.kind == "document" and s.via]
        assert via_documents, "the inventory declares a via document; this test must not be vacuous"
        for step in via_documents:
            # A field one object down is bound as its path; two steps may name one collection (``plant_events``, F-25).
            field = step.user_field.split(".") if "." in step.user_field else step.user_field
            removed = [b for _, b in db.calls if b["@collection"] == step.collection and "patch" not in b]
            assert len(removed) == len([s for s in via_documents if s.collection == step.collection])
            assert all(b["field"] == field and b["values"] == [PARENT_KEY] for b in removed)

    def test_every_via_parent_is_looked_up_on_its_own_user_field(self):
        db = _FakeDb()
        plan = _plan()
        _run(db, plan)
        documents = {s.collection: s for s in plan.steps if s.kind == "document"}
        looked_up = {(b["@collection"], b["field"]) for _, b in db.reads}
        for step in plan.steps:
            if step.via is not None:
                assert (step.via, documents[step.via].user_field) in looked_up
        for _, binds in db.reads:
            parent = documents[binds["@collection"]]
            if parent.via is None:
                assert binds["value"] == USER_KEY
            else:
                assert binds["values"] == [PARENT_KEY]

    def test_a_document_step_filters_on_its_declared_user_field(self):
        db = _FakeDb()
        plan = _plan()
        _run(db, plan)
        for step in plan.steps:
            if step.kind != "document" or step.via is not None:
                continue
            # ``patch`` marks a rule's rewrite of the same collection (``attachments``).
            (binds,) = [b for _, b in db.calls if b["@collection"] == step.collection and "patch" not in b]
            assert binds["field"] == step.user_field
            assert binds["value"] == USER_KEY
            assert binds["where"] == step.where

    def test_a_where_predicate_is_declared_and_bound(self):
        """#1700 — only the ``pest_reference`` attachments are removed; the rest are anonymised."""
        db = _FakeDb()
        plan = _plan()
        _run(db, plan)
        narrowed = [s for s in plan.steps if s.where]
        assert narrowed
        for step in narrowed:
            removed = [b for _, b in db.calls if b["@collection"] == step.collection and "patch" not in b]
            # A condition one object down is bound as a path beside the flat ones (F-25).
            bound = [b["where"] | {".".join(n["path"]): n["value"] for n in b.get("nested", [])} for b in removed]
            assert bound == [s.where for s in narrowed if s.collection == step.collection]

    def test_the_user_key_is_bound_never_interpolated(self):
        db = _FakeDb()
        _run(db)
        assert db.calls
        for query, _ in db.calls + db.reads:
            assert USER_KEY not in query
            assert TOMBSTONE not in query


class TestRefusals:
    def test_a_hashing_plan_without_a_tombstone_is_refused_before_any_write(self):
        db = _FakeDb()
        with pytest.raises(ErasurePlanError, match="tombstone"):
            _run(db, tombstone=None)
        assert db.transactions == []

    def test_a_via_chain_that_does_not_end_in_a_declared_document_is_refused(self):
        plan = _plan()
        plan.steps.insert(
            0,
            ErasureStep(
                collection="orphans", kind="document", executor="account_erasure", user_field="k", via="nowhere"
            ),
        )
        db = _FakeDb()
        with pytest.raises(ErasurePlanError, match="nowhere"):
            _run(db, plan)
        assert db.transactions == []

    def test_a_via_cycle_is_refused(self):
        plan = _plan()
        plan.steps[:0] = [
            ErasureStep(collection="a", kind="document", executor="account_erasure", user_field="k", via="b"),
            ErasureStep(collection="b", kind="document", executor="account_erasure", user_field="k", via="a"),
        ]
        db = _FakeDb()
        with pytest.raises(ErasurePlanError, match="cycle"):
            _run(db, plan)
        assert db.transactions == []

    def test_an_unknown_phase_is_refused_before_any_write(self):
        plan = _plan()
        plan.steps.insert(0, ErasureStep(collection="_mystery_phase", kind="phase", executor="account_erasure"))
        db = _FakeDb()
        with pytest.raises(ErasurePlanError, match="_mystery_phase"):
            _run(db, plan)
        assert db.transactions == []

    def test_a_failed_write_aborts_and_never_commits(self):
        plan = _plan()
        db = _FakeDb(fail_on=plan.anonymize[0].collection)
        with pytest.raises(RuntimeError):
            _run(db, plan)
        assert db.transactions[0].aborted is True
        assert db.transactions[0].committed is False


class TestSlices:
    def test_the_account_cascade_slice_touches_only_its_steps_and_needs_no_hash(self):
        db = _FakeDb()
        report = _run(db, tombstone=None, executors=("account_cascade",))
        expected = [s.collection for s in ErasureEngine.steps_for("account_cascade")]
        assert _written(db) == expected
        assert report.rules == []
        assert [s.collection for s in report.steps] == expected

    def test_non_arango_phases_are_reported_as_delegated(self):
        db = _FakeDb()
        report = _run(db)
        delegated = [
            s.collection for s in _plan().steps if s.executor in ("storage_cleanup", "reference_index_cleanup")
        ]
        assert report.delegated == delegated

    def test_a_missing_collection_is_skipped_and_named(self):
        plan = _plan()
        missing = next(s.collection for s in plan.steps if s.kind == "document")
        db = _FakeDb(missing=frozenset({missing}))
        report = _run(db, plan)
        assert missing not in _written(db)
        assert missing not in db.declared_write
        assert report.absent_collections == [missing]
        assert report.affected(missing) == 0


class TestEmptyUserKey:
    """#1664 — a plan without a user key would match every unattributed row.

    ``FILTER doc[@field] == @user_key`` with ``""`` reaches each
    ``pest_detections`` row that carries the default ``user_key=""`` and each
    diary entry with ``created_by=""`` — rows of other users. ``model_copy``
    bypasses the model's own refusal, which is exactly the path a caller that
    assembles or mutates a plan would take.
    """

    @pytest.mark.parametrize("user_key", ["", "   "])
    def test_a_plan_without_a_user_key_is_refused_before_any_write(self, user_key):
        db = _FakeDb()
        plan = _plan().model_copy(update={"user_key": user_key})
        with pytest.raises(ErasurePlanError, match="user key"):
            _run(db, plan)
        assert db.transactions == []
        assert db.calls == []


class TestAFieldOneObjectDown:
    """REQ-053 WP 1.8 — ``sites.plan.plan_updated_by`` is rewritten where it lives, not as a flat key."""

    def test_the_plan_editor_of_a_site_is_an_anonymisation_rule_not_an_exclusion(self):
        from app.domain.engines.erasure_engine import ErasureEngine

        rules = {(r.collection, r.user_field) for r in ErasureEngine.ANONYMIZE_COLLECTIONS}
        assert ("sites", "plan.plan_updated_by") in rules
        assert not [x for x in ErasureEngine.EXCLUDED_USER_REFERENCES if x.user_field == "plan_updated_by"]

    def test_the_rule_binds_the_two_segments_and_patches_a_nested_object(self):
        db = _FakeDb()
        plan = _plan()
        _run(db, plan)
        (binds,) = [b for _, b in db.calls if b.get("@collection") == "sites" and "patch" in b]
        assert binds["path"] == ["plan", "plan_updated_by"]
        assert binds["patch"] == {"plan": {"plan_updated_by": "_anonymized"}}

    def test_a_path_deeper_than_one_object_is_refused_before_anything_is_written(self):
        import pytest

        from app.data_access.arango.erasure_executor import ErasurePlanError, _field_path

        assert _field_path("created_by") == ["created_by"]
        for bad in ("a.b.c", "", ".a", "a."):
            with pytest.raises(ErasurePlanError):
                _field_path(bad)

    def test_the_plan_audit_keeps_the_row_and_takes_the_marker(self):
        """DEC-16 (spec/privacy PRIV-216): the plan audit is anonymised with the marker, no longer pseudonymised."""
        from app.domain.engines.erasure_engine import ANONYMIZED_MARKER, ErasureEngine

        rule = next(r for r in ErasureEngine.ANONYMIZE_COLLECTIONS if r.collection == "garden_plan_audit")
        assert (rule.user_field, rule.replacement_strategy, rule.anonymized_value) == (
            "user_key",
            "marker",
            ANONYMIZED_MARKER,
        )
        assert not any(r.collection == "garden_plan_audit" for r in ErasureEngine.PSEUDONYMIZE_AUDIT_COLLECTIONS)
        assert ("garden_plan_audit", "user_key") not in ErasureEngine.tombstone_allowlist()

    def test_a_malformed_rule_path_stops_the_plan_before_the_transaction_opens(self):
        """Review F-13 — refused up front, not half way through an account erasure."""
        import pytest

        from app.data_access.arango.erasure_executor import ErasurePlanError
        from app.domain.models.privacy import AnonymizationRule

        db = _FakeDb()
        plan = _plan()
        bad = AnonymizationRule(collection="sites", user_field="a.b.c", reason="too deep")
        broken = plan.model_copy(update={"anonymize": [*plan.anonymize, bad]})
        with pytest.raises(ErasurePlanError):
            _run(db, broken)
        assert db.transactions == []


class TestAKeyInAListOfObjects:
    """F-17 (#3140) — the confirmations and the member preview of a tenant import hold account keys in list elements."""

    def test_the_import_records_lists_are_list_rules(self):
        rules = {(r.collection, r.user_field): r for r in ErasureEngine.ANONYMIZE_COLLECTIONS}
        confirmations = rules[("tenant_import_requests", "confirmations.confirmed_by_user_key")]
        preview = rules[("tenant_import_requests", "member_preview.user_key")]
        assert confirmations.in_list and preview.in_list
        assert preview.clear_fields == ["display_name"]  # the name goes with the key
        assert ("tenant_import_requests", "started_by_user_key") in rules

    def test_a_list_rule_rewrites_the_subjects_elements_with_bound_values(self):
        from app.data_access.arango.erasure_executor import _REWRITE_LIST_REFERENCE

        db = _FakeDb()
        _run(db)
        written = [
            (query, binds)
            for query, binds in db.calls
            if binds.get("@collection") == "tenant_import_requests" and binds.get("path", [""])[0] == "member_preview"
        ]
        assert [query for query, _ in written] == [_REWRITE_LIST_REFERENCE]
        (binds,) = [b for _, b in written]
        assert binds["path"] == ["member_preview", "user_key"]
        assert binds["value"] == USER_KEY
        assert binds["patch"] == {"user_key": "_anonymized", "display_name": ""}
        assert USER_KEY not in _REWRITE_LIST_REFERENCE  # bound, never interpolated

    def test_a_list_rule_that_renames_or_goes_deeper_is_refused(self):
        from app.domain.models.privacy import AnonymizationRule

        for bad in (
            {"user_field": "a.b.c"},
            {"user_field": "a.b", "rename_fields": ["x"]},
            {"user_field": "a", "rename_fields": ["x"]},
            {"user_field": "a", "clear_fields": ["x"]},  # a key in a list of keys has no field to clear (#3229)
            {"user_field": "a."},
        ):
            with pytest.raises(ValueError):
                AnonymizationRule(collection="tenant_import_requests", in_list=True, reason="r", **bad)

    def test_the_start_grants_are_list_rules_on_both_keys(self):
        """#3229 — a grant names the mapped account and the archive member (the account key on this installation)."""
        rules = {(r.collection, r.user_field): r for r in ErasureEngine.ANONYMIZE_COLLECTIONS}
        account = rules[("tenant_import_requests", "member_grants.account_key")]
        archive = rules[("tenant_import_requests", "member_grants.archive_key")]
        assert account.in_list and archive.in_list
        assert account.anonymized_value == archive.anonymized_value == "_anonymized"

    def test_both_grant_keys_are_rewritten_with_bound_values(self):
        from app.data_access.arango.erasure_executor import _REWRITE_LIST_REFERENCE

        db = _FakeDb()
        _run(db)
        written = [
            (query, binds)
            for query, binds in db.calls
            if binds.get("@collection") == "tenant_import_requests" and binds.get("path", [""])[0] == "member_grants"
        ]
        assert [query for query, _ in written] == [_REWRITE_LIST_REFERENCE, _REWRITE_LIST_REFERENCE]
        assert sorted(tuple(b["path"]) for _, b in written) == [
            ("member_grants", "account_key"),
            ("member_grants", "archive_key"),
        ]
        for _, binds in written:
            assert binds["value"] == USER_KEY
            assert binds["patch"] == {binds["path"][1]: "_anonymized"}


class TestAKeyInAListOfKeys:
    """#3229 — a refused import's ``failure_entries`` lists archive keys: on this installation account keys."""

    def test_the_failure_entries_are_a_key_list_rule(self):
        rules = {(r.collection, r.user_field): r for r in ErasureEngine.ANONYMIZE_COLLECTIONS}
        rule = rules[("tenant_import_requests", "failure_entries")]
        assert rule.in_list and rule.clear_fields == [] and rule.anonymized_value == "_anonymized"

    def test_a_key_list_rule_replaces_the_equal_elements_with_bound_values(self):
        from app.data_access.arango.erasure_executor import _REWRITE_KEY_LIST_REFERENCE

        db = _FakeDb()
        _run(db)
        written = [
            (query, binds)
            for query, binds in db.calls
            if binds.get("@collection") == "tenant_import_requests" and binds.get("path") == ["failure_entries"]
        ]
        assert [query for query, _ in written] == [_REWRITE_KEY_LIST_REFERENCE]
        (binds,) = [b for _, b in written]
        assert binds["value"] == USER_KEY
        assert binds["replacement"] == "_anonymized"
        assert USER_KEY not in _REWRITE_KEY_LIST_REFERENCE  # bound, never interpolated

    def test_a_key_list_rule_on_an_absent_collection_writes_nothing(self):
        db = _FakeDb(missing=frozenset({"tenant_import_requests"}))
        report = _run(db)
        assert "tenant_import_requests" not in _written(db)
        outcome = next(
            r for r in report.rules if (r.collection, r.user_field) == ("tenant_import_requests", "failure_entries")
        )
        assert outcome.affected == 0
