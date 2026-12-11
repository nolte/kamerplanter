"""Fields of a record only the lead may change (REQ-037 v1.6 Autorisierung, F-29).

Two settings of the soil-water balance sit on records every grower may edit: the site's
``soil_water_capacity_default_mm_per_dm`` and the location's ``rain_exposed``. The rest of
the record follows REQ-002; these two are **Nur Leitung** — setting, changing and clearing.

The gate compares the value a write would store with the stored one, so a body that sends
the unchanged value (a form that posts every field back) is never refused; only a change
needs the lead role. A caller without a role (a server-side path) may not change them either:
the check fails closed.
"""

from __future__ import annotations

from app.common.enums import TenantRole
from app.common.exceptions import ForbiddenError

#: ``Site`` field: the site default of the store capacity (REQ-037 §3.1).
SITE_SOIL_WATER_CAPACITY_DEFAULT = "soil_water_capacity_default_mm_per_dm"
#: ``Location`` field: the rain exposure override (REQ-037 §3.1).
LOCATION_RAIN_EXPOSED = "rain_exposed"


def require_lead_to_change(role: TenantRole | None, *, field: str, stored: object, written: object) -> None:
    """403 unless the value stays as stored or the caller is a lead.

    Args:
        role: The caller's domain role in the tenant; ``None`` for a caller without one.
        field: The field's name, for the error text (no value, no key of the record).
        stored: The value stored now (``None`` on create).
        written: The value the write would store.

    Raises:
        ForbiddenError: The write changes the value and the caller is no lead.
    """
    if written == stored:
        return
    if role != TenantRole.LEAD:
        raise ForbiddenError(f"Changing '{field}' requires the lead role.")
