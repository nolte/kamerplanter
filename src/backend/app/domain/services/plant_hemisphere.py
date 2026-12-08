"""The hemisphere a plant grows in, read from the plant's own site (REQ-022, #3201).

The seasonal watering interval depends on the hemisphere, and the hemisphere is a
property of the site the plant stands on — never of the request. Every care and
forecast path asks here, so no caller chooses a hemisphere and a tenant with sites
on both hemispheres is served per plant.

The month rule itself is owned by :mod:`app.domain.engines.season_state_engine`;
the latitude rule by :func:`~app.domain.services.season_signal_resolver.hemisphere_from_site`.
This module only walks from the plant to its site.
"""

from typing import Literal

from app.common.exceptions import StoredDocumentInvalidError
from app.domain.models.plant_instance import PlantInstance
from app.domain.services.location_ownership import SiteAnchorSource, read_slot
from app.domain.services.season_signal_resolver import hemisphere_from_site

Hemisphere = Literal["north", "south"]

#: Answered whenever the site is unknown: no placement, no coordinates, a foreign site (REQ-022 default).
DEFAULT_HEMISPHERE: Hemisphere = "north"


def hemisphere_of_placement(
    source: SiteAnchorSource | None,
    *,
    tenant_key: str,
    site_key: str | None,
    location_key: str | None = None,
    slot_key: str | None = None,
    cache: dict[str, Hemisphere] | None = None,
) -> Hemisphere:
    """The hemisphere of the site behind a placement, ``"north"`` when it cannot be told.

    The site is ``site_key`` when the plant names one, else the site of its
    location, else the site of its slot's location (plants written before v0100
    name a slot only). ``Location`` and ``Slot`` carry no tenant, so the **site**
    must belong to ``tenant_key``; a site of another tenant answers like an
    unknown one. An empty ``tenant_key`` is no tenant.

    ``cache`` maps a site key to its hemisphere for the duration of one listing.
    """
    if source is None or not tenant_key:
        return DEFAULT_HEMISPHERE
    try:
        resolved_site_key = site_key or _site_key_of_location(source, location_key, slot_key, tenant_key)
        if not resolved_site_key:
            return DEFAULT_HEMISPHERE
        if cache is not None and resolved_site_key in cache:
            return cache[resolved_site_key]
        site = source.get_site_by_key(resolved_site_key)
    except StoredDocumentInvalidError:
        # A stored document that no longer validates must not take the reminder down with it.
        return DEFAULT_HEMISPHERE
    hemisphere = (
        hemisphere_from_site(site) if site is not None and site.tenant_key == tenant_key else DEFAULT_HEMISPHERE
    )
    if cache is not None:
        cache[resolved_site_key] = hemisphere
    return hemisphere


def hemisphere_of_plant(
    source: SiteAnchorSource | None,
    plant: PlantInstance | None,
    *,
    cache: dict[str, Hemisphere] | None = None,
) -> Hemisphere:
    """:func:`hemisphere_of_placement` for a plant; its site must belong to the plant's own tenant."""
    if source is None or plant is None:
        return DEFAULT_HEMISPHERE
    return hemisphere_of_placement(
        source,
        tenant_key=plant.tenant_key,
        site_key=plant.site_key,
        location_key=plant.location_key,
        slot_key=plant.slot_key,
        cache=cache,
    )


def _site_key_of_location(
    source: SiteAnchorSource, location_key: str | None, slot_key: str | None, tenant_key: str
) -> str | None:
    if not location_key and slot_key:
        slot = read_slot(source, slot_key, tenant_key)
        location_key = slot.location_key if slot is not None else None
    if not location_key:
        return None
    location = source.get_location_by_key(location_key)
    return location.site_key if location is not None else None
