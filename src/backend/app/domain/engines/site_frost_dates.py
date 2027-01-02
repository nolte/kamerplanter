"""Which frost date a site stores and where it comes from (REQ-015-A §4, #3467).

Two writers share these rules: the hardiness-zone resolution, which fills a site's frost dates from the zone
catalog, and the site edit, where clearing a date falls back to the zone's reference value. Pure functions; only
month and day of a frost date carry meaning, the year is that of the write.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from app.common.enums import WEATHER_RELEVANT_SITE_TYPES
from app.domain.models.hardiness_zone import HardinessZone
from app.domain.models.site import Site

#: Site field -> catalog field holding its ``MM-DD`` reference value. The Ice Saints have none.
ZONE_REFERENCE_FIELDS: dict[str, str] = {
    "last_frost_date_avg": "typical_last_frost_md",
    "first_frost_date_avg": "typical_first_frost_md",
}

#: Site field -> field naming its origin.
SOURCE_FIELDS: dict[str, str] = {
    "last_frost_date_avg": "last_frost_date_source",
    "first_frost_date_avg": "first_frost_date_source",
}

#: Every frost date a member may enter on the site.
FROST_DATE_FIELDS = (*ZONE_REFERENCE_FIELDS, "eisheilige_date")


def zone_reference_date(field: str, zone_doc: HardinessZone | None, year: int) -> date | None:
    """The zone's reference value for a frost-date *field* in *year*, or ``None`` when the zone names none."""
    reference = ZONE_REFERENCE_FIELDS.get(field)
    month_day = getattr(zone_doc, reference) if zone_doc is not None and reference is not None else None
    if not month_day:
        return None
    month, day = (int(part) for part in month_day.split("-"))
    return date(year, month, day)


def takes_zone_dates(site: Site) -> bool:
    """Whether an unset frost date of *site* is filled from its zone (REQ-015-A §4, #3517).

    The reference values are those of the open garden on the northern hemisphere. A site inside (flat, windowsill, grow
    tent) hides its frost dates in the form, so a filled one would move its sowing calendar unseen. A greenhouse shows
    them and takes them, as the zone derivation always did.
    """
    southern = site.gps_coordinates is not None and site.gps_coordinates[0] < 0
    return site.type in WEATHER_RELEVANT_SITE_TYPES and not southern


def is_zone_value(site: Site, field: str, zone_doc: HardinessZone | None) -> bool:
    """Whether the stored date is the untouched reference value of *zone_doc*, the site's zone so far.

    The origin alone does not prove it: an image from before the origin fields edits the date and leaves ``zone``
    beside it.
    """
    stored, source_field = getattr(site, field), SOURCE_FIELDS.get(field)
    if stored is None or source_field is None or getattr(site, source_field) != "zone":
        return False
    reference = zone_reference_date(field, zone_doc, stored.year)
    return reference is not None and same_day_of_year(stored, reference)


def zone_frost_updates(
    site: Site, zone_doc: HardinessZone | None, year: int, *, previous_zone_doc: HardinessZone | None
) -> dict[str, Any]:
    """The frost dates a zone resolution writes: those a zone filled before, and unset ones of a site that takes them.

    A date a member entered, and one of unknown origin, is never in the result. Neither is a ``zone`` date that is
    not the reference value of the site's zone so far (*previous_zone_doc*), see :func:`is_zone_value`.
    """
    updates: dict[str, Any] = {}
    for field, source_field in SOURCE_FIELDS.items():
        if getattr(site, field) is None:
            if not takes_zone_dates(site):
                continue
        elif not is_zone_value(site, field, previous_zone_doc):
            continue
        reference = zone_reference_date(field, zone_doc, year)
        if reference is not None:
            updates[field] = reference
            updates[source_field] = "zone"
    return updates


def same_day_of_year(first: date, second: date) -> bool:
    return (first.month, first.day) == (second.month, second.day)
