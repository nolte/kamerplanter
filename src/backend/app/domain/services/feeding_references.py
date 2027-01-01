"""The references a feeding, watering event or watering log stores (#1872 C6, C7).

**Tank fill events (C6).** A fill event belongs to the tenant of its tank.

``TankFillEvent`` carries no ``tenant_key``; its tenant is the tank's. Feeding
events, watering events and watering logs store a caller-supplied
``tank_fill_event_key``; before #1872 it was stored verbatim, and the MCP feeding
tool said so in a comment. :func:`require_owned_fill_event` resolves the key
through the owning tank. A fill event that is unknown, has no tank, or whose tank
is another tenant's answers the same 404, so the key's existence is not disclosed.

**Nutrient plans (C7).** Watering events and logs stored a body
``nutrient_plan_key`` verbatim. Plans are a hybrid catalogue: a global plan
(empty ``tenant_key``) or one of the caller's own may be referenced, as the plan
read routes allow (:func:`require_readable_nutrient_plan`).
"""

from __future__ import annotations

from typing import Protocol

from app.common.exceptions import NotFoundError
from app.common.stored_documents import owned_or_conflict
from app.domain.models.nutrient_plan import NutrientPlan
from app.domain.models.tank import Tank, TankFillEvent


class FillEventAnchors(Protocol):
    """What the resolution reads — ``ITankRepository`` satisfies it."""

    def get_fill_event(self, key: str) -> TankFillEvent | None: ...

    def get_by_key(self, key: str) -> Tank | None: ...

    def stored_owner(self, key: str) -> str | None:
        """The tenant stored on the **tank** ``key``."""

    def stored_fill_event_tank(self, key: str) -> str | None: ...


def require_owned_fill_event(anchors: FillEventAnchors | None, key: str, tenant_key: str) -> TankFillEvent:
    """The fill event *key*, when its tank belongs to *tenant_key*; else 404.

    Fails closed without anchors or without a tenant: an unresolvable reference is
    refused, never stored.
    """
    if anchors is None or not tenant_key:
        raise NotFoundError("TankFillEvent", key)
    source: FillEventAnchors = anchors
    event = owned_or_conflict(
        lambda: source.get_fill_event(key),
        lambda: source.stored_owner(source.stored_fill_event_tank(key) or "") == tenant_key,
        entity="TankFillEvent",
        key=key,
    )
    tank_key = event.tank_key if event is not None else None
    tank = None
    if tank_key:
        tank = owned_or_conflict(
            lambda: source.get_by_key(tank_key),
            lambda: source.stored_owner(tank_key) == tenant_key,
            entity="Tank",
            key=tank_key,
        )
    if event is None or tank is None or tank.tenant_key != tenant_key:
        raise NotFoundError("TankFillEvent", key)
    return event


class NutrientPlanSource(Protocol):
    def get_readable_or_raise(self, key: str, *, tenant_key: str) -> NutrientPlan: ...


def require_readable_nutrient_plan(plans: NutrientPlanSource | None, key: str, tenant_key: str) -> NutrientPlan:
    """The plan *key*, when it is global or *tenant_key*'s own; else 404 (#1872 C7).

    Through the repository's one read predicate (``get_readable_or_raise``, #950)
    rather than a second copy of it.
    """
    if plans is None or not tenant_key:
        raise NotFoundError("NutrientPlan", key)
    return plans.get_readable_or_raise(key, tenant_key=tenant_key)
