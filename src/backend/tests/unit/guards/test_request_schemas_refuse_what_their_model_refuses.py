"""A request schema refuses what the domain model its router builds refuses (BACKEND.md 5.4, #3496).

The model's own refusal inside a route is a 500. ``scripts/check_boundary_validation.py`` finds the two shapes that an
annotation shows; this guard asks the classes themselves, so it also sees cross-field rules, bounds and lengths. The
pairs come from the routers: every domain model called with a value taken from a parameter typed with a request schema.
"""

from __future__ import annotations

import ast

import pytest
from pydantic import BaseModel, Field, ValidationError, model_validator

from app.api.mapping import as_strict_as
from app.common.enums import ApplicationMethod
from tests.support.request_model_rules import (
    built_from_requests,
    constructions,
    name_of,
    refusals_of_the_model_alone,
    strict_as,
    valid_body,
)


def test_every_schema_carries_the_rules_of_its_model() -> None:
    pairs = built_from_requests()
    weaker = [
        f"{where}: {schema.__name__} takes what {model.__name__} refuses ({', '.join(alone)})"
        for (schema, model), where in pairs.items()
        if (alone := refusals_of_the_model_alone(schema, model)) and model not in strict_as(schema)
    ]
    assert not weaker, "A 500 for the caller's mistake, add as_strict_as(<model>) to the schema:\n" + "\n".join(weaker)
    assert len(pairs) >= 80


def test_what_the_router_adds_is_filled_in() -> None:
    """Without it the model stops at the missing field and its cross-field rules are never asked."""
    missing = {
        (name_of(schema), name)
        for (schema, model) in built_from_requests()
        if model in strict_as(schema)
        for name, field in model.model_fields.items()
        if field.is_required()
        and name not in schema.model_fields
        and name not in strict_as(schema)[model](schema(**valid_body(schema, full=False)))
    }
    assert not missing


_WITH_MODEL_RULES = sorted({schema for schema, _ in built_from_requests() if strict_as(schema)}, key=name_of)


@pytest.mark.parametrize("full", [False, True], ids=["minimal", "full"])
@pytest.mark.parametrize("schema", _WITH_MODEL_RULES, ids=[name_of(schema) for schema in _WITH_MODEL_RULES])
def test_a_valid_body_is_accepted_by_the_schema_and_its_model(schema: type[BaseModel], full: bool) -> None:
    """Rules that refuse every body pass every other test here (B1 of the review of #3496).

    The model is asked once more by itself: where the schema does not blame the caller for a refusal, such as of a
    field nobody adds, the cross-field rules were never asked. A schema whose body cannot be derived needs an example
    in ``tests/support/request_model_rules.py``.
    """
    body = schema(**valid_body(schema, full=full))
    for model, values in strict_as(schema).items():
        model(**values(body))


class _Model(BaseModel):
    owner: str
    start: int = Field(default=1, ge=1)
    end: int = 9
    method: ApplicationMethod = ApplicationMethod.DRENCH

    @model_validator(mode="after")
    def _in_order(self) -> _Model:
        if self.end < self.start:
            raise ValueError("ends before it starts")
        return self


class _Weak(BaseModel):
    start: int | None = None
    end: int = 9
    method: str = "drench"


class _Strict(_Weak):
    _model_rules = as_strict_as(_Model, lambda _: {"owner": "route"})


@pytest.mark.parametrize(
    ("body", "field", "reason"),
    [
        ({"start": 5, "end": 2}, (), "ends before it starts"),
        ({"start": 0}, ("start",), "greater than or equal to 1"),
        ({"method": "no-such"}, ("method",), "Input should be"),
    ],
)
def test_the_refusal_of_the_model_is_the_schemas(body: dict, field: tuple, reason: str) -> None:
    _Weak(**body)
    with pytest.raises(ValidationError, match=reason) as refused:
        _Strict(**body)
    assert [error["loc"] for error in refused.value.errors()] == [field]


def test_what_the_router_adds_never_replaces_what_was_sent() -> None:
    class Adding(_Weak):
        _model_rules = as_strict_as(_Model, lambda _: {"owner": "route", "method": None})

    assert Adding(method="foliar").method == "foliar"


def test_a_translated_value_is_still_the_callers() -> None:
    class Translating(_Weak):
        _model_rules = as_strict_as(
            _Model, lambda _: {"owner": "route"}, translate={"method": lambda sent: {"soak": "drench"}.get(sent, sent)}
        )

    assert Translating(method="soak").method == "soak"
    with pytest.raises(ValidationError, match="method"):
        Translating(method="no-such")


def test_a_none_and_a_missing_value_stay_the_routers() -> None:
    """#966: a router that hands on a ``None`` the model does not take is our mistake, never the caller's."""

    class Unfilled(_Weak):
        _model_rules = as_strict_as(_Model)

    class BadDefault(_Weak):
        end: int = 0
        method: str = "no-such"
        _model_rules = as_strict_as(_Model, lambda _: {"owner": "route"})

    class Owned(_Weak):
        owner: str | None = None
        _model_rules = as_strict_as(_Model)

    assert BadDefault().method == "no-such"
    assert Owned(owner=None).owner is None
    assert _Strict(start=None).start is None
    assert Unfilled(end=3).end == 3


def test_the_comparison_sees_each_kind_of_rule() -> None:
    assert refusals_of_the_model_alone(_Weak, _Model) == ["_in_order", "method", "start"]
    assert strict_as(_Weak) == {}
    assert list(strict_as(_Strict)) == [_Model]


@pytest.mark.parametrize(
    ("statement", "is_found"),
    [
        ("Plan(**body.model_dump())", True),
        ("Plan(name=body.name)", True),
        ("Plan(**{**body.model_dump(), 'tenant_key': 't'})", True),
        ("data = body.model_dump()\n    Plan(**data)", True),
        ("stored = service.create(body.name)\n    Plan(**stored)", False),
    ],
)
def test_planted_constructions(statement: str, is_found: bool) -> None:
    tree = ast.parse(f"def create(body: PlanCreate, service):\n    {statement}\n")
    assert bool([c for c in constructions(tree) if c[:2] == ("PlanCreate", "Plan")]) is is_found
