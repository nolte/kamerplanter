"""One anchor for "does this location / slot belong to this tenant" (#1397).

``Location`` and ``Slot`` carry a ``tenant_key`` field that the write path never
fills. ``POST /t/{slug}/locations`` builds ``Location(**body.model_dump())`` and
``LocationCreate`` cannot carry a ``tenant_key`` — ``check_tenant_body_field``
(#1000) forbids it; ``create_slot`` and ``PUT /slots/{key}`` are the same shape.
So the field is ``""`` on every row an installation has ever written, and the
real anchor is the parent ``Site``, which is the only document in the chain that
carries the key.

Nine sites had read that empty field as if it meant something, in three
different directions — five refusing the tenant's **own** data, two holding a
condition that can never be true, and one projection quietly answering ``null``
where a name belongs. The count is why this is a module rather than a method on
one service: the services that need it hold an ``ISiteRepository`` but not each
other, and a sixth private copy is precisely what produced the nine.

**Why every refusal is a 404 naming the entity the caller asked for**, never the
site behind it: an absent location and a location under a foreign site must
answer identically, or the difference between the two messages is itself the
oracle the 404 exists to prevent.

**Why the resolvers raise.** A predicate returning ``True``/``False`` invites
each caller to decide what a ``False`` means, and that decision is exactly where
the nine sites diverged. The resolvers raise, and hand back the document so the
caller does not read it twice.

:func:`find_owned_location` is the deliberate exception, for the two callers
whose answer is genuinely not a refusal: a label that is shown or omitted, and a
system task that iterates every tenant and skips what is not the subject's. It
returns the document rather than a boolean, so neither has to read the row a
second time to use it — which is what a plain predicate would have cost them.
"""

from typing import Protocol

from pydantic import ValidationError as PydanticValidationError

from app.common.exceptions import NotFoundError, StoredDocumentInvalidError
from app.common.stored_documents import owned_or_conflict
from app.domain.models.site import Location, Site, Slot


class SiteAnchorSource(Protocol):
    """The three reads an ownership walk needs, and whose a location or site is that cannot be read.

    Narrower than ``ISiteRepository`` on purpose: this states what the anchor
    depends on, so a collaborator that satisfies it — a test double included —
    cannot drift into satisfying something larger by accident.
    """

    def get_site_by_key(self, key: str) -> Site | None: ...

    def get_location_by_key(self, key: str) -> Location | None: ...

    def get_slot_by_key(self, key: str) -> Slot | None: ...

    def stored_owner(self, key: str) -> str | None:
        """The tenant stored on the **site** ``key``."""

    def stored_location_site(self, key: str) -> str | None: ...


def _read_location(source: SiteAnchorSource, location_key: str, tenant_key: str) -> Location | None:
    """``get_location_by_key``, except that an unreadable location of another tenant reads as absent (#1061)."""
    return owned_or_conflict(
        lambda: source.get_location_by_key(location_key),
        lambda: bool(tenant_key) and source.stored_owner(source.stored_location_site(location_key) or "") == tenant_key,
        entity="Location",
        key=location_key,
    )


def require_owned_site(
    source: SiteAnchorSource,
    site_key: str,
    tenant_key: str,
    entity_name: str,
    entity_key: str,
) -> Site:
    """Resolve ``site_key`` and require it to belong to ``tenant_key``.

    ``entity_name`` / ``entity_key`` name the object the **caller** asked about,
    which is usually the location or slot whose site this is — see the module
    docstring for why the message must not name the site.
    """
    site = None
    if site_key and tenant_key:
        site = owned_or_conflict(
            lambda: source.get_site_by_key(site_key),
            lambda: source.stored_owner(site_key) == tenant_key,
            entity="Site",
            key=site_key,
        )
    # An empty ``tenant_key`` is no tenant (#2107): it used to match a legacy site
    # whose own ``tenant_key`` was ``""`` and hand out its tree.
    if site is None or site.tenant_key != tenant_key:
        raise NotFoundError(entity_name, entity_key)
    return site


def resolve_owned_location(
    source: SiteAnchorSource,
    location_key: str,
    tenant_key: str,
) -> Location:
    """The location behind ``location_key``, or ``NotFoundError``.

    Refuses when the location does not exist, when it names no site, and when
    that site belongs to another tenant — all three with the same answer.
    """
    location = _read_location(source, location_key, tenant_key) if location_key else None
    if location is None:
        raise NotFoundError("Location", location_key)
    require_owned_site(source, location.site_key, tenant_key, "Location", location_key)
    return location


def resolve_owned_slot(
    source: SiteAnchorSource,
    slot_key: str,
    tenant_key: str,
) -> tuple[Slot, Location]:
    """The slot behind ``slot_key`` and its location, or ``NotFoundError``.

    Two hops rather than one: a slot's tenant is its location's site's tenant.
    The location comes back because every caller so far needs it — to compare
    against a supplied ``location_key``, or to derive one.
    """
    slot = read_slot(source, slot_key, tenant_key) if slot_key else None
    if slot is None:
        raise NotFoundError("Slot", slot_key)
    location = _read_location(source, slot.location_key, tenant_key) if slot.location_key else None
    if location is None:
        raise NotFoundError("Slot", slot_key)
    require_owned_site(source, location.site_key, tenant_key, "Slot", slot_key)
    return slot, location


def read_slot(source: SiteAnchorSource, slot_key: str, tenant_key: str) -> Slot | None:
    """``get_slot_by_key``, except that a legacy slot of another tenant reads as absent (#2709).

    The slot read raises the 409 ``StoredDocumentInvalidError`` for a stored slot that fails validation, and it
    raises before any ownership is known. Answering that 409 to a foreign tenant would tell it the key exists
    (and which fields are broken) where an absent key answers 404 - the oracle this module exists to prevent.
    So the location named by the raw document decides: the tenant's own row raises the 409, anything else is
    ``None``. Ownership is *not* established for a readable slot; the caller still walks it.
    """
    try:
        return source.get_slot_by_key(slot_key)
    except StoredDocumentInvalidError as exc:
        location_key = exc.stored.get("location_key")
        if not location_key or find_owned_location(source, str(location_key), tenant_key) is None:
            return None
        raise


def find_owned_location(
    source: SiteAnchorSource,
    location_key: str,
    tenant_key: str,
) -> Location | None:
    """The location if it belongs to ``tenant_key``, else ``None`` — without raising.

    For a caller whose "no" is not a refusal. Absent, site-less and foreign all
    answer ``None``, because none of them is a location this tenant may be told
    about; a caller that needs to tell those apart wants
    :func:`resolve_owned_location` instead.
    """
    try:
        return resolve_owned_location(source, location_key, tenant_key)
    except NotFoundError:
        return None


class SiteAnchorBatchSource(SiteAnchorSource, Protocol):
    """The anchor reads plus one read of many locations by key (REQ-053 WP 7.1)."""

    def get_locations_by_keys(self, keys: list[str]) -> list[Location]: ...


def find_owned_locations(
    source: SiteAnchorBatchSource,
    location_keys: list[str],
    tenant_key: str,
) -> dict[str, Location]:
    """:func:`find_owned_location` for a set of keys: the owned ones by key, in one location read.

    The predicate is the same — the location's site exists and belongs to ``tenant_key`` — and each distinct
    site is resolved once through :func:`require_owned_site`. Absent, site-less and foreign keys are simply not
    in the answer; a caller that must name them compares against what it asked for.
    """
    wanted = sorted({key for key in location_keys if key})
    if not wanted or not tenant_key:
        return {}
    owned_site: dict[str, bool] = {}
    found: dict[str, Location] = {}
    try:
        locations = source.get_locations_by_keys(wanted)
    except PydanticValidationError:
        # One that cannot be read must not fail the set unless it is the tenant's own: ask for each.
        locations = [loc for key in wanted if (loc := find_owned_location(source, key, tenant_key)) is not None]
    for location in locations:
        site_key = location.site_key
        if site_key not in owned_site:
            try:
                require_owned_site(source, site_key, tenant_key, "Location", location.key or "")
                owned_site[site_key] = True
            except NotFoundError:
                owned_site[site_key] = False
        if owned_site[site_key] and location.key and location.key in wanted:
            found[location.key] = location
    return found


class LocationTreeSource(SiteAnchorSource, Protocol):
    """The anchor reads plus every location of one site."""

    def get_locations_by_site(self, site_key: str) -> list[Location]: ...


def location_subtree(locations: list[Location], root_key: str) -> list[str]:
    """``root_key`` and every location below it, by ``parent_location_key`` (a site holds a few hundred at most)."""
    children: dict[str, list[str]] = {}
    for location in locations:
        if location.key and location.parent_location_key:
            children.setdefault(location.parent_location_key, []).append(location.key)
    found = [root_key]
    for key in found:  # grows while iterating: a breadth-first walk
        found.extend(child for child in children.get(key, []) if child not in found)
    return found


def owned_location_subtree(source: LocationTreeSource, location_key: str, tenant_key: str) -> list[str]:
    """:func:`location_subtree` of a location ``tenant_key`` owns, else ``NotFoundError``."""
    location = resolve_owned_location(source, location_key, tenant_key)
    return location_subtree(source.get_locations_by_site(location.site_key), location.key or location_key)
