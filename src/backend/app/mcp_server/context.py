"""REQ-033 MCP tool execution context.

A :class:`ToolContext` carries the authenticated principal plus the **one**
membership this call acts in into a tool handler, and lazily exposes the
existing domain services the tool delegates to. The MCP layer never
re-implements business logic (§1 grundprinzipien) — it is a thin aggregation
layer that calls the same services the REST API uses, so tenant isolation,
validation and permission invariants are inherited unchanged.

A principal may hold several memberships (§4.3). The dispatcher resolves exactly
one of them per call and hands it in here, so a tool can only ever see a single
tenant and cannot widen its own scope: ``ctx.tenant_key`` is the resolved
membership's, never a caller-supplied value.

Services are resolved through the standard ``app.common.dependencies`` factories,
but can be overridden in the constructor for isolated unit tests.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from app.common.enums import TenantRole
from app.common.exceptions import NotFoundError
from app.common.locale import DEFAULT_LOCALE
from app.mcp_server.principal import McpPrincipal, McpTenantMembership

if TYPE_CHECKING:
    from app.data_access.arango.mcp_repository import ArangoMcpAuditRepository
    from app.domain.interfaces.knowledge_service import IKnowledgeService
    from app.domain.services.attachment_service import AttachmentService
    from app.domain.services.calendar_service import CalendarService
    from app.domain.services.care_reminder_service import CareReminderService
    from app.domain.services.feeding_service import FeedingService
    from app.domain.services.fertilizer_service import FertilizerService
    from app.domain.services.garden_plan_service import GardenPlanService
    from app.domain.services.glossary_service import GlossaryService
    from app.domain.services.hardiness_zone_service import HardinessZoneService
    from app.domain.services.harvest_service import HarvestService
    from app.domain.services.ipm_service import IpmService
    from app.domain.services.nutrient_plan_service import NutrientPlanService
    from app.domain.services.observation_service import ObservationService
    from app.domain.services.overwintering_profile_service import OverwinteringProfileService
    from app.domain.services.phase_sequence_service import PhaseSequenceService
    from app.domain.services.phase_service import PhaseService
    from app.domain.services.plant_diary_service import PlantDiaryService
    from app.domain.services.plant_instance_service import PlantInstanceService
    from app.domain.services.planting_run_service import PlantingRunService
    from app.domain.services.sensor_service import SensorService
    from app.domain.services.site_service import SiteService
    from app.domain.services.species_service import SpeciesService
    from app.domain.services.starter_kit_service import StarterKitService
    from app.domain.services.substrate_service import SubstrateService
    from app.domain.services.succession_plan_service import SuccessionPlanService
    from app.domain.services.task_service import TaskService


class ToolContext:
    """Per-call context handed to every MCP tool handler."""

    def __init__(
        self,
        principal: McpPrincipal,
        membership: McpTenantMembership | None = None,
        *,
        services: dict[str, Any] | None = None,
        language: str | None = None,
    ) -> None:
        self.principal = principal
        self.membership = membership
        self._services: dict[str, Any] = dict(services or {})
        #: The request's language (``Accept-Language`` / ``?locale=``, resolved by
        #: ``get_request_locale``) for names a tool words on the server (#2945, #2936);
        #: the canonical language when the call carries none (a direct dispatch).
        self.language: str = language or DEFAULT_LOCALE

    # ── acting-tenant shortcuts ──────────────────────────────────────────
    def _require_membership(self) -> McpTenantMembership:
        if self.membership is None:
            # A tenant-agnostic tool (global catalogue data) asked for a tenant.
            # That is a wiring bug, not a caller error — fail loudly.
            raise RuntimeError("This tool is not tenant-scoped; no acting tenant was bound to the context.")
        return self.membership

    @property
    def tenant_key(self) -> str:
        return self._require_membership().tenant_key

    @property
    def tenant_slug(self) -> str:
        return self._require_membership().tenant_slug

    @property
    def role(self) -> TenantRole:
        return self._require_membership().role

    def catalogue_tenant_key(self, tenant: str | None) -> str:
        """Resolve a :class:`CatalogueToolInput` ``tenant`` to a read scope (#1121).

        Returns the ``tenant_key`` to hand a hybrid-catalogue read:

        * ``None`` → ``""``. The shared seed catalogue, which is what these tools
          returned before #1121 and what an existing global-only client is
          calling them for. Absence narrows; it is never an error.
        * a slug the principal is a member of → that tenant's key, so the read
          unions the tenant's own rows with the global ones.
        * anything else → :class:`NotFoundError`.

        The refusal is ``not_found`` and never ``permission.denied``, and it is
        the *same* answer a slug naming no tenant at all gets. Otherwise the two
        cases would be distinguishable and this tool would become the tenant
        directory that §8.8 Szenario 6 forbids — the more so here, because these
        tools are reachable by every principal, including one with no membership
        anywhere.

        Deliberately resolved in the handler rather than by the dispatcher's
        tenant binding: that binding *requires* a tenant and refuses an ambiguous
        omission, which is correct for a tool acting inside a tenant and wrong for
        one whose no-tenant answer is a real answer. See
        :class:`~app.mcp_server.base.CatalogueToolInput`.
        """
        if tenant is None:
            return ""
        membership = self.principal.membership_for(tenant)
        if membership is None:
            raise NotFoundError("Tenant", tenant)
        return membership.tenant_key

    # ── service resolution ───────────────────────────────────────────────
    def _service(self, name: str) -> Any:
        if name not in self._services:
            from app.common import dependencies as deps

            factory = getattr(deps, f"get_{name}")
            self._services[name] = factory()
        return self._services[name]

    @property
    def species_service(self) -> SpeciesService:
        return cast("SpeciesService", self._service("species_service"))

    @property
    def plant_service(self) -> PlantInstanceService:
        return cast("PlantInstanceService", self._service("plant_instance_service"))

    @property
    def site_service(self) -> SiteService:
        return cast("SiteService", self._service("site_service"))

    @property
    def garden_plan_service(self) -> GardenPlanService:
        """The site's garden plan and its transactional batch — the path a location with a geometry takes."""
        return cast("GardenPlanService", self._service("garden_plan_service"))

    @property
    def succession_plan_service(self) -> SuccessionPlanService:
        return cast("SuccessionPlanService", self._service("succession_plan_service"))

    @property
    def harvest_service(self) -> HarvestService:
        return cast("HarvestService", self._service("harvest_service"))

    @property
    def task_service(self) -> TaskService:
        return cast("TaskService", self._service("task_service"))

    @property
    def planting_run_service(self) -> PlantingRunService:
        return cast("PlantingRunService", self._service("planting_run_service"))

    @property
    def care_service(self) -> CareReminderService:
        return cast("CareReminderService", self._service("care_reminder_service"))

    @property
    def nutrient_plan_service(self) -> NutrientPlanService:
        return cast("NutrientPlanService", self._service("nutrient_plan_service"))

    @property
    def calendar_service(self) -> CalendarService:
        return cast("CalendarService", self._service("calendar_service"))

    @property
    def ipm_service(self) -> IpmService:
        return cast("IpmService", self._service("ipm_service"))

    @property
    def fertilizer_service(self) -> FertilizerService:
        return cast("FertilizerService", self._service("fertilizer_service"))

    @property
    def substrate_service(self) -> SubstrateService:
        return cast("SubstrateService", self._service("substrate_service"))

    @property
    def feeding_service(self) -> FeedingService:
        """Fertigation records — amount, EC/pH before/after, runoff, tank reference.

        The same service ``/t/{slug}/feeding-events`` uses. Its plant-scoped read
        (:meth:`FeedingService.get_by_plant`) takes ``tenant_key`` keyword-only
        and without a default since #927, so a tool cannot read another tenant's
        fertigation record by forgetting an argument.
        """

        return cast("FeedingService", self._service("feeding_service"))

    @property
    def observation_service(self) -> ObservationService:
        """Time-series sensor readings (TimescaleDB, REQ-005).

        Degrades to a null repository when no TimescaleDB is configured, so a
        reading tool must treat "no samples" and "no time-series backend" as
        different answers rather than assuming the first.
        """

        return cast("ObservationService", self._service("observation_service"))

    @property
    def sensor_service(self) -> SensorService:
        """Sensor master data — which sensors sit at a site, location or tank."""

        return cast("SensorService", self._service("sensor_service"))

    @property
    def knowledge_service(self) -> IKnowledgeService:
        """Async RAG port to the Knowledge-Service microservice (REQ-031 §4.1).

        Deliberately the **async** ``IKnowledgeService`` adapter and not the
        synchronous ``KnowledgeServiceClient`` the REST proxy uses: a tool handler
        runs on the event loop, and the sync client would block it for the whole
        round-trip. The adapter also carries the per-call timeout, the retry and
        the circuit breaker the sync client lacks (NFR-007).
        """

        return cast("IKnowledgeService", self._service("knowledge_service_adapter"))

    @property
    def overwintering_service(self) -> OverwinteringProfileService:
        return cast("OverwinteringProfileService", self._service("overwintering_profile_service"))

    @property
    def starter_kit_service(self) -> StarterKitService:
        return cast("StarterKitService", self._service("starter_kit_service"))

    @property
    def phase_sequence_service(self) -> PhaseSequenceService:
        return cast("PhaseSequenceService", self._service("phase_sequence_service"))

    @property
    def hardiness_zone_service(self) -> HardinessZoneService:
        return cast("HardinessZoneService", self._service("hardiness_zone_service"))

    @property
    def glossary_service(self) -> GlossaryService:
        return cast("GlossaryService", self._service("glossary_service"))

    @property
    def plant_diary_service(self) -> PlantDiaryService:
        """Diary entries incl. the REQ-050 analysis state machine, lease and CAS."""

        return cast("PlantDiaryService", self._service("plant_diary_service"))

    @property
    def attachment_service(self) -> AttachmentService:
        """Attachment records and their thumbnail renditions (NFR-013).

        REQ-050 §4.4 delivers renditions only, never originals — that constraint
        lives in the tool, not here; this is the same service the REST attachment
        endpoints use.
        """

        return cast("AttachmentService", self._service("attachment_service"))

    @property
    def phase_service(self) -> PhaseService:
        """Growth phases; resolves a plant's current phase across both key-spaces."""

        return cast("PhaseService", self._service("phase_service"))

    @property
    def mcp_audit_repo(self) -> ArangoMcpAuditRepository:
        return cast("ArangoMcpAuditRepository", self._service("mcp_audit_repo"))

    # ── deep-link helpers (§2.6) ─────────────────────────────────────────
    def global_link(self, path: str, *, tenant: str | None = None) -> dict[str, str]:
        """A link to a route outside ``/t/{slug}/`` (catalogues, a plant's phases).

        Tenant-agnostic tools have no membership bound, so they cannot use
        :meth:`api_link` — it would raise. Reaching for the wrong helper is easy
        to do and the failure only appears on the real dispatch path, so
        ``test_no_global_tool_uses_a_tenant_bound_link`` guards the choice.

        Such a path cannot name the garden, yet several of these routes answer per
        garden: they read it from the ``X-Active-Tenant`` header, and without it a
        record of the garden is 404 (#3516). The link therefore carries the bound
        garden in ``tenant``; a :class:`CatalogueToolInput` tool, which has none
        bound, hands over the ``tenant`` of its call.
        """

        link = {"type": "api", "url": f"/api/v1{path}"}
        membership = self.membership or (self.principal.membership_for(tenant) if tenant else None)
        if membership is not None:
            link["tenant"] = membership.tenant_slug
        return link

    def ui_link(self, path: str) -> dict[str, str]:
        """A link to a page of the web interface, and the garden it belongs to.

        ``path`` is a route of ``AppRoutes.tsx`` (``#tab`` allowed), written at the
        call: ``test_mcp_ui_links_reach_a_page`` compares every call with the route
        table. The address puts the garden in front of it (``/t/{slug}/…``, #3518):
        the interface selects that garden, after a question when another one is
        selected, and passes on to the page. ``tenant`` names the garden as a field
        as well, for a client that does not read addresses.
        """

        return {"type": "ui", "url": f"/t/{self.tenant_slug}{path}", "tenant": self.tenant_slug}

    def api_link(self, path: str) -> dict[str, str]:
        return {"type": "api", "url": f"/api/v1/t/{self.tenant_slug}{path}"}
