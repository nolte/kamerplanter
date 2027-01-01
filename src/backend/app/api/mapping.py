"""Domain-model to API-response mapping helpers (AP-18a / DUP-B4).

The trivial idiom ``Resp(key=m.key or "", **m.model_dump(exclude={"key"}))`` was
copied across ~30 routers. Mapping a domain model onto an API response schema is
API-layer concern, so the shared helper lives here.
"""

from collections.abc import Callable, Mapping
from typing import Any

from pydantic import BaseModel, ValidationError, model_validator
from pydantic_core import InitErrorDetails, PydanticCustomError


def to_response[TResponse: BaseModel](
    model: BaseModel,
    response_cls: type[TResponse],
    **overrides: Any,
) -> TResponse:
    """Map a domain model onto an API response schema.

    Replaces the copied ``Resp(key=m.key or "", **m.model_dump(exclude={"key"}))``
    idiom. The ``key`` field is coalesced to ``""`` when absent (matching the
    previous behaviour). Only fields declared on ``response_cls`` are passed
    through — this is explicit where the old idiom relied on Pydantic's implicit
    ``extra='ignore'`` and survives a future switch to ``extra='forbid'``.
    ``overrides`` win over the dumped values (e.g. computed fields).
    """

    data = model.model_dump()
    data["key"] = data.get("key") or ""
    data.update(overrides)
    allowed = response_cls.model_fields.keys()
    return response_cls(**{key: value for key, value in data.items() if key in allowed})


def _blamed(refused: ValidationError, sent: set[str]) -> list[InitErrorDetails]:
    """What the model says about the sent values, or about the body as a whole, each at the field it is about."""
    return [
        InitErrorDetails(
            type=PydanticCustomError(error["type"], "{reason}", {"reason": error["msg"]}),
            loc=error["loc"],
            input=error["input"],
        )
        for error in refused.errors()
        if not error["loc"] or error["loc"][0] in sent
    ]


def as_strict_as[TModel: BaseModel](
    model_cls: type[TModel],
    add: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    *,
    translate: Mapping[str, Callable[[Any], Any]] | None = None,
) -> Any:
    """Let a request schema refuse what the domain model its router builds refuses (BACKEND.md 5.4, #3496).

    ``_model_rules = as_strict_as(Plan)`` in the body of the schema: the model is built from what was sent, and its
    refusal is the schema's own, a 422 where the router got a 500. The rule keeps its one home, the model.

    ``add`` answers from the body what only the router knows; it never replaces a value of the body. ``translate``
    names the values the router hands on as something else. A value the caller did not send - an added one, a default of
    the schema, a ``None`` it let through - is not the caller's mistake: it is left to the router, where it stays the
    500 that shows a model assembled wrongly (#966).
    """

    def values(body: BaseModel) -> dict[str, Any]:
        dumped = body.model_dump()
        sent = {n: value for n, value in dumped.items() if n in model_cls.model_fields and value is not None}
        for name, translated in (translate or {}).items():
            if name in sent:
                sent[name] = translated(sent[name])
        return {**(add(dumped) if add else {}), **sent}

    def check(self: BaseModel) -> BaseModel:
        try:
            model_cls(**values(self))
        except ValidationError as refused:
            blamed = _blamed(refused, {name for name in self.model_fields_set if getattr(self, name) is not None})
            if blamed:
                raise ValidationError.from_exception_data(type(self).__name__, blamed) from refused
        return self

    check.strict_as, check.values = model_cls, values  # type: ignore[attr-defined]
    return model_validator(mode="after")(check)
