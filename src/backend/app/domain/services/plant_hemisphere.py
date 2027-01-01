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

import structlog
from pydantic import ValidationError as PydanticValidationError

from app.common.exceptions import StoredDocumentInvalidError
from app.common.stored_documents import owned_or_conflict
from app.domain.models.plant_instance import PlantInstance
from app.domain.services.location_ownership import SiteAnchorSource, find_owned_location, read_slot
from app.domain.services.season_signal_resolver import hemisphere_from_site

logger = structlog.get_logger(__name__)

Hemisphere = Literal["north", "south"]
#: One listing's memo: ``(tenant_key, site_key)`` -> hemisphere. The tenant is part of the key because
#: the answer depends on it (a foreign site answers north), so a memo may outlive one tenant's listing.
HemisphereCache = dict[tuple[str, str], Hemisphere]

#: Answered whenever the site is unknown: no placement, no coordinates, a foreign site (REQ-022 default).
DEFAULT_HEMISPHERE: Hemisphere = "north"


def hemisphere_of_placement(
    source: SiteAnchorSource | None,
    *,
    tenant_key: str,
    site_key: str | None,
    location_key: str | None = None,
    slot_key: str | None = None,
    cache: HemisphereCache | None = None,
) -> Hemisphere:
    """The hemisphere of the site behind a placement, ``"north"`` when it cannot be told.

    The site is ``site_key`` when the plant names one, else the site of its
    location, else the site of its slot's location (plants written before v0100
    name a slot only). ``Location`` and ``Slot`` carry no tenant, so the **site**
    must belong to ``tenant_key``; a site of another tenant answers like an
    unknown one. An empty ``tenant_key`` is no tenant. A ``site_key`` that resolves
    to no owned site answers north; the location is not asked as a second opinion.

    Never raises for a stored document that fails validation: the paths asking here
    (the daily producer, the dashboard, the calendar) read no site before #3201, and
    one broken site or location must not take them down — it answers north.

    ``cache`` memoises the answer per ``(tenant_key, site_key)`` for one listing.
    """
    if source is None or not tenant_key:
        return DEFAULT_HEMISPHERE
    try:
        resolved_site_key = site_key or _site_key_of_location(source, location_key, slot_key, tenant_key)
        if not resolved_site_key:
            return DEFAULT_HEMISPHERE
        cache_key = (tenant_key, resolved_site_key)
        if cache is not None and cache_key in cache:
            return cache[cache_key]
        site = owned_or_conflict(
            lambda: source.get_site_by_key(resolved_site_key),
            lambda: source.stored_owner(resolved_site_key) == tenant_key,
            entity="Site",
            key=resolved_site_key,
        )
    except (StoredDocumentInvalidError, PydanticValidationError) as exc:
        # The slot read answers the first, the site and location reads the second (raw model construction).
        logger.warning("plant_hemisphere_unreadable_placement", site_key=site_key, error_type=type(exc).__name__)
        return DEFAULT_HEMISPHERE
    hemisphere = (
        hemisphere_from_site(site) if site is not None and site.tenant_key == tenant_key else DEFAULT_HEMISPHERE
    )
    if cache is not None:
        cache[cache_key] = hemisphere
    return hemisphere


def hemisphere_of_plant(
    source: SiteAnchorSource | None,
    plant: PlantInstance | None,
    *,
    cache: HemisphereCache | None = None,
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
    location = find_owned_location(source, location_key, tenant_key)
    return location.site_key if location is not None else None
