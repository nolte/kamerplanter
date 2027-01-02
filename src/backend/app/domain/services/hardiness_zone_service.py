"""REQ-039 — hardiness-zone service: catalog access + per-site auto-fill.

Bridges the pure :mod:`hardiness_zone_resolver` engine to persistence: it reads
a site's REQ-041 climate normals, derives the USDA half-zone, writes it back onto
the site (replacing the manual free-text ``climate_zone`` with a structured,
provenance-tracked ``hardiness_zone``) and maintains the ``located_in_zone`` edge.

Tenant isolation is fail-closed: a site whose ``tenant_key`` does not match the
caller is treated as absent (``NotFoundError``), never silently resolved.
A ``manual`` zone assignment is never overwritten by the automatic refresh.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.common.exceptions import NotFoundError, ValidationError
from app.common.stored_documents import owned_or_conflict
from app.data_access.arango.hardiness_zone_repository import ArangoHardinessZoneRepository
from app.domain.engines.hardiness_zone_resolver import derive_from_climate_normals
from app.domain.engines.site_frost_dates import zone_frost_updates
from app.domain.engines.site_hardiness_zone import climate_zone_after_derivation, manual_zone_updates
from app.domain.interfaces.climate_normal_repository import IClimateNormalRepository
from app.domain.interfaces.site_repository import ISiteRepository
from app.domain.models.hardiness_zone import HardinessZone
from app.domain.models.site import Site
from app.domain.services.climate_normal_fetcher import ClimateNormalFetcher


class HardinessZoneService:
    def __init__(
        self,
        zone_repo: ArangoHardinessZoneRepository,
        site_repo: ISiteRepository,
        climate_normal_repo: IClimateNormalRepository,
        normals_fetcher: ClimateNormalFetcher | None = None,
    ) -> None:
        self._zone_repo = zone_repo
        self._site_repo = site_repo
        self._climate_normal_repo = climate_normal_repo
        #: Optional on-demand climate-normals fetcher (REQ-041). When present, a
        #: ``resolve_for_site(fetch_if_missing=True)`` call fetches the site's
        #: normals from GPS before giving up with a 422.
        self._normals_fetcher = normals_fetcher

    # ── Catalog ──────────────────────────────────────────────────────────

    def list_zones(self) -> list[HardinessZone]:
        return self._zone_repo.get_all_zones()

    def get_zone(self, zone: str) -> HardinessZone:
        result = self._zone_repo.get_by_zone(zone)
        if result is None:
            raise NotFoundError("HardinessZone", zone)
        return result

    def catalog_entry(self, zone: str | None) -> HardinessZone | None:
        """Return the catalog entry for a zone label, or ``None`` (non-raising)."""
        if not zone:
            return None
        return self._zone_repo.get_by_zone(zone)

    # ── Per-site ─────────────────────────────────────────────────────────

    def _load_site(self, site_key: str, tenant_key: str) -> Site:
        """Tenant-guarded site load (fail-closed: foreign/unknown → 404).

        An empty ``tenant_key`` is the site's own one here, not a missing one: migration v0004 leaves it empty while
        an installation has no tenant yet, and the nightly run passes it on as it is stored. A route always has one.
        """
        site = owned_or_conflict(
            lambda: self._site_repo.get_site_by_key(site_key),
            lambda: self._site_repo.stored_owner(site_key) == tenant_key,
            entity="Site",
            key=site_key,
        )
        if site is None or site.tenant_key != tenant_key:
            raise NotFoundError("Site", site_key)
        return site

    def get_site_hardiness(self, site_key: str, tenant_key: str) -> tuple[Site, HardinessZone | None]:
        """Return the site plus its resolved zone catalog entry (or ``None``)."""
        site = self._load_site(site_key, tenant_key)
        return site, self.catalog_entry(site.effective_hardiness_zone)

    def resolve_for_site(
        self,
        site_key: str,
        *,
        tenant_key: str,
        force: bool = False,
        fetch_if_missing: bool = False,
    ) -> Site:
        """Derive the site's hardiness zone from its climate normals and persist it.

        A ``manual`` assignment is preserved unless ``force`` is set; one that only
        ``climate_zone`` holds so far is taken over as such (#3517). When
        ``fetch_if_missing`` is set and a fetcher is configured, the site's
        climate normals are fetched on demand from its GPS coordinates (REQ-041)
        before giving up. Raises :class:`ValidationError` (422) when no climate
        normals with a usable minimum temperature can be obtained.

        ``tenant_key`` is keyword-only (#2107): positionally beside ``site_key`` a
        swapped pair of ``str`` keys is invisible to the type checker.
        """
        site = self._load_site(site_key, tenant_key)

        if self._has_manual_zone(site) and not force:
            return self._with_manual_zone_stored(site_key, site)

        derivation = self._derive_zone(site_key, tenant_key)
        if derivation is None and fetch_if_missing and self._normals_fetcher is not None:
            # On-demand fetch straight from the site's GPS, then retry the
            # derivation on the freshly-persisted normals.
            self._normals_fetcher.fetch_for_site(site)
            derivation = self._derive_zone(site_key, tenant_key)
        if derivation is None:
            raise ValidationError(
                "Für diesen Standort liegen noch keine Klimanormale mit verwertbarer "
                "Minimaltemperatur vor. Bitte zuerst die Klimanormale abrufen (REQ-041).",
                details=[{"field": "climate_normals", "reason": "missing", "code": "not_available"}],
            )
        zone_label, mean_minimum = derivation
        now = datetime.now(UTC)
        # The fetch above can take seconds. The site is read again so that a zone or a frost date a member
        # entered meanwhile is neither filled over nor written back from the stale copy (#3467).
        site = self._load_site(site_key, tenant_key)
        if self._has_manual_zone(site) and not force:
            return self._with_manual_zone_stored(site_key, site)

        zone_doc = self._zone_repo.get_by_zone(zone_label)
        previous_zone_doc = self.catalog_entry(site.effective_hardiness_zone)
        updated = site.model_copy(
            update={
                "hardiness_zone": zone_label,
                # Keep the legacy free-text field in sync so consumers that still
                # read ``climate_zone`` (and the winter-hardiness ampel fallback)
                # stay consistent with the structured zone. Free text in it is kept (#3517).
                "climate_zone": climate_zone_after_derivation(site, zone_label, force=force),
                "hardiness_zone_source": "derived_gps",
                "hardiness_zone_resolved_at": now,
                "mean_annual_minimum_c": mean_minimum,
                **zone_frost_updates(site, zone_doc, now.year, previous_zone_doc=previous_zone_doc),
            }
        )
        saved = self._site_repo.update_site(site_key, updated)
        self._zone_repo.assign_site_to_zone(site_key, zone_label, source="derived_gps", resolved_at=now)
        return saved

    @staticmethod
    def _has_manual_zone(site: Site) -> bool:
        return site.hardiness_zone_source == "manual" and site.effective_hardiness_zone is not None

    def _with_manual_zone_stored(self, site_key: str, site: Site) -> Site:
        """Store a zone that only ``climate_zone`` holds as the manual zone it is; any other site is left alone.

        Before #3517 the site form wrote nothing else. Derived away, the choice would be lost; merely skipped, its
        frost dates would stay empty, because nothing fills them for a manual zone.
        """
        zone = site.effective_hardiness_zone
        if site.hardiness_zone or zone is None:
            return site
        zone_doc, now = self.catalog_entry(zone), datetime.now(UTC)
        updates = manual_zone_updates(zone, site.climate_zone) | zone_frost_updates(
            site, zone_doc, now.year, previous_zone_doc=zone_doc
        )
        saved = self._site_repo.update_site(site_key, site.model_copy(update=updates))
        if zone_doc is not None:
            self._zone_repo.assign_site_to_zone(site_key, zone, source="manual", resolved_at=now)
        return saved

    def _derive_zone(self, site_key: str, tenant_key: str) -> tuple[str, float] | None:
        """Pick the first climate-normal record that yields a usable minimum."""
        normals = self._climate_normal_repo.get_by_site(site_key, tenant_key)
        for normal in normals:
            derivation = derive_from_climate_normals(normal)
            if derivation is not None:
                return derivation
        return None
