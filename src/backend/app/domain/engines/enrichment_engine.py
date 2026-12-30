import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime

import structlog

from app.common.enums import USER_DATA_ORIGINS, DataOrigin, SyncStatus, SyncTrigger
from app.common.log_privacy import loggable_error
from app.data_access.arango.base_repository import get_all_pages
from app.data_access.arango.botanical_family_repository import ArangoBotanicalFamilyRepository
from app.domain.calculators.scientific_name import normalize_scientific_name
from app.domain.interfaces.enrichment_repository import IExternalMappingRepository, ISyncRunRepository
from app.domain.interfaces.external_source_adapter import ExternalSourceAdapter
from app.domain.interfaces.species_repository import ISpeciesRepository
from app.domain.models.enrichment import (
    ExternalMapping,
    ExternalSpeciesData,
    FieldMapping,
    SyncResult,
    SyncRun,
)

logger = structlog.get_logger()

ENRICHABLE_FIELDS = [
    "common_names",
    "genus",
    "growth_habit",
    "native_habitat",
    "hardiness_zones",
    "synonyms",
    "description",
    "taxonomic_authority",
    "taxonomic_status",
]


class EnrichmentEngine:
    """Sync external sources into the species catalogue (REQ-011).

    Every sync, scheduled or started by an admin, sends the names of the shipped
    species only (#3472, REQ-011 §1.3). A species a user created is a free text field:
    its name never leaves the installation through a sync, and data it was enriched
    with earlier stays as it is. ``shipped_names`` supplies the normalized names from the
    seed files; a name that is not among them is never sent, whatever the row says.
    """

    def __init__(
        self,
        species_repo: ISpeciesRepository,
        mapping_repo: IExternalMappingRepository,
        sync_run_repo: ISyncRunRepository,
        family_repo: ArangoBotanicalFamilyRepository | None = None,
        *,
        shipped_names: Callable[[], frozenset[str]],
    ) -> None:
        self._species_repo = species_repo
        self._mapping_repo = mapping_repo
        self._sync_run_repo = sync_run_repo
        self._family_repo = family_repo
        self._shipped_names = shipped_names

    def _ships(self, scientific_name: str) -> bool:
        return normalize_scientific_name(scientific_name) in self._shipped_names()

    def sync_source(
        self,
        adapter: ExternalSourceAdapter,
        full_sync: bool = False,
        triggered_by: SyncTrigger = SyncTrigger.MANUAL,
    ) -> SyncRun:
        run = self._sync_run_repo.create(
            SyncRun(
                source_key=adapter.source_key,
                status=SyncStatus.RUNNING,
                triggered_by=triggered_by,
                full_sync=full_sync,
                started_at=datetime.now(UTC),
            )
        )

        try:
            result = self._full_sync(adapter) if full_sync else self._incremental_sync(adapter)

            status = SyncStatus.SUCCESS if not result.errors else SyncStatus.PARTIAL
            run.status = status
            run.total_processed = result.total_processed
            run.new_mappings = result.new_mappings
            run.updated_mappings = result.updated_mappings
            run.errors = result.errors
            run.finished_at = datetime.now(UTC)

        except Exception as e:
            logger.error("sync_failed", source=adapter.source_key, error=loggable_error(e))
            run.status = SyncStatus.FAILED
            run.errors = [str(e)]
            run.finished_at = datetime.now(UTC)

        assert run.key is not None
        return self._sync_run_repo.update(run.key, run)

    def _incremental_sync(self, adapter: ExternalSourceAdapter) -> SyncResult:
        result = SyncResult()
        unmapped = self._mapping_repo.find_unmapped_species(adapter.source_key)

        for item in unmapped:
            species_key = item["_key"]
            scientific_name = item["scientific_name"]
            if not self._ships(scientific_name):
                continue
            try:
                enriched = adapter.enrich_species(scientific_name, full_sync=False)
                if not enriched:
                    continue

                self._apply_enrichment(species_key, adapter.source_key, enriched)
                result.new_mappings += 1
            except Exception as e:
                result.errors.append(f"Failed to sync {scientific_name}: {e}")
            result.total_processed += 1

        return result

    def _full_sync(self, adapter: ExternalSourceAdapter) -> SyncResult:
        result = SyncResult()
        # Every page, not the first 10000 (#2012); ``tenant_key=""`` is the global-only read. Rows of users that
        # carry no owner (v0036) are part of the global catalogue and told apart by their origin.
        # ``find_unmapped_species`` applies the same rule to the incremental sync.
        species_list = get_all_pages(self._species_repo, tenant_key="")

        for species in species_list:
            if species.origin in USER_DATA_ORIGINS or not self._ships(species.scientific_name):
                continue
            assert species.key is not None
            try:
                enriched = adapter.enrich_species(species.scientific_name, full_sync=True)
                if not enriched:
                    result.total_processed += 1
                    continue

                existing = self._mapping_repo.get_by_internal("species", species.key, adapter.source_key)

                if existing:
                    new_checksum = self._compute_checksum(enriched)
                    if existing.checksum != new_checksum:
                        self._apply_enrichment(species.key, adapter.source_key, enriched)
                        result.updated_mappings += 1
                else:
                    self._apply_enrichment(species.key, adapter.source_key, enriched)
                    result.new_mappings += 1
            except Exception as e:
                result.errors.append(f"Failed to sync {species.scientific_name}: {e}")
            result.total_processed += 1

        return result

    def _apply_enrichment(
        self, species_key: str, source_key: str, external_data: ExternalSpeciesData
    ) -> ExternalMapping:
        species = self._species_repo.get_by_key(species_key)
        if species is None:
            raise ValueError(f"Species {species_key} not found")

        field_mappings: dict[str, FieldMapping] = {}
        external_dict = external_data.model_dump()
        applied_any = False

        for field in ENRICHABLE_FIELDS:
            external_value = external_dict.get(field)
            if not external_value:
                continue

            local_value = getattr(species, field, None)
            is_empty = local_value is None or local_value == "" or local_value == []

            if is_empty:
                field_mappings[field] = FieldMapping(
                    external_value=external_value,
                    local_value=local_value,
                    confidence=0.9,
                    accepted=True,
                    accepted_at=datetime.now(UTC),
                )
                self._species_repo.update_field(species_key, field, external_value)
                applied_any = True
            else:
                field_mappings[field] = FieldMapping(
                    external_value=external_value,
                    local_value=local_value,
                    confidence=0.7,
                    accepted=False,
                )

        # family_key lookup: if external data has family_name and local family_key is empty
        if self._family_repo and external_data.family_name and not species.family_key:
            family = self._family_repo.get_by_name(external_data.family_name)
            if family and family.key:
                self._species_repo.update_field(species_key, "family_key", family.key)
                field_mappings["family_key"] = FieldMapping(
                    external_value=external_data.family_name,
                    local_value=None,
                    confidence=0.9,
                    accepted=True,
                    accepted_at=datetime.now(UTC),
                )
                applied_any = True

        # Promote the record's provenance to 'enrichment' (REQ-011) once external
        # data has actually been written into the species — this drives the
        # read-only origin chip in the frontend (UI-NFR-018). Only SYSTEM (seed)
        # records are promoted: a user-created ('tenant') species keeps its origin
        # so the owner never loses edit/delete rights to their own master data.
        if applied_any and species.origin == DataOrigin.SYSTEM:
            self._species_repo.update_field(species_key, "origin", DataOrigin.ENRICHMENT.value)

        existing = self._mapping_repo.get_by_internal("species", species_key, source_key)
        checksum = self._compute_checksum(external_data)

        if existing:
            existing.field_mappings = field_mappings
            existing.checksum = checksum
            existing.external_id = external_data.external_id
            assert existing.key is not None
            return self._mapping_repo.update(existing.key, existing)
        else:
            mapping = ExternalMapping(
                internal_collection="species",
                internal_key=species_key,
                source_key=source_key,
                external_id=external_data.external_id,
                field_mappings=field_mappings,
                checksum=checksum,
            )
            return self._mapping_repo.create(mapping)

    def accept_fields(self, species_key: str, source_key: str, fields: list[str]) -> ExternalMapping:
        mapping = self._mapping_repo.get_by_internal("species", species_key, source_key)
        if mapping is None:
            raise ValueError(f"No mapping found for species={species_key}, source={source_key}")

        applied_any = False
        for field in fields:
            fm = mapping.field_mappings.get(field)
            if fm and not fm.accepted and fm.external_value is not None:
                fm.accepted = True
                fm.accepted_at = datetime.now(UTC)
                self._species_repo.update_field(species_key, field, fm.external_value)
                applied_any = True

        # A manual field acceptance also writes external data into the species,
        # so mark its provenance as 'enrichment' (REQ-011) — but only for SYSTEM
        # (seed) records. A user-created ('tenant') species keeps its origin so the
        # owner never loses edit/delete rights to their own master data.
        if applied_any:
            species = self._species_repo.get_by_key(species_key)
            if species is not None and species.origin == DataOrigin.SYSTEM:
                self._species_repo.update_field(species_key, "origin", DataOrigin.ENRICHMENT.value)

        assert mapping.key is not None
        return self._mapping_repo.update(mapping.key, mapping)

    def reject_fields(self, species_key: str, source_key: str, fields: list[str]) -> ExternalMapping:
        mapping = self._mapping_repo.get_by_internal("species", species_key, source_key)
        if mapping is None:
            raise ValueError(f"No mapping found for species={species_key}, source={source_key}")

        for field in fields:
            if field in mapping.field_mappings:
                del mapping.field_mappings[field]

        assert mapping.key is not None
        return self._mapping_repo.update(mapping.key, mapping)

    @staticmethod
    def _compute_checksum(data: ExternalSpeciesData) -> str:
        normalized = json.dumps(data.model_dump(), sort_keys=True, default=str)
        return hashlib.sha256(normalized.encode()).hexdigest()
