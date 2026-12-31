from __future__ import annotations

from collections.abc import Callable, Collection
from datetime import UTC, datetime
from functools import partial
from typing import TYPE_CHECKING

import structlog

from app.common.datetimes import ensure_aware_utc, today_utc
from app.common.enums import (
    FailureCauseClass,
    PathogenConfirmationSource,
    SoilHazard,
    TerminationCause,
    TerminationType,
    TransitionTrigger,
)
from app.common.exceptions import DuplicateError, InvalidStatusTransitionError, NotFoundError, ValidationError
from app.common.log_privacy import log_tenant, loggable_error
from app.common.stored_documents import owned_or_conflict
from app.common.tenant_guard import verify_tenant_ownership
from app.common.types import PlantID, SlotKey, SpeciesKey
from app.data_access.arango.base_repository import get_all_pages
from app.domain.engines.companion_planting_engine import CompanionPlantingEngine
from app.domain.engines.crop_rotation_validator import CropRotationValidator, FamilySource
from app.domain.engines.cyclic_lifecycle_engine import CyclicLifecycleEngine
from app.domain.engines.failure_cause_engine import FailureCauseEngine, find_failure_cause_violations
from app.domain.engines.frost_exposure_resolver import resolve_frost_exposure
from app.domain.engines.nutrient_plan_engine import PlanPosition
from app.domain.engines.phase_key_resolver import PhaseKeyResolver
from app.domain.engines.phase_transition_engine import PhaseTransitionEngine
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.interfaces.planting_reservation_repository import IPlantingReservationRepository
from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.interfaces.site_repository import ISiteRepository
from app.domain.interfaces.species_repository import ISpeciesRepository
from app.domain.interfaces.task_repository import ITaskRepository
from app.domain.models.failure_cause import TerminationOptions
from app.domain.models.phase import PhaseHistory
from app.domain.models.phase_sequence import linear_path
from app.domain.models.plant_instance import EDITABLE_FIELDS, END_FIELDS, PlantInstance
from app.domain.models.propagation import PropagationEvent
from app.domain.models.site import Location
from app.domain.models.species import Cultivar, Species
from app.domain.models.survival_stats import (
    PhaseLossCount,
    SurvivalStats,
    TerminationCauseCount,
    TerminationTypeCount,
)
from app.domain.services.location_ownership import require_owned_site
from app.domain.services.plant_hemisphere import hemisphere_of_plant
from app.domain.services.propagation_service import PropagationService
from app.domain.services.slot_occupancy import plants_standing_on, require_free_position
from app.domain.services.species_visibility import readable_cultivar, readable_species

if TYPE_CHECKING:
    from app.domain.services.notification_propagation_service import NotificationPropagationService
    from app.domain.services.overwintering_materializer import OverwinteringMaterializer
    from app.domain.services.overwintering_profile_service import OverwinteringProfileService
    from app.domain.services.species_service import SpeciesService
    from app.domain.services.substrate_service import SubstrateService

logger = structlog.get_logger()


class PlantInstanceService:
    def __init__(
        self,
        plant_repo: IPlantInstanceRepository,
        site_repo: ISiteRepository,
        rotation_validator: CropRotationValidator,
        companion_engine: CompanionPlantingEngine,
        phase_repo: IPhaseRepository | None = None,
        phase_seq_repo: IPhaseSequenceRepository | None = None,
        task_repo: ITaskRepository | None = None,
        species_repo: ISpeciesRepository | None = None,
        planting_run_repo: IPlantingRunRepository | None = None,
        photo_cleanup: Callable[[PlantInstance], None] | None = None,
        care_profile_bootstrap: Callable[[PlantInstance], None] | None = None,
        propagation_service: PropagationService | None = None,
        overwintering_materializer: OverwinteringMaterializer | None = None,
        overwintering_service: OverwinteringProfileService | None = None,
        substrate_service: SubstrateService | None = None,
        species_service: SpeciesService | None = None,
        reservation_repo: IPlantingReservationRepository | None = None,
        family_repo: FamilySource | None = None,
        notifications: NotificationPropagationService | None = None,
    ) -> None:
        self._repo = plant_repo
        # REQ-030 §3.8b (#3473): the notifications of a task that goes with its plant. Wired in production.
        self._notifications = notifications
        # REQ-053 §11.3a Nr. 1 (#2888 F-19): the plant's botanical family decides whether an ``unknown`` loss
        # gets the wilt follow-up. Optional like the other catalogue reads; without it no family is wilt-prone.
        self._family_repo = family_repo
        self._failure_cause = FailureCauseEngine()
        # REQ-053 GP-UX-071 (#2913): a position a live run reserves takes no single plant. Optional so the service
        # stays constructible in pure-domain contexts; wired in production (`get_plant_instance_service`).
        self._reservation_repo = reservation_repo
        self._site_repo = site_repo
        self._rotation = rotation_validator
        self._companion = companion_engine
        self._phase_repo = phase_repo
        self._phase_seq_repo = phase_seq_repo
        # Resolves a phase key across the PhaseSequenceEntry and legacy GrowthPhase
        # key-spaces (#579) — only usable when a phase repo is wired.
        self._phase_resolver = PhaseKeyResolver(phase_repo, phase_seq_repo) if phase_repo else None
        self._task_repo = task_repo
        self._species_repo = species_repo
        self._run_repo = planting_run_repo
        # REQ-047 §3.4 — eager overwintering automation. Both are optional so the
        # service stays usable in overwintering-less contexts (tests / internal
        # callers): the materialiser derives the winter profile when a plant lands
        # on an outdoor/greenhouse site, the profile service removes a purely
        # auto-generated profile when it is moved back indoors.
        self._overwintering_materializer = overwintering_materializer
        self._overwintering_service = overwintering_service
        # REQ-003 D10 / REQ-017 — clonal-continuation collaborators. The engine
        # is pure (the terminal decision); the PropagationEvent persistence is
        # optional so the service stays usable in propagation-less contexts.
        self._cyclic = CyclicLifecycleEngine()
        self._propagation = propagation_service
        # REQ-034 §2.1 / AC-08 — cascade gallery-photo deletion when an instance
        # is removed. Injected to avoid a service→service import cycle; no-op
        # when unwired (keeps the service usable in photo-less contexts).
        self._photo_cleanup = photo_cleanup
        #: REQ-022 — gives a new plant its care profile. A callable rather than the
        #: service, for the same reason ``photo_cleanup`` is one: importing
        #: ``CareReminderService`` here would close an import cycle.
        self._care_profile_bootstrap = care_profile_bootstrap
        # #1335 — the resolvers for the caller-supplied catalogue references a plant
        # carries. Optional, like every other collaborator here, so the service stays
        # constructible in pure-domain contexts; the production wiring supplies both
        # and an absence check pins that, so the escape cannot become the default.
        # One resolver per catalogue reference, bound once. A mapping rather than the
        # ``if/elif`` chain this started as: that chain had no ``else``, so a field
        # it did not name fell through unchecked and looked exactly like a field that
        # passed. A missing entry here is reported where the skip happens.
        self._reference_resolvers = self._build_reference_resolvers(substrate_service, species_service)

    def list_plants(self, offset: int = 0, limit: int = 50, tenant_key: str = "") -> tuple[list[PlantInstance], int]:
        return self._repo.get_all(offset, limit, tenant_key=tenant_key)

    def list_plants_window(
        self,
        *,
        tenant_key: str,
        offset: int = 0,
        limit: int = 50,
        after: str | None = None,
        location_key: str | None = None,
    ) -> list[PlantInstance]:
        """One ``_key``-ordered page of the tenant's plants without the count query (MT-035, #2131).

        The list route answers a bare array, so the ``total`` :meth:`list_plants` pays a
        second scan for is never read; ``after`` pages by keyset instead of offset.
        ``location_key`` narrows the page to the plants at that location (#3015): the
        location view filtered the whole tenant's list client-side.
        """
        if location_key:
            return self._repo.list_window_at_location(
                tenant_key=tenant_key, location_key=location_key, offset=offset, limit=limit, after=after
            )
        return self._repo.list_window(offset=offset, limit=limit, tenant_key=tenant_key, after=after)

    def run_refs_for_plants(self, plant_keys: list[str], *, tenant_key: str) -> dict[str, list[dict[str, str]]]:
        """``plant_key`` → the ``{key, name, status}`` of the tenant's runs it is attached to, newest first (#3015).

        One read for a page of the plant list, which used to fetch the plants of every run to label its rows. Empty
        without a wired run repository (a pure-domain service), so a row then carries no run rather than failing.
        """
        if self._run_repo is None or not plant_keys:
            return {}
        return self._run_repo.get_run_refs_for_plants(plant_keys, tenant_key=tenant_key)

    def slot_refs_for_plants(self, slot_keys: list[str], *, tenant_key: str) -> dict[str, dict[str, str]]:
        """``slot_key`` → the ``{slot_id, location_key}`` of the tenant's slots among ``slot_keys`` (#3015).

        One read for a page of the plant list, which used to read every slot on its own to label its rows. A
        key that is not a slot of the tenant is absent, so its row carries no slot label.
        """
        distinct = sorted(set(slot_keys))
        if not distinct:
            return {}
        return self._site_repo.get_slot_refs(distinct, tenant_key=tenant_key)

    def list_all_plants(self, tenant_key: str) -> list[PlantInstance]:
        """Every plant of ``tenant_key``, page by page — for aggregates (#2025).

        :meth:`list_plants` returns one page; a per-location count built from a single
        fixed window of 10000 silently undercounted past it.
        """
        return get_all_pages(self._repo, tenant_key=tenant_key)

    def get_plant(self, key: PlantID, tenant_key: str = "") -> PlantInstance:
        return self._get_owned_plant(key, tenant_key) if tenant_key else self._repo.get_or_raise(key)

    def _get_owned_plant(self, key: PlantID, tenant_key: str) -> PlantInstance:
        """Load a plant ``tenant_key`` owns, for a write (#2107).

        Unconditional, unlike :meth:`get_plant`'s ``if tenant_key``: an empty tenant
        is refused by :func:`verify_tenant_ownership` like a foreign one, so a write
        path can never skip the check by passing nothing. A stored plant that no longer satisfies the model is the
        409 for its tenant and the 404 for every other (#1061).
        """
        plant = owned_or_conflict(
            lambda: self._repo.get_or_raise(key),
            lambda: bool(tenant_key) and self._repo.stored_owner(key) == tenant_key,
            entity="PlantInstance",
            key=key,
        )
        if plant is None:
            raise NotFoundError("PlantInstance", key)
        verify_tenant_ownership(plant, tenant_key, "PlantInstance")
        return plant

    def _verify_site_ownership(self, plant: PlantInstance) -> None:
        """Re-verify a client-supplied ``site_key`` belongs to the plant's tenant (#719).

        Mirrors the location #717 fix and the create/update asymmetry it closed: a
        ``site_key`` taken from the request body must never move (or create) a plant
        onto a site owned by another tenant (IDOR). Unlike ``Location`` documents —
        which persist an empty ``tenant_key`` and are only tenant-verified through
        their parent site (#706) — ``Site`` documents carry a real ``tenant_key``, so
        ownership is anchored directly on the resolved site here and the guard is not
        inert. Raises :class:`NotFoundError` (via ``get_site_or_raise`` for an unknown
        site, via ``verify_tenant_ownership`` for a foreign one) so the write path is
        never reached. Skipped only when the plant has no ``site_key``: both write
        paths stamp the caller's tenant onto the plant first (#2107), so a plant
        without a tenant reaching this point is refused like a foreign one.
        """
        if not plant.site_key:
            return
        site = self._site_repo.get_site_by_key(plant.site_key)
        if site is None:
            raise NotFoundError("Site", plant.site_key)
        verify_tenant_ownership(site, plant.tenant_key, "Site")

    # ── Caller-supplied reference resolution (#1335) ──────────────────────

    #: The **catalogue** references a plant carries — each resolvable on its own,
    #: because each has exactly one owner and nothing relates them to each other.
    #:
    #: This tuple is what :meth:`_resolve_references` iterates. The resolver for
    #: each is looked up in :attr:`_reference_resolvers`, which holds an entry only
    #: for a collaborator that was actually wired — a field whose resolver is
    #: missing is **logged at the skip**, so "unwired" is never indistinguishable
    #: from "checked".
    #:
    #: ``cultivar_key`` is absent because it is resolved one layer down, by
    #: :attr:`ArangoPlantInstanceRepository._owned_reference_fields` (#1090).
    _CATALOGUE_REFERENCE_FIELDS: tuple[str, ...] = (
        "species_key",
        "substrate_batch_key",
        "substrate_key",
    )

    #: The **placement** references, which are *not* independent: a slot lies in a
    #: location and a location lies in a site. They are resolved as one chain by
    #: :meth:`_resolve_placement`, and the chain is re-run whenever any of the
    #: three moved — see there for why per-field changed-only is wrong for them.
    #:
    #: ``site_key`` appears here as a chain *anchor* only; its ownership check is
    #: :meth:`_verify_site_ownership` (#719), which runs unconditionally on both
    #: write paths and is not duplicated below.
    _PLACEMENT_FIELDS: tuple[str, ...] = (
        "site_key",
        "location_key",
        "slot_key",
    )

    def _build_reference_resolvers(
        self,
        substrate_service: SubstrateService | None,
        species_service: SpeciesService | None,
    ) -> dict[str, Callable[[str, str], None]]:
        """Bind one resolver per catalogue reference, for the collaborators present.

        A ``dict`` rather than the ``if/elif`` chain this started as: that chain had
        no ``else``, so a field name that matched no branch — a renamed model field,
        a typo, a field added to the list and not to the chain — was silently not
        checked while every test kept passing. Here a field either has a resolver or
        it is missing from the mapping, and
        ``test_every_dispatched_reference_field_exists_on_the_plant_model`` asserts
        both directions against ``PlantInstance.model_fields``.

        A missing collaborator is **logged**, not swallowed — but at the point where
        a reference actually goes unchecked, not here at construction. The escape
        exists so the service stays constructible in pure-domain contexts (tests,
        migrations), and an unwired service that is never asked to resolve anything
        has skipped nothing. What must leave a trace is the moment a supplied key is
        not checked, which is the same place and the same shape as
        ``owned_reference_check_skipped_tenantless_row``.
        """
        resolvers: dict[str, Callable[[str, str], None]] = {}
        if species_service is not None:
            resolvers["species_key"] = partial(self._resolve_species_key, species_service)
        if substrate_service is not None:
            resolvers["substrate_batch_key"] = partial(self._resolve_substrate_batch_key, substrate_service)
            resolvers["substrate_key"] = partial(self._resolve_substrate_key, substrate_service)
        return resolvers

    def _resolve_references(self, plant: PlantInstance, *, previous: PlantInstance | None = None) -> None:
        """Resolve the caller-supplied foreign keys on ``plant`` before it is stored (#1335).

        ``POST``/``PUT``/``PATCH /t/{slug}/plant-instances`` assign the body's keys
        onto the row verbatim, so before this existed a caller could point a plant at
        a substrate / location / slot / batch / species that does not exist or belongs
        to another tenant, and the amendment gate #1332 shipped had no REST seam to
        attach to.

        **Here rather than in the router.** The router would have to repeat it in
        three handlers and the fourth caller would not get it — the #948 shape this
        repository keeps paying for. There is one seam per direction
        (:meth:`create_plant` / :meth:`update_plant`), which covers the REST routes,
        the MCP tools and the onboarding wizard.

        **It is not, however, every write path**, and saying so would be the kind of
        claim #1349's review was filed over. Two in-repository paths write a
        ``PlantInstance`` without passing through either seam:

        * :meth:`PlantingRunService.create_plants` builds each batch instance and
          hands it to ``start_with_plants`` of the run repository — and the run's own
          ``location_key``, which decides the slots those instances are placed in,
          is never verified against the run's tenant either. Pre-existing and
          deliberately **not** fixed here (issue #1372).
        * :meth:`_spawn_pup` in this very class calls ``self._repo.create(pup)``
          for the D10 pup. Its references are copied from the mother, which was
          resolved when *it* was written, so nothing caller-supplied reaches it.

        A third path resolves, but with the wrong predicate: the MCP
        ``SetPlantLocation`` tool's ``_verify_targets`` calls
        ``SiteService.get_location(key, tenant_key=…)``, which anchors on the row's
        own ``tenant_key`` and therefore refuses the tenant's *own* locations
        (#1352) — the over-rejecting direction, and the reason this method anchors
        on the parent :class:`~app.domain.models.site.Site` instead.

        **What each key is anchored on is not uniform, and that is the difficulty:**

        * ``location_key`` / ``slot_key`` carry **no usable** ``tenant_key``.
          ``LocationCreate`` has no such field and ``create_location`` builds
          ``Location(**body.model_dump())``, so every stored row is ``""`` — and a
          full-replace ``PUT`` even wipes what the one-off ``v0004`` backfill wrote.
          A guard written as ``location.tenant_key == tenant_key`` would refuse
          *every* location: an over-rejecting guard that looks like a security fix
          and loses the feature (#706, #927). They are anchored on the parent
          :class:`~app.domain.models.site.Site`, a slot through its location — and
          on each other, see :meth:`_resolve_placement`.
        * ``species_key`` is a hybrid catalogue — own rows, the global seeds
          (``tenant_key == ""``) and, since #1092, an explicitly granted species. The
          predicate used is :meth:`SpeciesService.get_species` itself, not a copy of
          its three arms.
        * ``substrate_batch_key`` is strictly owned, no global arm (#1195).
        * ``substrate_key`` goes through :meth:`SubstrateService.get_growing_medium`,
          the single predicate #1332 introduced: it resolves under the caller's scope
          **first** and only then refuses an amendment (#1175). That order is what
          keeps the 422 from becoming a cross-tenant existence oracle.

        Every refusal is a :class:`NotFoundError` (404) except two, which are
        :class:`ValidationError` (422): an amendment used as a growing medium, and a
        placement chain that does not hold together. 422 is honest in both cases and
        only there — every object involved is one the caller can already read, so the
        answer discloses nothing it could not get from the catalogue directly. That
        is the #970 boundary convention: a well-formed request the domain rejects.

        ``previous`` makes the update half **changed-only**, for the reasons
        :meth:`BaseArangoRepository._verify_changed_owned_references` gives (#1090
        C-9): an untouched reference whose target was deleted since, or reclassified
        as an amendment after the plant was potted in it, is an integrity fact and not
        a disclosure route — re-verifying it would make the row uneditable through
        every internal path that rewrites the full model (phase transitions, removal,
        planting-run materialisation).

        It is *not*, however, a claim that a stale reference stays hidden. A plant
        that already carries a foreign ``species_key`` — written before this guard
        existed — keeps it (exempt by the changed-only rule, no repair migration).
        Its label no longer discloses the foreign species: ``resolve_species``
        resolves the key under the reader's tenant (#2082) and answers ``None``.

        Only ``None`` skips a field. An empty string does **not**: ``""`` is a value
        the caller chose, it resolves to nothing, and reading it as "no reference
        supplied" is what let ``POST {"species_key": ""}`` answer 201. The request
        schemas reject it at the boundary with 422 (``min_length=1``); this half
        catches the same value arriving from any other caller.

        Skipped for a plant with no ``tenant_key``: there is nothing to anchor
        against. Neither write path reaches that state any more — :meth:`create_plant`
        refuses an empty tenant and :meth:`update_plant` verifies the stored plant
        against the caller's (#2107) — so the skip is a fail-safe, not an escape.
        """
        if not plant.tenant_key:
            return
        unchecked: list[str] = []
        # Driven by the declared field tuple, not by the resolver map: a field with
        # no resolver must be *reported*, and iterating the map would make it
        # invisible instead. No ``getattr`` default either — a field renamed on the
        # model raises here rather than quietly resolving to ``None``.
        for field in self._CATALOGUE_REFERENCE_FIELDS:
            value = getattr(plant, field)
            if value is None:
                continue
            if previous is not None and value == getattr(previous, field):
                continue
            resolve = self._reference_resolvers.get(field)
            if resolve is None:
                unchecked.append(field)
                continue
            resolve(value, plant.tenant_key)
        if unchecked:
            logger.warning(
                "reference_resolver_unwired",
                fields=unchecked,
                plant_key=plant.key,
                tenant=log_tenant(plant.tenant_key),
            )
        if previous is None or any(
            getattr(plant, field) != getattr(previous, field) for field in self._PLACEMENT_FIELDS
        ):
            self._resolve_placement(plant)

    def _resolve_placement(self, plant: PlantInstance) -> None:
        """Resolve ``site_key`` → ``location_key`` → ``slot_key`` as one chain.

        Resolving each of the three on its own parent's tenant — which is what this
        did first — proves only that the caller owns three objects. It does not
        prove they describe a place. Measured on the pre-chain code, with two sites
        of the *same* tenant::

            POST {"site_key": "S1", "location_key": "L2 (under S2)",
                  "slot_key": "SL2 (in L2)"}            -> 201

        The stored plant is then in a location that is not in its site. Every
        location-scoped read (rotation history, companion neighbourhood, the run's
        slot list, the frost-exposure resolver, which reads *the plant's location*
        and *the plant's site*) answers against a place that does not exist.

        **Chain rules.** A supplied ``slot_key`` must name a slot whose location is
        the plant's ``location_key``; a supplied ``location_key`` must name a
        location under the plant's ``site_key``. A mismatch is a
        :class:`ValidationError` (422): all three documents are the caller's own, so
        naming the inconsistency discloses nothing, and a 404 would be actively
        misleading — the object it would deny does exist and the caller can read it.
        Absent / foreign targets keep answering 404, unchanged.

        **A slot without a location derives one.** When ``slot_key`` is set and
        ``location_key`` is not, the slot's own ``location_key`` is written onto the
        plant rather than the request being refused. A slot lies in exactly one
        location, so there is nothing for the caller to disagree with, and the value
        used is the slot's own parent — never an assertion by the caller. Refusing
        instead would break ``PATCH {"slot_key": …}`` on a plant that has no location
        yet, which is the ordinary way a plant is first placed. ``site_key`` is
        deliberately **not** derived the same way: it is nullable by design (a plant
        may be placed without one) and it has its own guard, so filling it here would
        change stored data for no check that is not already made.

        **Whole-chain, not per-field.** A per-field changed-only rule skips an
        unchanged ``location_key`` — so moving only ``site_key`` used to leave the
        plant in a location belonging to the site it just left. The caller re-runs
        this whenever *any* of the three moved.
        """
        tenant_key = plant.tenant_key
        slot_location: Location | None = None
        if plant.slot_key is not None:
            slot = self._site_repo.get_slot_by_key(plant.slot_key)
            slot_location = (
                self._site_repo.get_location_by_key(slot.location_key) if slot and slot.location_key else None
            )
            if slot is None or slot_location is None:
                raise NotFoundError("Slot", plant.slot_key)
            self._require_owned_site(slot_location.site_key, tenant_key, "Slot", plant.slot_key)
            if plant.location_key and plant.location_key != slot.location_key:
                raise ValidationError(
                    f"Slot '{plant.slot_key}' is not in location '{plant.location_key}'.",
                    details=[
                        {
                            "field": "slot_key",
                            "reason": "The slot belongs to a different location than the one given for this plant.",
                            "code": "PLACEMENT_CHAIN_MISMATCH",
                        }
                    ],
                )
            if not plant.location_key:
                plant.location_key = slot.location_key
        if plant.location_key is not None:
            # Reuse the document the slot hop already read, when it is the same one —
            # the create path used to read the location up to three times per request.
            location = (
                slot_location
                if slot_location is not None and slot_location.key == plant.location_key
                else self._site_repo.get_location_by_key(plant.location_key)
            )
            if location is None:
                raise NotFoundError("Location", plant.location_key)
            self._require_owned_site(location.site_key, tenant_key, "Location", plant.location_key)
            if plant.site_key and location.site_key != plant.site_key:
                raise ValidationError(
                    f"Location '{plant.location_key}' is not part of site '{plant.site_key}'.",
                    details=[
                        {
                            "field": "location_key",
                            "reason": "The location belongs to a different site than the one given for this plant.",
                            "code": "PLACEMENT_CHAIN_MISMATCH",
                        }
                    ],
                )

    def _resolve_species_key(self, species_service: SpeciesService, value: str, tenant_key: str) -> None:
        """Own rows + the global seeds + an explicit #1092 grant — the service's own
        predicate, not a copy of its three arms."""
        species_service.get_species(value, tenant_key=tenant_key)

    def _resolve_substrate_batch_key(self, substrate_service: SubstrateService, value: str, tenant_key: str) -> None:
        """Strict ownership, no global arm (#1195)."""
        substrate_service.get_batch(value, tenant_key=tenant_key)

    def _resolve_substrate_key(self, substrate_service: SubstrateService, value: str, tenant_key: str) -> None:
        """``get_growing_medium``, not ``get_substrate``: this is the medium the plant
        grows *in*, and a soil amendment is not one (#1175). The predicate scopes
        before it classifies, so a foreign amendment answers 404 and not 422."""
        substrate_service.get_growing_medium(value, tenant_key=tenant_key)

    def _require_owned_site(self, site_key: str, tenant_key: str, entity_name: str, entity_key: str) -> None:
        """Anchor a row that carries no usable ``tenant_key`` on its parent site.

        Delegates to the shared anchor (#1397). This method was the one correct
        implementation of the walk in the codebase; eight other sites had their
        own, reading ``location.tenant_key`` — which is persisted empty — and
        failing in three different directions. Keeping a private copy here while
        the rest moved would have re-created the split it took nine sites to find.
        """
        require_owned_site(self._site_repo, site_key, tenant_key, entity_name, entity_key)

    def _bootstrap_care_profile_for(self, created: PlantInstance) -> None:
        """REQ-022 — give a stored plant its care profile, best-effort.

        One helper rather than the call inlined at each site: two copies of a
        best-effort block are two things that can drift, and what they would drift
        about is whether a plant ever receives a reminder.

        **Best-effort, but loudly.** `photo_cleanup` and the overwintering sync can
        fail without costing the user a feature; this one carries the whole reminder
        chain, so a failure is an `error` with its cause attached rather than a bare
        warning. A plant is still created either way: a missing reminder is a defect,
        a plant that could not be created because of one is lost user work.
        """
        if self._care_profile_bootstrap is None:
            return
        try:
            self._care_profile_bootstrap(created)
        except Exception:  # noqa: BLE001 — never fail plant creation for this
            logger.error("care_profile_bootstrap_failed", plant_key=created.key, exc_info=True)

    def preview_plant(self, plant: PlantInstance, *, tenant_key: str) -> PlantInstance:
        """What :meth:`create_plant` would store, with every one of its checks and nothing written (#2719).

        The MCP ``create_plant`` dry run. Besides the checks :meth:`create_plant` makes itself, the two the
        write makes inside the repository run here as well: the tenant of ``cultivar_key`` (the #948 owned
        reference) and the tenant-unique ``instance_id`` (409, #2065). Returns the plant as it would be stored —
        tenant stamped, initial phase resolved — so a dry run and the real call cannot disagree on validity.
        """
        self._checked_new_plant(plant, False, tenant_key=tenant_key)
        self._repo.verify_references(plant)
        if self._repo.get_by_instance_id(plant.instance_id, tenant_key=tenant_key) is not None:
            raise DuplicateError("PlantInstance", "instance_id", plant.instance_id)
        return plant

    def _checked_new_plant(self, plant: PlantInstance, skip_validation: bool, *, tenant_key: str) -> bool:
        """Stamp and check a new plant for :meth:`create_plant` / :meth:`preview_plant`; reads only.

        Resolves the initial phase onto ``plant`` and returns whether a caller-supplied phase is an
        actual-state capture (a non-first phase, #539 gap 2).
        """
        if not tenant_key:
            raise ValueError("create_plant is tenant-scoped and requires a non-empty tenant_key (#2107).")
        plant.tenant_key = tenant_key
        # SEC (#719): reject a foreign/unknown site_key before any write, mirroring the
        # location create path — a client must not create a plant on another tenant's site.
        self._verify_site_ownership(plant)
        # #1335: …and every other caller-supplied foreign key with it. Before the
        # rotation/companion engines below, deliberately: those read the slot's
        # neighbourhood tenant-scoped, so a foreign slot yields no findings and
        # *passes* — the reference has to be refused before it is interpreted.
        self._resolve_references(plant)
        # REQ-053 GP-UX-071 (#2913): a position holds one plant. Integrity, not advice - so not behind
        # `skip_validation`. The slot is the caller's: `_resolve_references` resolved it above.
        if plant.slot_key:
            self._require_free_position(plant.slot_key, tenant_key)

        if not skip_validation and plant.slot_key:
            # Both engines read the slot's neighbourhood/history, which is
            # tenant-scoped since #927 — the plant being created carries the
            # tenant those reads must be bound to.
            # Validate rotation
            self._rotation.validate_or_raise(plant.slot_key, plant.species_key, tenant_key=plant.tenant_key)
            # Validate companion planting
            self._companion.check_or_raise(plant.species_key, plant.slot_key, tenant_key=plant.tenant_key)

        if plant.current_phase_started_at is None:
            plant.current_phase_started_at = datetime.now(UTC)

        # Resolve / validate the initial phase (REQ-003 #539). A caller-supplied
        # phase captures the plant's *actual current state* (e.g. an existing plant
        # already flowering) and must belong to the species' phase set; an unknown
        # or foreign key is rejected (422) instead of being stored silently. When no
        # phase is given, auto-resolve the species' first phase — prefer
        # PhaseSequence, fall back to LifecycleConfig.
        first_key = self._resolve_initial_phase_key(plant.species_key)
        is_actual_state_capture = False
        if plant.current_phase_key:
            valid_keys = self._valid_phase_keys(plant.species_key)
            if valid_keys and plant.current_phase_key not in valid_keys:
                raise ValidationError(
                    f"Phase '{plant.current_phase_key}' is not part of the phase sequence "
                    f"of species '{plant.species_key}'.",
                    details=[
                        {
                            "field": "current_phase_key",
                            "reason": "Phase does not belong to the species' phase sequence/lifecycle.",
                            "code": "PHASE_NOT_IN_SEQUENCE",
                        }
                    ],
                )
            # A deliberately chosen non-first phase is an actual-state capture, not a
            # start-from-scratch: mark it so downstream GDD/lifecycle/analytics can tell
            # "entered mid-lifecycle" apart from "germinated here" (#539 gap 2).
            is_actual_state_capture = bool(first_key) and plant.current_phase_key != first_key
        elif first_key:
            plant.current_phase_key = first_key
        return is_actual_state_capture

    def create_plant(self, plant: PlantInstance, skip_validation: bool = False, *, tenant_key: str) -> PlantInstance:
        """Create ``plant`` in ``tenant_key``.

        ``tenant_key`` is keyword-only without a default (#2107) and stamped onto the
        plant before anything is resolved, so every reference check below — site,
        species, substrate, slot — runs against the caller's tenant rather than
        against whatever the model happened to carry.
        """
        is_actual_state_capture = self._checked_new_plant(plant, skip_validation, tenant_key=tenant_key)
        if not plant.current_phase_key:
            # No phase could be resolved at all: the species has neither a bound
            # PhaseSequence nor a LifecycleConfig with growth phases. Until #1006 this
            # branch did not exist — creation fell through silently and produced a plant
            # with ``current_phase_key: null``, which is what DRACA-0616-OWL still looked
            # like two months after planting. Everything the lifecycle carries
            # (typical_duration_days, stress_tolerance, watering_interval_days) hangs off
            # the phase, so a null phase makes the plant unreachable for the engine while
            # looking identical to "between phases".
            #
            # Deliberately NOT a hard failure: a species created through the identify flow
            # (REQ-048) legitimately has no sequence yet, and refusing the plant would cost
            # the user their record over a master-data gap. It is logged so the state is
            # discoverable instead of silent, and the history entry below is skipped rather
            # than written empty.
            logger.warning(
                "plant_created_without_phase",
                species_key=plant.species_key,
                plant_key=plant.key,
                instance_id=plant.instance_id,
                reason="no phase sequence resolvable",
            )

        created = self._repo.create(plant)

        # Create initial phase history entry — only when a phase was actually resolved.
        # An "initial" entry carrying an empty ``phase_key`` used to be written for the
        # no-phase case (#1006): it makes the history look enrolled while pointing at
        # nothing, so a consumer reading the history cannot tell the state apart from a
        # real one. No phase, no entry — the warning above is the record of it.
        if created.key and self._phase_repo and plant.current_phase_key:
            phase_name = self.resolve_phase_name(plant.current_phase_key)
            history = PhaseHistory(
                plant_instance_key=created.key,
                phase_key=plant.current_phase_key,
                phase_name=phase_name,
                entered_at=plant.current_phase_started_at or datetime.now(UTC),
                transition_reason="initial_actual_state" if is_actual_state_capture else "initial",
            )
            self._phase_repo.create_phase_history(history)

        if plant.slot_key:
            self._occupy_slot(plant.slot_key)

        # REQ-047 §3.4 — eager overwintering materialisation. A plant created on an
        # outdoor/greenhouse site derives its winter profile immediately, instead of
        # waiting for the lazy growing→pre_winter season transition. Best-effort: a
        # failure here must never fail plant creation.
        self._sync_overwintering_for_site(created)

        # REQ-022 — the plant's care profile, created with the plant.
        #
        # Until #1422 review round 3 nothing created one at this point: the profile
        # appeared the first time somebody *read* it, through `GET .../profile` or the
        # tenant care dashboard, both of which persisted on a plain GET. Removing that
        # write — a read must not write — exposed the dependency it had been hiding:
        # the nightly generator iterates **stored profiles**, the first confirmation
        # needs a task the generator produces, and the task needs a profile. A circle,
        # broken until now by a side effect of viewing a page.
        #
        # Best-effort, like the overwintering materialisation above: a plant is created
        # whether or not its care profile could be.
        self._bootstrap_care_profile_for(created)

        return created

    # ── Clonal continuation (REQ-003 D10 / REQ-017) ───────────────────────────

    def handle_monocarpic_terminal_transition(
        self,
        mother_key: PlantID,
        phase_name: str,
        *,
        trigger: TransitionTrigger = TransitionTrigger.MANUAL,
        actor_user_key: str = "",  # part of the callback contract; an automatic change has no actor
    ) -> PlantInstance | None:
        """Post-transition seam: spawn one clonal pup for a terminal monocarpic mother.

        Registered as an ``on_transition`` callback of the phase service. When a
        **monocarpic** mother **auto**-transitions into the **last phase of its
        species sequence** — which for a monocarp is its terminal reproductive
        phase — continuation happens through a **new** plant instance (the pup)
        linked by a ``descended_from`` edge (REQ-017), explicitly NOT a seasonal
        cycle restart (R1/R8). Returns the spawned pup, or ``None`` when the
        transition does not qualify or a pup already exists (idempotent, R7).

        Gating (all must hold):

        * ``trigger`` is ``AUTO`` — a manual correction into the terminal phase must
          not spawn a clone (Q1, Fix #5);
        * the lifecycle ``is_monocarpic`` and ``phase_name`` is a reproductive
          terminal phase (the pure engine decision);
        * the mother's current phase is the **last** phase of its configured
          sequence — a monocarp with ``…→flowering→fruit_development→ripening`` only
          continues at ``ripening``, not already at ``flowering`` (Fix #4).

        The pure terminal decision lives in :class:`CyclicLifecycleEngine`; only the
        spawn/edge/event side effects live here (NFR-001, R11). Tenant isolation is
        preserved by inheriting the mother's ``tenant_key`` on every new record (R10).

        Failures are caught and logged here rather than surfacing as a broken phase
        transition: a spawn is a best-effort continuation, and re-evaluation is
        idempotent, so a transient failure is recovered on the next AUTO scan.
        """
        # Q1 / Fix #5: only an automatic transition continues a monocarp.
        if trigger != TransitionTrigger.AUTO:
            return None

        mother = self._repo.get_by_key(mother_key)
        if mother is None or mother.key is None:
            return None

        lifecycle = self._phase_repo.get_lifecycle_by_species(mother.species_key) if self._phase_repo else None
        if lifecycle is None or not self._cyclic.is_monocarpic_terminal(lifecycle, phase_name):
            return None

        # Fix #4: reproductive-terminal is necessary but not sufficient — the mother
        # must be in the ACTUAL last phase of its sequence (no successor), so a
        # species that still has fruit_development/ripening ahead does not continue
        # prematurely at flowering.
        if not self._is_last_phase(mother.species_key, mother.current_phase_key or ""):
            return None

        try:
            return self._spawn_pup(mother)
        except Exception:
            logger.error(
                "clonal_pup_spawn_failed",
                mother_key=mother.key,
                tenant=log_tenant(mother.tenant_key),
                species_key=mother.species_key,
                phase_name=phase_name,
                exc_info=True,
            )
            # Swallowed on purpose: the phase transition itself must stand, and the
            # next AUTO re-evaluation retries idempotently (Fix #1).
            return None

    def _spawn_pup(self, mother: PlantInstance) -> PlantInstance | None:
        """Create the pup instance, its lineage edge and a clone PropagationEvent.

        The pup inherits ``tenant_key``, ``species_key`` (only one the tenant may read —
        otherwise no pup is spawned), ``cultivar_key`` and the mother's **location** —
        but NOT the slot (R4): the mother lives on senescent and still occupies it.
        ``planted_on`` is the terminal-transition date. The pup's phase is forced to
        ``pup_establishment`` when the species models it, else falls back to the first sequence phase (R2).

        Idempotency (R7 / Fix #1) is keyed on the **existence of the pup document**,
        not merely the lineage edge. The pup's ``instance_id`` is the deterministic
        ``{mother.instance_id}-pup``; a prior partial spawn (doc written, then a
        transient failure before the edge/event) would otherwise collide on the
        global unique ``instance_id`` index on retry. So: if the pup already exists
        its missing lineage edge/event are back-filled and the method returns
        ``None`` (no second ``create``); only a genuinely absent pup is created.
        """
        assert mother.key is not None  # guarded by the caller

        # Fix #1: guard on the pup DOCUMENT, not just the edge. A partially-spawned
        # orphan pup (doc without edge) is completed idempotently instead of
        # colliding on the unique instance_id index.
        pup_instance_id = f"{mother.instance_id}-pup"
        existing_pup = self._repo.get_by_instance_id(pup_instance_id, tenant_key=mother.tenant_key)
        if existing_pup is not None:
            self._ensure_lineage_complete(mother, existing_pup)
            return None

        # Fallback edge-based guard (covers a pup whose instance_id was later
        # changed): a mother whose pup is linked must not spawn again. A cutting
        # recorded by hand is no pup (#3468).
        if self._repo.has_clonal_pup(mother.key):
            logger.warning(
                "clonal_pup_spawn_skipped_existing_descendant",
                mother_key=mother.key,
                tenant=log_tenant(mother.tenant_key),
            )
            return None

        # The pup bypasses `create_plant`, so the species reference is resolved here. A mother written before
        # that reference was verified may name a species her tenant cannot read (#2082); such a row keeps its
        # key (changed-only rule), but a NEW row must not inherit it. No pup rather than a pup without species.
        if self._species_repo is not None and not readable_species(
            self._species_repo, mother.species_key, mother.tenant_key
        ):
            logger.warning(
                "clonal_pup_spawn_skipped_unreadable_species",
                mother_key=mother.key,
                tenant=log_tenant(mother.tenant_key),
            )
            return None

        now = datetime.now(UTC)
        pup = PlantInstance(
            tenant_key=mother.tenant_key,
            instance_id=pup_instance_id,
            species_key=mother.species_key,
            cultivar_key=mother.cultivar_key,
            site_key=mother.site_key,
            location_key=mother.location_key,
            slot_key=None,  # R4: mother still holds the slot while senescing
            substrate_key=mother.substrate_key,
            planted_on=now.date(),
            current_phase_key=self._resolve_pup_phase_key(mother.species_key),
            current_phase_started_at=now,
            mother_key=mother.key,
        )
        # No slot_key → the repository creates the doc without a PLACED_IN edge.
        created = self._repo.create(pup)
        # …and the pup is a plant, so it gets a care profile like one. This path
        # bypasses `create_plant` — the module docstring has named that bypass since
        # #1349 — and the bootstrap added in #1422 round 3 inherited the gap: a D10 pup
        # would have received no care reminder, ever.
        self._bootstrap_care_profile_for(created)

        # Initial phase-history entry for the pup (mirrors create_plant).
        if created.key and self._phase_repo:
            phase_name = self.resolve_phase_name(pup.current_phase_key or "")
            self._phase_repo.create_phase_history(
                PhaseHistory(
                    plant_instance_key=created.key,
                    phase_key=pup.current_phase_key or "",
                    phase_name=phase_name,
                    entered_at=now,
                    transition_reason="clonal_pup",
                )
            )

        # REQ-017 lineage edge child (pup) → mother.
        if created.key:
            self._repo.create_descended_from_edge(created.key, mother.key)

        # REQ-017 provenance: persist the clone event (mother → pup).
        self._record_clone_event(mother, created, now)

        logger.info(
            "clonal_pup_spawned",
            mother_key=mother.key,
            pup_key=created.key,
            tenant=log_tenant(mother.tenant_key),
            species_key=mother.species_key,
            pup_phase_key=created.current_phase_key,
        )
        return created

    def _ensure_lineage_complete(self, mother: PlantInstance, pup: PlantInstance) -> None:
        """Back-fill a partially-spawned pup's lineage edge/event idempotently (Fix #1).

        Reached when the pup document already exists (a prior spawn wrote it but a
        transient failure struck before the edge/event). If the mother still has no
        linked pup the edge — and the provenance event that goes with it — are
        created now; otherwise the lineage is already complete and this is a no-op.
        Never issues a second ``create`` for the pup, so the unique ``instance_id``
        index is never violated.
        """
        assert mother.key is not None
        if pup.key is None:
            logger.warning(
                "clonal_pup_backfill_skipped_no_key", mother_key=mother.key, tenant=log_tenant(mother.tenant_key)
            )
            return
        if self._repo.has_clonal_pup(mother.key):
            # Doc + edge both present — fully consistent, nothing to do.
            logger.debug("clonal_pup_already_complete", mother_key=mother.key, pup_key=pup.key)
            return
        # Orphan pup: complete the missing edge + provenance event.
        self._repo.create_descended_from_edge(pup.key, mother.key)
        self._record_clone_event(mother, pup, datetime.now(UTC))
        logger.warning(
            "clonal_pup_lineage_backfilled",
            mother_key=mother.key,
            pup_key=pup.key,
            tenant=log_tenant(mother.tenant_key),
        )

    def _record_clone_event(self, mother: PlantInstance, pup: PlantInstance, when: datetime) -> None:
        """Persist the REQ-017 clone ``PropagationEvent`` (mother → pup), if wired."""
        if self._propagation is None or mother.key is None or pup.key is None:
            return
        self._propagation.record(
            PropagationEvent(
                tenant_key=mother.tenant_key,
                method="clone",
                parent_plant_keys=[mother.key],
                child_plant_keys=[pup.key],
                happened_at=when,
            )
        )

    def _is_last_phase(self, species_key: str, current_phase_key: str) -> bool:
        """Whether ``current_phase_key`` is the last phase of the species' sequence (Fix #4).

        The last phase is the terminal node of the configured sequence: the entry
        (PhaseSequence, preferred) or GrowthPhase (LifecycleConfig fallback) with
        the highest ``sequence_order`` and no successor. An entry off the linear path
        (premature bolting, REQ-003 E6) never counts. Pure resolution over the
        repositories the service already holds — the engine stays free of I/O (R11).
        Returns ``False`` when the phase key is empty or the sequence cannot be
        resolved (fail-closed: no spawn on ambiguity).
        """
        if not current_phase_key:
            return False

        # PhaseSequence first.
        if self._phase_seq_repo:
            seq = self._phase_seq_repo.get_sequence_by_species(species_key)
            if seq:
                entries = linear_path(self._phase_seq_repo.get_entries_for_sequence(seq.key or ""))
                if entries:
                    return entries[-1].key == current_phase_key

        # LifecycleConfig fallback.
        if self._phase_repo:
            lifecycle = self._phase_repo.get_lifecycle_by_species(species_key)
            if lifecycle:
                growth_phases = self._phase_repo.get_phases_by_lifecycle(lifecycle.key or "")
                if growth_phases:
                    last = max(growth_phases, key=lambda gp: gp.sequence_order)
                    return last.key == current_phase_key

        return False

    def update_plant(
        self,
        key: PlantID,
        plant: PlantInstance,
        *,
        tenant_key: str,
        fields: Collection[str] = EDITABLE_FIELDS,
    ) -> PlantInstance:
        """Write ``plant`` over ``tenant_key``'s stored plant ``key``.

        The stored plant is verified against ``tenant_key`` here (#2107), not only by
        the route that loaded it for the merge: until then this method re-read it
        without a tenant, and a caller that skipped the route's pre-read wrote any
        tenant's plant. The tenant is stamped onto ``plant`` too, so the body cannot
        hand the plant to another tenant.

        Only ``fields`` are taken from ``plant`` and only those that differ are stored: the caller read the plant
        earlier, and what another request wrote since then stays (REQ-013 §4.3c). A caller that changes a subset
        names it; the default is the whole of what a gardener edits (``PUT``).
        """
        # Read the persisted state *before* the write so a genuine site change can be
        # detected (REQ-047 §3.4): the caller has already mutated ``plant`` in memory,
        # so the DB copy still carries the old site_key.
        existing = self._get_owned_plant(key, tenant_key)
        plant = existing.model_copy(update={name: getattr(plant, name) for name in fields})
        plant.tenant_key = tenant_key
        old_site_key = existing.site_key
        # SEC (#719): re-verify the (possibly changed) client-supplied site_key against
        # the plant's tenant before persisting — closes the same IDOR as #717 did for
        # locations. A foreign/unknown site raises NotFoundError; the write below and
        # the overwintering sync are never reached.
        self._verify_site_ownership(plant)
        # #1335: resolve the references this update actually **re-points**. The
        # stored copy read above is the comparison basis, so an untouched reference
        # is never dialled — see :meth:`_resolve_references` for why changed-only is
        # the correct semantics here and not merely the cheap one.
        self._resolve_references(plant, previous=existing)
        # REQ-053 GP-UX-071 (#2913): a move onto a position takes it like a new plant does - one plant per
        # position, none on a live run's reservation. Only a slot the plant moves *to*: staying put re-checks
        # nothing (the plant itself stands there).
        moved_slot = plant.slot_key != existing.slot_key
        if moved_slot and plant.slot_key:
            self._require_free_position(plant.slot_key, tenant_key)
        # Compared here and not taken from ``fields``: resolving a slot can fill in the location it lies in.
        changed = [name for name in EDITABLE_FIELDS if getattr(plant, name) != getattr(existing, name)]
        updated = self._repo.write_fields(key, plant, changed)
        if moved_slot:
            # The stored plant names its new slot now, so it no longer counts as standing on the old one.
            if existing.slot_key:
                self._release_slot(existing.slot_key, tenant_key=tenant_key, leaving=key)
            if plant.slot_key:
                self._occupy_slot(plant.slot_key)
        self._sync_overwintering_on_move(updated, old_site_key)
        return updated

    # ── Slot occupancy (REQ-053 GP-UX-071, #2727) ────────────────────

    def _require_free_position(self, slot_key: str, tenant_key: str) -> None:
        """Refuse a single plant on a taken ``position`` slot (409); rows and zones take several plants."""
        slot = self._site_repo.get_slot_by_key(slot_key)
        if slot is not None:
            require_free_position(
                slot,
                plants=self._repo,
                reservations=self._reservation_repo,
                tenant_key=tenant_key,
                today=today_utc(),
            )

    def _occupy_slot(self, slot_key: str) -> None:
        """Mark the slot occupied - the flag alone (#2727): writing back a whole slot read earlier reverted a
        PATCH /slots (role, geometry, capacity) that landed in between."""
        if self._site_repo.get_slot_by_key(slot_key) is not None:
            self._site_repo.set_slot_occupied(slot_key, True)

    def _release_slot(self, slot_key: str, *, tenant_key: str, leaving: str) -> None:
        """Free the slot's flag only when no plant is left on it (``<= 1`` freed a zone while a second plant
        still stood on it, #2727 review)."""
        if self._site_repo.get_slot_by_key(slot_key) is not None and not plants_standing_on(
            self._repo, slot_key, tenant_key=tenant_key, leaving=leaving
        ):
            self._site_repo.set_slot_occupied(slot_key, False)

    # ── REQ-047 §3.4 overwintering-profile sync ──────────────────────────

    def _sync_overwintering_for_site(self, plant: PlantInstance) -> None:
        """Materialise the winter profile for a plant on an outdoor/greenhouse site.

        No-op when the materialiser is unwired, the plant has no site, the site is
        indoor, or the site cannot be resolved. The materialiser itself enforces the
        winter-hardiness (green→no profile), idempotency and ``user_overridden``
        guards; the outdoor/greenhouse guard is applied *here*, in the caller, so an
        indoor plant with a yellow/red ampel never gets a profile. Best-effort: an
        overwintering failure must never surface as a failed plant write.
        """
        if self._overwintering_materializer is None or not plant.site_key:
            return
        try:
            site = self._site_repo.get_site_by_key(plant.site_key)
            if site is None:
                return
            # Fail-safe tenant guard: never derive a profile against a site owned by
            # another tenant (defence in depth alongside the router's isolation).
            if plant.tenant_key and site.tenant_key != plant.tenant_key:
                return
            # Issue #706: location-first frost exposure — a per-location override wins,
            # ``None`` inherits from the site type (unchanged outdoor/greenhouse gate).
            location = self._load_plant_location(plant)
            if not resolve_frost_exposure(location, site):
                return
            self._overwintering_materializer.materialize(plant, site)
        except Exception as exc:  # noqa: BLE001 — best-effort side effect (REQ-047)
            logger.warning("overwintering_materialize_failed", plant_key=plant.key, error=loggable_error(exc))

    def _sync_overwintering_on_move(self, plant: PlantInstance, old_site_key: str | None) -> None:
        """Keep the winter profile in sync when a plant changes site (REQ-047 §3.4).

        Only a genuine site change is acted on — a pure field update (same site_key)
        neither materialises nor removes anything. Moving onto an outdoor/greenhouse
        site materialises the profile; moving onto any other site (indoor et al.) or
        losing the site removes a *purely auto-generated* profile — a manually
        overridden one is always left untouched. Best-effort throughout.
        """
        new_site_key = plant.site_key
        if new_site_key == old_site_key:
            return  # no real move — reject reminders churn on unrelated field edits
        try:
            new_site = self._site_repo.get_site_by_key(new_site_key) if new_site_key else None
            # Issue #706: location-first frost exposure at the target site — a
            # per-location override wins, ``None`` inherits from the site type.
            location = self._load_plant_location(plant) if new_site is not None else None
            target_frost_exposed = new_site is not None and resolve_frost_exposure(location, new_site)
            if target_frost_exposed:
                if plant.tenant_key and new_site.tenant_key != plant.tenant_key:
                    return
                if self._overwintering_materializer is not None:
                    self._overwintering_materializer.materialize(plant, new_site)
            elif self._overwintering_service is not None and plant.key:
                # Moved indoors / lost its site: drop an auto-generated profile only.
                self._overwintering_service.remove_auto_profile_for_plant(plant.key, tenant_key=plant.tenant_key)
        except Exception as exc:  # noqa: BLE001 — best-effort side effect (REQ-047)
            logger.warning("overwintering_move_sync_failed", plant_key=plant.key, error=loggable_error(exc))

    def _load_plant_location(self, plant: PlantInstance) -> Location | None:
        """Load the plant's :class:`Location` for the frost-exposure resolver (#706).

        Returns ``None`` — so the resolver falls back to the site type — when the plant
        carries no ``location_key``, the location is unknown, or it does not belong to
        the plant's own site. Ownership is anchored on the SITE, not on
        ``location.tenant_key``: ``Location`` documents are persisted with an empty
        ``tenant_key`` and are tenant-verified through their parent site (see
        ``_verify_location_tenant`` in the router). Since the plant and its site are
        already tenant-verified, requiring ``location.site_key == plant.site_key``
        keeps a location under a foreign/other site from ever contributing its
        ``frost_exposed`` override (fail-safe: inherit from the site type instead).
        """
        if not plant.location_key or not plant.site_key:
            return None
        location = self._site_repo.get_location_by_key(plant.location_key)
        if location is None:
            return None
        if not location.site_key or location.site_key != plant.site_key:
            return None
        return location

    def remove_plant(
        self,
        key: PlantID,
        *,
        termination_type: TerminationType | None = None,
        termination_cause: TerminationCause | None = None,
        failure_cause_class: FailureCauseClass | None = None,
        failure_pathogen: SoilHazard | None = None,
        failure_pathogen_confirmed: bool | None = None,
        failure_pathogen_source: PathogenConfirmationSource | None = None,
        tenant_key: str,
    ) -> PlantInstance:
        """Soft-remove a plant, optionally classifying how its lifecycle ended (E5).

        A ``died`` loss with a cause also records where the cause sat (REQ-003 E5 v2.23/v2.24, #2888): the class is
        pre-filled from the cause or checked against it, and a soil-borne class may name a pathogen with
        whether and by whom it was confirmed (``find_failure_cause_violations`` — the same rule the request
        schema applies). A loss without cause and class keeps no class (bulk clear, acceptance-5).

        Backward compatible: with no ``termination_type`` the plant is simply marked
        ``removed_on`` (the previous behaviour). When ``termination_type='died'`` the
        current growth phase is **frozen** via the transition engine — the open
        phase-history entry is closed in place and NO senescence transition happens —
        and ``termination_cause`` is recorded for failure analytics. ``termination_cause``
        is only valid together with ``died``.

        ``tenant_key`` verifies ownership inside the service (SEC-001): the isolation
        invariant must not depend on the router fetching the plant first. It is
        required (#2107) — the ``""`` default it had skipped the check for any caller
        that left it out.
        """
        plant = self._get_owned_plant(key, tenant_key)

        # An ended plant stays as it ended (#2888 F-19): a second remove would rewrite its cause class and a
        # confirmed pathogen, or wipe them with an empty body and re-stamp ``removed_on``. No flow posts it twice
        # (the detail page disables the action once ``removed_on`` is set; harvest completion skips ended plants).
        if plant.removed_on is not None or plant.termination_type is not None:
            raise InvalidStatusTransitionError(
                plant.termination_type.value if plant.termination_type is not None else "removed",
                termination_type.value if termination_type is not None else "removed",
            )

        # E5: a cause only makes sense for an unplanned death.
        if termination_cause is not None and termination_type != TerminationType.DIED:
            raise ValidationError("termination_cause is only valid for termination_type='died'")
        violations = find_failure_cause_violations(
            termination_type=termination_type,
            termination_cause=termination_cause,
            failure_cause_class=failure_cause_class,
            failure_pathogen=failure_pathogen,
            failure_pathogen_confirmed=failure_pathogen_confirmed,
            failure_pathogen_source=failure_pathogen_source,
        )
        if violations:
            raise ValidationError("; ".join(violations))
        failure = self._failure_cause.resolve(
            termination_cause=termination_cause if termination_type == TerminationType.DIED else None,
            failure_cause_class=failure_cause_class,
            failure_pathogen=failure_pathogen,
            failure_pathogen_confirmed=failure_pathogen_confirmed,
            failure_pathogen_source=failure_pathogen_source,
        )

        # REQ-034 §2.1 / AC-08 — hard-delete the gallery photos before the
        # instance is removed so no orphan storage bytes remain.
        # Order is deliberate (security review SEC-002, Low): bytes are deleted
        # before the metadata update so a failure leaves at worst dangling refs
        # (skipped on list) rather than orphaned personal bytes (the DSGVO-worse
        # outcome). A fully transactional cascade is a follow-up.
        if self._photo_cleanup is not None and plant.photo_refs:
            self._photo_cleanup(plant)
            plant.photo_refs = []
            plant.cover_photo_ref = None
            # Persist the cleanup now: the 'died' path below reloads the plant
            # through the transition engine, which would otherwise not see it.
            plant = self._repo.write_fields(key, plant, ("photo_refs", "cover_photo_ref"))

        if termination_type == TerminationType.DIED and self._phase_repo is not None:
            # Freeze the current phase and record the unplanned loss (no senescence).
            engine = PhaseTransitionEngine(self._phase_repo, self._repo, self._phase_seq_repo)
            updated = engine.terminate(key, TerminationType.DIED, termination_cause=termination_cause, failure=failure)
        else:
            plant.termination_type = termination_type
            plant.termination_cause = termination_cause
            plant.failure_cause_class = failure.failure_cause_class
            plant.failure_pathogen = failure.failure_pathogen
            plant.failure_pathogen_confirmed = failure.failure_pathogen_confirmed
            plant.failure_pathogen_source = failure.failure_pathogen_source
            # The sibling path above records the loss through the transition
            # engine, which stamps ``datetime.now(UTC)``; this one must not use
            # a different clock for the same event (§12a).
            plant.removed_on = today_utc()
            updated = self._repo.write_fields(key, plant, END_FIELDS)

        # Remove the now-obsolete open tasks of this plant from the queue — this
        # includes the CARE_REMINDER-category tasks that surface care reminders
        # (REQ-022), so removing/terminating a plant cancels its reminders too.
        # Completed/skipped/failed tasks are kept as history.
        self._delete_open_tasks_for_plant(key, tenant_key=plant.tenant_key)
        # Watering/feeding tasks hang off the planting run, not the instance, so
        # they are cleaned up separately — but only once the run has no active
        # instances left (a run may contain several plants).
        self._delete_orphaned_run_tasks(key, tenant_key=plant.tenant_key)

        # ``removed_on`` is already set above, so the removed plant is not among those left on the slot.
        if plant.slot_key:
            self._release_slot(plant.slot_key, tenant_key=plant.tenant_key, leaving=key)

        return updated

    def get_termination_options(self, key: PlantID, *, tenant_key: str) -> TerminationOptions:
        """What the termination dialog of this plant offers (REQ-003 E5/E6, REQ-053 §11.3a Nr. 1-2, #2888 F-19).

        The pre-fill table resolved for the plant: ``bolting`` is suggested when its open phase is a premature
        bolting phase, and an ``unknown`` loss asks the wilt follow-up when its family is wilt-prone. Read-only;
        the ownership check runs here, not in the router.
        """
        plant = self._get_owned_plant(key, tenant_key)
        return self._failure_cause.options(
            open_phase=self._open_phase(key),
            family_name=self._family_name(plant.species_key),
        )

    def _open_phase(self, key: PlantID) -> PhaseHistory | None:
        """The phase the plant stands in (the history entry not exited yet), or ``None``."""
        if self._phase_repo is None:
            return None
        history: list[PhaseHistory] = self._phase_repo.get_phase_history(key)
        return next((entry for entry in history if entry.exited_at is None), None)

    def get_plan_position(self, plant: PlantInstance) -> PlanPosition:
        """Where ``plant`` stands for its nutrient plan (REQ-004 v3.10): current phase, phase start, planting date.

        The open phase-history entry is the source of truth for phase and start; the plant's own
        ``current_phase_*`` fields stand in when it has none. ``plant`` is taken as handed in — the
        caller read it under its tenant.
        """
        active = self._open_phase(plant.key or "")
        if active is not None:
            phase_name = active.phase_name or self.resolve_phase_name(active.phase_key)
            started_at = ensure_aware_utc(active.entered_at)
        else:
            phase_name = self.resolve_phase_name(plant.current_phase_key or "")
            started_at = ensure_aware_utc(plant.current_phase_started_at)
        return PlanPosition(
            phase_name=phase_name,
            phase_started_on=started_at.date() if started_at else None,
            growing_since=plant.planted_on,
            hemisphere=hemisphere_of_plant(self._site_repo, plant),
        )

    def _family_name(self, species_key: SpeciesKey) -> str | None:
        """The botanical family name of the species, or ``None`` when species or family are unknown."""
        if self._species_repo is None or self._family_repo is None:
            return None
        species: Species | None = self._species_repo.get_by_key(species_key)
        if species is None or not species.family_key:
            return None
        family = self._family_repo.get_by_key(species.family_key)
        return family.name if family is not None else None

    # Tasks that are still actionable when a plant is removed.
    _OPEN_TASK_STATUSES = ("pending", "in_progress", "dormant")

    def _delete_open_tasks_for_plant(self, key: PlantID, *, tenant_key: str) -> int:
        """Delete all open tasks attached to the given plant.

        Returns the number of deleted tasks. No-op when no task repository is
        wired (keeps the service usable in contexts without tasks).

        A plant with no tenant is skipped, because the task lookup is
        tenant-scoped since #927 and a tenantless read would be exactly the
        cross-tenant scan that fix removes. Fail-closed is right for a read; here
        it **omits work that must happen**, so it no longer does so silently
        (#952): the open tasks of the removed plant — including its REQ-022 care
        reminders — stay in the queue and something has to say so. The warning
        mirrors ``tank_maintenance_tasks``' ``runoff_trend_check_skipped_tenantless_plant``.
        """
        if self._task_repo is None:
            return 0
        if not tenant_key:
            logger.warning("open_task_cleanup_skipped_tenantless_plant", plant_key=key)
            return 0
        deleted = 0
        for task in self._task_repo.get_tasks_for_plant(key, tenant_key=tenant_key):
            if task.key and task.status in self._OPEN_TASK_STATUSES:
                self._task_repo.delete_task(task.key)
                if self._notifications is not None:
                    self._notifications.forget_task(task)
                deleted += 1
        return deleted

    def _delete_orphaned_run_tasks(self, key: PlantID, *, tenant_key: str) -> int:
        """Delete open run-level tasks (watering/feeding) orphaned by this removal.

        These tasks carry ``planting_run_key`` instead of a plant ``entity_key``,
        so ``_delete_open_tasks_for_plant`` cannot reach them. A planting run can
        contain several instances, so its tasks only become obsolete once every
        instance in the run is removed; while any sibling is still active the run
        keeps generating and needing them. No-op when either repository is unwired.

        ``get_tasks_for_run`` is tenant-scoped since #952, so a tenantless plant
        is skipped here for the same reason and with the same warning as its
        sibling above — omitted cleanup, said out loud.
        """
        if self._task_repo is None or self._run_repo is None:
            return 0
        if not tenant_key:
            logger.warning("orphaned_run_task_cleanup_skipped_tenantless_plant", plant_key=key)
            return 0
        deleted = 0
        for run in self._run_repo.get_runs_for_plant(key, include_detached=False):
            if not run.key:
                continue
            # ``get_run_plants`` returns the run's non-detached instances; the
            # just-removed plant is among them with ``removed_on`` set, so a run
            # with any remaining active instance is detected here and skipped.
            siblings = self._run_repo.get_run_plants(run.key)
            if any(s.get("removed_on") is None for s in siblings):
                continue
            for task in self._task_repo.get_tasks_for_run(run.key, tenant_key=tenant_key):
                if task.key and task.status in self._OPEN_TASK_STATUSES:
                    self._task_repo.delete_task(task.key)
                    if self._notifications is not None:
                        self._notifications.forget_task(task)
                    deleted += 1
        return deleted

    def get_survival_stats(self, tenant_key: str) -> SurvivalStats:
        """Aggregate the tenant's plant instances for survival analytics (REQ-003 G1).

        ``terminated`` counts instances that have concluded (``removed_on`` set);
        ``active`` are those still in cultivation. ``survived`` is every concluded
        instance that was NOT an unplanned loss (harvested/senesced/cancelled/
        plain-removed all count as survived; only ``died`` is a loss), and
        ``survival_rate`` is ``survived / terminated`` over concluded instances —
        still-growing instances are excluded so an all-active tenant does not read
        as a misleading 100 %. Unplanned losses are additionally broken down by the
        frozen growth phase they occurred in — merged by resolved phase *name* so
        the same canonical phase across species aggregates, most-affected first.
        """
        if not tenant_key:
            raise ValidationError("tenant_key is required for survival statistics")

        raw = self._repo.get_survival_stats(tenant_key)
        total = int(raw.get("total", 0))
        terminated = int(raw.get("terminated", 0))
        died = int(raw.get("died", 0))
        active = total - terminated
        survived = max(terminated - died, 0)
        survival_rate = round(survived / terminated, 4) if terminated else 0.0

        by_type = [
            TerminationTypeCount(termination_type=TerminationType(row["value"]), count=row["count"])
            for row in raw.get("by_type", [])
            if row.get("value") is not None
        ]
        by_cause = [
            TerminationCauseCount(termination_cause=TerminationCause(row["value"]), count=row["count"])
            for row in raw.get("by_cause", [])
            if row.get("value") is not None
        ]

        # Merge loss counts by resolved phase NAME: phase keys are per-lifecycle,
        # so the same canonical phase across species must be summed together.
        phase_counts: dict[str, int] = {}
        for row in raw.get("by_phase", []):
            phase_key = row.get("value")
            name = self.resolve_phase_name(phase_key) if phase_key else ""
            phase_counts[name] = phase_counts.get(name, 0) + int(row["count"])
        loss_by_phase = [
            PhaseLossCount(phase_name=name, count=count)
            for name, count in sorted(phase_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]

        return SurvivalStats(
            total=total,
            terminated=terminated,
            active=active,
            died=died,
            survived=survived,
            survival_rate=survival_rate,
            by_termination_type=by_type,
            by_termination_cause=by_cause,
            loss_by_phase=loss_by_phase,
        )

    def list_active_in_phase_definition(self, tenant_key: str, phase_definition_key: str) -> list[dict]:
        """List a tenant's active plant instances currently in a phase definition (FIX-01 R1/R8).

        Tenant-scoped (SEC-001): the empty ``tenant_key`` sentinel is rejected before any
        query runs (defence in depth — the repository rejects it too). "Active" means the
        plant is still in cultivation (``removed_on == null``, A2). The current-phase→
        definition indirection (A1) is resolved in the repository. Returns enriched row
        dicts; an empty list is a valid result (R4).
        """
        if not tenant_key:
            raise ValidationError("tenant_key is required to list plant instances in a phase definition.")
        return self._repo.list_active_in_phase_definition(tenant_key, phase_definition_key)

    def get_plants_in_slot(self, slot_key: SlotKey, *, tenant_key: str) -> list[PlantInstance]:
        """Plants occupying a slot, scoped to ``tenant_key`` (#927)."""
        return self._repo.get_active_by_slot(slot_key, tenant_key=tenant_key)

    def get_slot_history(self, slot_key: SlotKey, years: int = 3, *, tenant_key: str) -> list[PlantInstance]:
        """A slot's planting history, scoped to ``tenant_key`` (#927)."""
        return self._repo.get_history_by_slot(slot_key, years, tenant_key=tenant_key)

    def _resolve_initial_phase_key(self, species_key: str) -> str | None:
        """Resolve the first phase key for a species.

        Tries PhaseSequence first, falls back to LifecycleConfig.
        """
        # Try PhaseSequence first
        if self._phase_seq_repo:
            seq = self._phase_seq_repo.get_sequence_by_species(species_key)
            if seq:
                entries = linear_path(self._phase_seq_repo.get_entries_for_sequence(seq.key or ""))
                if entries:
                    return entries[0].key

        # Fallback to LifecycleConfig
        if self._phase_repo:
            lifecycle = self._phase_repo.get_lifecycle_by_species(species_key)
            if lifecycle:
                growth_phases = self._phase_repo.get_phases_by_lifecycle(lifecycle.key)
                if growth_phases:
                    first = min(growth_phases, key=lambda gp: gp.sequence_order)
                    return first.key

        return None

    def _valid_phase_keys(self, species_key: str) -> set[str]:
        """Return the set of phase keys valid as a *start* phase for a species (#539 gap 1).

        Mirrors :meth:`_resolve_initial_phase_key` resolution order: PhaseSequence
        entry keys are authoritative; LifecycleConfig growth-phase keys are the
        fallback. An empty set means the species has no configured phases — in which
        case a supplied phase cannot be validated and is left untouched (no phase set
        to reject against, so creation must not be blocked).

        An entry off the linear path is no start phase: premature bolting is a change out of a phase the plant stood
        in (REQ-003 E6), and a plant created there would have neither that phase nor the mark in its history.
        """
        if self._phase_seq_repo:
            seq = self._phase_seq_repo.get_sequence_by_species(species_key)
            if seq:
                entries = linear_path(self._phase_seq_repo.get_entries_for_sequence(seq.key or ""))
                if entries:
                    return {entry.key for entry in entries if entry.key}

        if self._phase_repo:
            lifecycle = self._phase_repo.get_lifecycle_by_species(species_key)
            if lifecycle:
                growth_phases = self._phase_repo.get_phases_by_lifecycle(lifecycle.key)
                if growth_phases:
                    return {gp.key for gp in growth_phases if gp.key}

        return set()

    #: Canonical entry phase for a clonal pup (REQ-003 D10 flow-template vocab).
    _PUP_PHASE_NAME = "pup_establishment"

    def _resolve_pup_phase_key(self, species_key: str) -> str | None:
        """Resolve the forced ``pup_establishment`` phase key for a monocarpic pup.

        Prefers a phase named ``pup_establishment`` in the species' PhaseSequence
        (then LifecycleConfig); falls back to the species' first phase via
        :meth:`_resolve_initial_phase_key` when no dedicated pup-entry phase is
        modelled (R2). Bypasses the normal resolver only for the forced phase.
        """
        # PhaseSequence: match the entry whose definition is the pup-entry phase.
        if self._phase_seq_repo:
            seq = self._phase_seq_repo.get_sequence_by_species(species_key)
            if seq:
                for entry in self._phase_seq_repo.get_entries_for_sequence(seq.key or ""):
                    defn = self._phase_seq_repo.get_definition_by_key(entry.phase_definition_key)
                    if defn and defn.name == self._PUP_PHASE_NAME:
                        return entry.key

        # LifecycleConfig: match the growth phase by name.
        if self._phase_repo:
            lifecycle = self._phase_repo.get_lifecycle_by_species(species_key)
            if lifecycle:
                for gp in self._phase_repo.get_phases_by_lifecycle(lifecycle.key or ""):
                    if gp.name == self._PUP_PHASE_NAME:
                        return gp.key

        # No dedicated pup-entry phase — fall back to the first sequence phase.
        return self._resolve_initial_phase_key(species_key)

    def resolve_phase_name(self, phase_key: str) -> str:
        """Resolve a phase key to its name across both key-spaces (#579).

        A plant's ``current_phase_key`` is a PhaseSequenceEntry key for
        sequence-driven species and a GrowthPhase key for legacy LifecycleConfig
        species; the resolver checks the entry key-space first and falls back to
        the legacy one, so the transition response no longer returns an empty name
        for PhaseSequence-driven plants.
        """
        if not phase_key or not self._phase_resolver:
            return ""
        return self._phase_resolver.resolve_name(phase_key)

    def resolve_species(self, species_key: str, *, tenant_key: str) -> Species | None:
        """Resolve a Species key to its full model for a denormalized label, under the tenant.

        A plant row may carry a species key its tenant cannot read (written before the
        reference was verified, #2082): that resolves to ``None`` — the same as an
        unknown key — never to the foreign species' name.
        """
        if not species_key or not self._species_repo:
            return None
        return readable_species(self._species_repo, species_key, tenant_key)

    def resolve_cultivar(self, cultivar_key: str | None, *, tenant_key: str) -> Cultivar | None:
        """Resolve a Cultivar key to its full model for a denormalized label, under the tenant.

        The rule of :meth:`resolve_species` (#3015): a row may carry a cultivar key its tenant cannot read
        (written before the reference was verified) - that resolves to ``None``, never to the name of
        another tenant's private cultivar. Global, own and granted cultivars resolve.
        """
        if not cultivar_key or not self._species_repo:
            return None
        return readable_cultivar(self._species_repo, cultivar_key, tenant_key)

    def validate_planting(self, slot_key: SlotKey, species_key: SpeciesKey, *, tenant_key: str) -> dict:
        """Rotation + companion verdict for a slot of ``tenant_key`` (#927).

        Both halves read the slot's neighbourhood and history, and both name the
        species found there in their messages — so a foreign ``slot_key`` must
        produce no findings rather than a description of another tenant's bed.
        """
        rotation_results = self._rotation.validate_planting(slot_key, species_key, tenant_key=tenant_key)
        rotation_valid = all(r.severity != "CRITICAL" for r in rotation_results)
        rotation_warnings = [r.message for r in rotation_results if r.severity in ("CRITICAL", "WARNING")]
        companion_ok, companion_warnings, companion_benefits = self._companion.check_compatibility(
            species_key, slot_key, tenant_key=tenant_key
        )
        return {
            "valid": rotation_valid and companion_ok,
            "warnings": rotation_warnings + companion_warnings,
            "benefits": companion_benefits,
        }
