"""``readable_plan_or_null`` - the plan gate, under a bound tenant or under the referencing row's own (#3274, #3293)."""

from __future__ import annotations

import pytest

from app.data_access.arango.nutrient_plan_repository import readable_plan_or_null


def test_the_default_gate_reads_under_the_bound_tenant() -> None:
    assert readable_plan_or_null(doc_var="stored_plan") == (
        '(stored_plan != null AND (stored_plan.tenant_key == @tenant_key OR stored_plan.tenant_key == "" '
        "OR stored_plan.tenant_key == null) ? stored_plan : null)"
    )


def test_a_tenant_expression_replaces_the_bind_and_keeps_the_global_arms() -> None:
    gate = readable_plan_or_null(doc_var="stored_plan", tenant_expr="run.tenant_key")

    assert gate == (
        '(stored_plan != null AND (stored_plan.tenant_key == run.tenant_key OR stored_plan.tenant_key == "" '
        "OR stored_plan.tenant_key == null) ? stored_plan : null)"
    )
    assert "@" not in gate


@pytest.mark.parametrize("expr", ["@tenant_key", "run.tenant_key OR true", "run", '"t1"', "run.tenant_key) //"])
def test_a_tenant_expression_that_is_not_an_attribute_path_is_refused(expr: str) -> None:
    with pytest.raises(ValueError, match="attribute path"):
        readable_plan_or_null(doc_var="stored_plan", tenant_expr=expr)
