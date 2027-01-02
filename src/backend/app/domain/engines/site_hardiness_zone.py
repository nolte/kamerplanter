"""Which hardiness zone a write leaves on a site (REQ-039 §2, #3517).

A site carries its zone twice: ``hardiness_zone`` is the one every reader prefers, ``climate_zone`` the older field,
which may also hold free text. The site form and older clients know only the latter. These rules keep the two in step
for the writers: creating and editing a site, and the derivation from climate normals. Pure functions.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from app.domain.models.site import Site, hardiness_zone_label

#: The fields that describe how a *derived* zone came about, as a manual zone and no zone leave them.
_NOT_DERIVED: dict[str, Any] = {"hardiness_zone_resolved_at": None, "mean_annual_minimum_c": None}


def climate_zone_beside(zone: str, text: str) -> str:
    """What ``climate_zone`` holds once *zone* applies: the zone, unless *text* is free text, which is kept."""
    return text if text and hardiness_zone_label(text) is None else zone


def climate_zone_after_derivation(site: Site, zone: str, *, force: bool) -> str:
    """What ``climate_zone`` holds after *zone* was derived for *site*.

    A label beside another ``hardiness_zone`` was chosen in the form before #3517 and had no effect. The periodic run
    must not remove it unseen, so only a forced derivation, which somebody asked for, replaces it.
    """
    text = hardiness_zone_label(site.climate_zone) or site.climate_zone
    differs = bool(site.hardiness_zone and text and text != site.hardiness_zone)
    return site.climate_zone if differs and not force else climate_zone_beside(zone, site.climate_zone)


def manual_zone_updates(zone: str, text: str) -> dict[str, Any]:
    """The site fields of a zone somebody chose; *text* is the content of ``climate_zone`` so far."""
    return {
        "hardiness_zone": zone,
        "climate_zone": climate_zone_beside(zone, text),
        "hardiness_zone_source": "manual",
        **_NOT_DERIVED,
    }


def created_zone_updates(site: Site) -> dict[str, Any]:
    """The zone fields of a new site: a zone in either field is a manual one, free text is none."""
    if site.effective_hardiness_zone is None:
        return {}
    return manual_zone_updates(site.effective_hardiness_zone, site.climate_zone)


@dataclass(frozen=True)
class ZoneEdit:
    """What an edit does to the zone fields of a site."""

    #: The value of every zone field after the edit; ``None`` clears a field.
    updates: dict[str, Any]
    #: The fields the edit does not change. They are left out of the write, so that a zone derived since the site was
    #: read is not reverted.
    untouched: tuple[str, ...] = ()


def edited_zone(site: Site, existing: Site, sent: Collection[str] | None) -> ZoneEdit:
    """What an edit does to the zone.

    *site* holds the values of the edit body, *sent* names the fields the body carried (``None``: every field but an
    unset ``hardiness_zone``). Only a value that differs from the stored one is a choice: clients send the fields back
    with every save, and a derived zone must survive that. A zone that only ``climate_zone`` holds (a site stored
    before #3517) is taken over as the manual zone it is.
    """
    text = site.climate_zone if sent is None or "climate_zone" in sent else existing.climate_zone
    label, stored_label = hardiness_zone_label(text), hardiness_zone_label(existing.climate_zone)
    text_changed = (label or text) != (stored_label or existing.climate_zone)
    chosen = site.hardiness_zone if site.hardiness_zone != existing.hardiness_zone else None
    if chosen is None and (text_changed or existing.hardiness_zone is None):
        chosen = label
    if chosen is not None:
        return ZoneEdit(manual_zone_updates(chosen, text))
    if not text and site.hardiness_zone is None:
        # ``climate_zone`` may be empty beside a stored zone (emptied before #3517); both sent empty clear it as well.
        both_empty = sent is not None and {"climate_zone", "hardiness_zone"} <= set(sent)
        if text_changed or (both_empty and existing.hardiness_zone is not None):
            no_zone = {"hardiness_zone": None, "climate_zone": "", "hardiness_zone_source": "manual"}
            return ZoneEdit(no_zone | _NOT_DERIVED)
    kept = {name: getattr(existing, name) for name in ("hardiness_zone", "hardiness_zone_source", *_NOT_DERIVED)}
    if text_changed and text:
        return ZoneEdit(kept | {"climate_zone": text}, untouched=tuple(kept))
    kept["climate_zone"] = existing.climate_zone
    return ZoneEdit(kept, untouched=tuple(kept))
