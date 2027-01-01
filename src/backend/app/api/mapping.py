"""Domain-model to API-response mapping helpers (AP-18a / DUP-B4).

The trivial idiom ``Resp(key=m.key or "", **m.model_dump(exclude={"key"}))`` was
copied across ~30 routers. Mapping a domain model onto an API response schema is
API-layer concern, so the shared helper lives here.
"""

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ValidationError, model_validator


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


def _reasons(refused: ValidationError, sent: dict[str, Any]) -> list[str]:
    """What the model says about the sent values, each with the field it is about."""
    return [
        ": ".join(filter(None, [".".join(map(str, error["loc"])), error["msg"]]))
        for error in refused.errors()
        if not error["loc"] or error["loc"][0] in sent
    ]


def as_strict_as[TModel: BaseModel](
    model_cls: type[TModel], fill: Callable[[dict[str, Any]], dict[str, Any]] | None = None
) -> Any:
    """Let a request schema refuse what the domain model its router builds refuses (BACKEND.md 5.4, #3496).

    ``_model_rules = as_strict_as(Plan)`` in the body of the schema: the model is built from what was sent, and its
    refusal is the schema's own, a 422 where the router got a 500. The rule keeps its one home, the model.

    ``fill`` answers from the sent values what the router adds or translates. A value that was not sent,
    and a ``None`` the schema let through, is not the caller's mistake: it is left to the router, where it stays the
    500 that shows a model assembled wrongly (#966).
    """

    def check(self: BaseModel) -> BaseModel:
        dumped = self.model_dump()
        sent = {n: value for n, value in dumped.items() if n in model_cls.model_fields and value is not None}
        try:
            model_cls(**{**sent, **(fill(dumped) if fill else {})})
        except ValidationError as refused:
            reasons = _reasons(refused, sent)
            if reasons:
                raise ValueError("; ".join(reasons)) from refused
        return self

    check.strict_as = model_cls  # type: ignore[attr-defined]
    check.fill = fill  # type: ignore[attr-defined]
    return model_validator(mode="after")(check)
