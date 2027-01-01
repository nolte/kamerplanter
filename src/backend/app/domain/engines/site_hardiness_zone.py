"""Which hardiness zone a write leaves on a site (REQ-039 §2, #3517).

A site carries its zone twice: ``hardiness_zone`` is the one every reader prefers, ``climate_zone`` the older field,
which may also hold free text. The site form and older clients know only the latter. These rules keep the two in step
for the writers: creating and editing a site, and the derivation from climate normals. Pure functions.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from app.domain.models.site import Site, is_hardiness_zone_label

#: The fields that describe how a *derived* zone came about, as a manual zone and no zone leave them.
_NOT_DERIVED: dict[str, Any] = {"hardiness_zone_resolved_at": None, "mean_annual_minimum_c": None}


def climate_zone_beside(zone: str, text: str) -> str:
    """What ``climate_zone`` holds once *zone* applies: the zone, unless *text* is free text, which is kept."""
    return text if text and not is_hardiness_zone_label(text) else zone


def climate_zone_after_derivation(site: Site, zone: str, *, force: bool) -> str:
    """What ``climate_zone`` holds after *zone* was derived for *site*.

    A label beside another ``hardiness_zone`` was chosen in the form before #3517 and had no effect. The periodic run
    must not remove it unseen, so only a forced derivation, which somebody asked for, replaces it.
    """
    differs = bool(site.hardiness_zone and site.climate_zone and site.climate_zone != site.hardiness_zone)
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


def edited_zone_updates(site: Site, existing: Site, sent: Collection[str] | None) -> dict[str, Any]:
    """The zone fields an edit writes; ``None`` in the result clears a field.

    *site* holds the values of the edit body, *sent* names the fields the body carried (``None``: every field but an
    unset ``hardiness_zone``). A field counts as chosen when it is sent and, for ``climate_zone``, differs from the
    stored one: an older client sends ``climate_zone`` back with every save, and a derived zone must survive that.
    """
    text = site.climate_zone if sent is None or "climate_zone" in sent else existing.climate_zone
    text_changed = text != existing.climate_zone
    chosen = site.hardiness_zone
    if text_changed and is_hardiness_zone_label(text) and chosen in (None, existing.hardiness_zone):
        chosen = text
    if chosen is not None:
        return manual_zone_updates(chosen, text)
    # ``climate_zone`` may be empty beside a stored zone (emptied before #3517); both sent empty clear it as well.
    both_empty = not text and sent is not None and {"climate_zone", "hardiness_zone"} <= set(sent)
    if not text and (text_changed or both_empty):
        return {
            "hardiness_zone": None,
            "climate_zone": "",
            "hardiness_zone_source": "manual",
            **_NOT_DERIVED,
        }
    return {
        "hardiness_zone": existing.hardiness_zone,
        "climate_zone": text,
        "hardiness_zone_source": existing.hardiness_zone_source,
        **{field: getattr(existing, field) for field in _NOT_DERIVED},
    }
