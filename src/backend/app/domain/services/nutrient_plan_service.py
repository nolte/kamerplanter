from typing import Any

from app.common.datetimes import today_utc
from app.common.exceptions import NotFoundError, ValidationError
from app.common.stored_documents import owned_or_conflict
from app.common.tenant_guard import require_owned_document
from app.common.types import FertilizerKey, NutrientPlanKey, NutrientPlanPhaseEntryKey
from app.data_access.arango.base_repository import get_all_pages
from app.domain.engines.delivery_channel_engine import DeliveryChannelValidator
from app.domain.engines.dosage_calculation_engine import (
    DosageCalculationEngine,
    DosageCalculationInput,
    DosageCalculationResult,
)
from app.domain.engines.nutrient_plan_engine import (
    NutrientPlanValidator,
    PlanEntryMatch,
    PlanPosition,
    resolve_plan_entry,
)
from app.domain.engines.water_mix_engine import WaterMixCalculator
from app.domain.interfaces.fertilizer_repository import IFertilizerRepository
from app.domain.interfaces.nutrient_plan_repository import INutrientPlanRepository
from app.domain.interfaces.site_repository import ISiteRepository
from app.domain.interfaces.species_repository import ISpeciesRepository
from app.domain.models.fertilizer import DEFAULT_MIXING_PRIORITY, Fertilizer
from app.domain.models.nutrient_plan import (
    DeliveryChannel,
    NutrientPlan,
    NutrientPlanPhaseEntry,
    normalize_species_keys,
)
from app.domain.models.site import RoWaterProfile
from app.domain.services.fertilizer_references import assert_fertilizers_visible, require_visible_fertilizer
from app.domain.services.location_ownership import resolve_owned_location

#: Clients tell the empty answer from a dosage by this key, so its text stays (#3401).
NO_DOSAGES_MESSAGE = "No plan or matching entry found"


def _week_fields(match: PlanEntryMatch[NutrientPlanPhaseEntry]) -> dict[str, Any]:
    """How the entry was found, as both dosage answers report it (#3399)."""
    return {
        "plan_week": match.plan_week,
        "time_base": match.entry.time_base,
        "matched_by": match.matched_by,
        "phase_overrun": match.phase_overrun,
        "overrun_weeks": match.overrun_weeks,
    }


class NutrientPlanService:
    def __init__(
        self,
        repo: INutrientPlanRepository,
        fert_repo: IFertilizerRepository,
        validator: NutrientPlanValidator,
        site_repo: ISiteRepository | None = None,
        species_repo: ISpeciesRepository | None = None,
    ) -> None:
        self._repo = repo
        self._fert_repo = fert_repo
        self._validator = validator
        self._site_repo = site_repo
        self._species_repo = species_repo
        self._water_calc = WaterMixCalculator()
        self._dosage_engine = DosageCalculationEngine()

    # ── Plan CRUD ────────────────────────────────────────────────────

    def list_plans(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict | None = None,
        tenant_key: str = "",
    ) -> tuple[list[NutrientPlan], int]:
        return self._repo.get_all(offset, limit, filters, tenant_key=tenant_key)

    def list_plans_window(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict[str, Any] | None = None,
        *,
        tenant_key: str,
    ) -> list[NutrientPlan]:
        """One page of :meth:`list_plans` without the count query (MT-035, #2131)."""
        return self._repo.get_all_window(offset, limit, filters, tenant_key=tenant_key)

    def get_plan(self, key: NutrientPlanKey, *, tenant_key: str, for_write: bool = False) -> NutrientPlan:
        """A plan ``tenant_key`` may read — or, with ``for_write``, may change (#2107).

        Nutrient plans are a hybrid catalog: read access spans the caller's own plans
        PLUS globally seeded plans (empty tenant_key), so the detail/entries/clone
        routes work for global plans the list restores. Writes stay owner-only — a
        tenant may read or clone a global plan but never mutate it (there is no
        is_system flag; empty tenant_key IS the global marker). ``tenant_key`` is
        keyword-only without a default: an empty one used to skip both checks.
        """
        return require_owned_document(
            self._repo.get_or_raise, self._repo, key, tenant_key, "NutrientPlan", or_shared=not for_write
        )

    def create_plan(self, plan: NutrientPlan) -> NutrientPlan:
        self._assert_species_visible(plan.species_keys, tenant_key=plan.tenant_key)
        return self._repo.create(plan)

    def update_plan(self, key: NutrientPlanKey, data: dict, *, tenant_key: str) -> NutrientPlan:
        existing = self.get_plan(key, tenant_key=tenant_key, for_write=True)
        allowed_fields = {
            "name",
            "description",
            "recommended_substrate_type",
            "reference_substrate_type",
            "author",
            "is_template",
            "version",
            "tags",
            "species_keys",
            "watering_schedule",
            "water_mix_ratio_ro_percent",
            "cycle_restart_from_sequence",
        }
        if "species_keys" in data:
            # Assignment below bypasses the model validator, so normalise here.
            data = {**data, "species_keys": normalize_species_keys(data["species_keys"])}
            # The form sends the whole list: a plan that names a species that is gone has to stay editable (#3505).
            added = [species for species in data["species_keys"] if species not in existing.species_keys]
            self._assert_species_visible(added, tenant_key=existing.tenant_key)
        for field, value in data.items():
            if field in allowed_fields:
                setattr(existing, field, value)
        return self._repo.update(key, existing)

    def _assert_species_visible(self, species_keys: list[str], *, tenant_key: str) -> None:
        """Refuse a species relation that names a species the plan's tenant cannot see (#1618).

        The relation is what the onboarding match filters on, so a key that does
        not resolve would make a plan match nothing while looking linked, and a
        key of another tenant's private species would store a reference to a
        document the owner may not read. Visibility is the species catalogue's
        own union — own ∪ global ∪ granted
        (:meth:`ISpeciesRepository.list_visible_keys`) — so this check and the
        species list the form offers cannot disagree. Unknown and invisible keys
        are reported alike (422), never as 403/404: telling them apart would be an
        existence oracle for another tenant's species.
        """
        if not species_keys:
            return
        if self._species_repo is None:
            # A wiring defect, not a user error: the DI factory always passes it.
            raise RuntimeError("NutrientPlanService needs a species repository to link species")
        visible = self._species_repo.list_visible_keys(tenant_key=tenant_key) or set()
        unknown = [key for key in species_keys if key not in visible]
        if unknown:
            raise ValidationError(
                "Unknown species in species_keys",
                details=[{"field": "species_keys", "message": f"Unknown species: {key}"} for key in unknown],
            )

    def delete_plan(self, key: NutrientPlanKey, *, tenant_key: str) -> bool:
        self.get_plan(key, tenant_key=tenant_key, for_write=True)
        return self._repo.delete(key)

    # ── Phase entries ────────────────────────────────────────────────

    def create_phase_entry(
        self, plan_key: NutrientPlanKey, entry: NutrientPlanPhaseEntry, *, tenant_key: str
    ) -> NutrientPlanPhaseEntry:
        plan = self.get_plan(plan_key, tenant_key=tenant_key, for_write=True)
        entry.plan_key = plan_key
        self._assert_dosages_visible(entry.delivery_channels, tenant_key=plan.tenant_key)
        return self._repo.create_phase_entry(entry)

    def _assert_dosages_visible(self, channels: list, *, tenant_key: str) -> None:
        """Refuse a dosage naming a fertilizer the plan's tenant cannot see (#1713).

        ``channels`` are models on create and plain dicts on a patch
        (``model_dump`` in the route); both are read. Unknown and foreign keys
        are one 422, like :meth:`_assert_species_visible`.
        """

        def keys():
            for channel in channels or []:
                dosages = (
                    channel.get("fertilizer_dosages", []) if isinstance(channel, dict) else channel.fertilizer_dosages
                )
                for dosage in dosages or []:
                    yield dosage.get("fertilizer_key") if isinstance(dosage, dict) else dosage.fertilizer_key

        assert_fertilizers_visible(
            self._fert_repo,
            keys(),
            tenant_key=tenant_key,
            field="delivery_channels",
            owner="NutrientPlanService",
        )

    def get_phase_entries(self, plan_key: NutrientPlanKey, *, tenant_key: str) -> list[NutrientPlanPhaseEntry]:
        """The phase entries of a plan the caller may read — its own or a global one (#2104).

        The plan is resolved under ``tenant_key`` first: an entry carries no tenant of
        its own, so without that a foreign plan's EC targets, phase names and dosages
        are one key away. A foreign or unknown plan is ``NotFoundError``.
        """
        self.get_plan(plan_key, tenant_key=tenant_key)
        return self._repo.get_phase_entries(plan_key)

    def update_phase_entry(
        self,
        key: NutrientPlanPhaseEntryKey,
        data: dict,
        *,
        plan_key: NutrientPlanKey,
        tenant_key: str,
    ) -> NutrientPlanPhaseEntry:
        """Patch one phase entry, ownership-checked through the entry's OWN plan.

        ``plan_key`` and ``tenant_key`` are keyword-only for the #948 reason: a
        caller that forgets them fails loudly instead of silently writing
        unscoped. Both were missing until #1263, and the route above compensated
        with a check that looked equivalent and was not — it verified the plan
        named in the URL, then edited whatever entry key followed it.

        The predicate hangs on the entry's own ``plan_key``, not on the URL's.
        ``plan_key`` here is only asked to MATCH, so a request cannot edit an
        entry while naming a different plan; the authorisation comes from
        :meth:`_owned_phase_entry_or_raise`, which resolves the entry's plan and
        refuses the global catalogue as well.
        """
        existing = self._owned_phase_entry_or_raise(key, tenant_key)
        if existing.plan_key != plan_key:
            # Same 404 a foreign entry gets: naming plan A while editing an entry
            # of plan B must not be distinguishable from the entry not existing.
            raise NotFoundError("NutrientPlanPhaseEntry", key)
        allowed_fields = {
            "phase_name",
            "sequence_order",
            "week_start",
            "week_end",
            "npk_ratio",
            "calcium_ppm",
            "magnesium_ppm",
            "target_ec_ms",
            "reference_ec_ms",
            "target_calcium_ppm",
            "target_magnesium_ppm",
            "reference_base_ec",
            "notes",
            "delivery_channels",
            "is_recurring",
            "time_base",
            "watering_schedule_override",
            "water_mix_ratio_ro_percent",
        }
        if "delivery_channels" in data:
            self._assert_dosages_visible(data["delivery_channels"], tenant_key=tenant_key)
        for field, value in data.items():
            if field in allowed_fields:
                setattr(existing, field, value)
        return self._repo.update_phase_entry(key, existing)

    def delete_phase_entry(
        self,
        key: NutrientPlanPhaseEntryKey,
        *,
        plan_key: NutrientPlanKey,
        tenant_key: str,
    ) -> bool:
        """Delete one phase entry, ownership-checked like :meth:`update_phase_entry`."""
        existing = self._owned_phase_entry_or_raise(key, tenant_key)
        if existing.plan_key != plan_key:
            raise NotFoundError("NutrientPlanPhaseEntry", key)
        return self._repo.delete_phase_entry(key)

    # ── Channel fertilizer assignment ─────────────────────────────────

    def _owned_phase_entry_or_raise(
        self,
        entry_key: NutrientPlanPhaseEntryKey,
        tenant_key: str,
    ) -> NutrientPlanPhaseEntry:
        """Resolve a phase entry through its plan's **write** ownership (#948).

        ``NutrientPlanPhaseEntry`` carries no tenant of its own; it belongs to
        the plan named by ``plan_key``. The two channel-fertilizer routes take
        the entry key straight from the URL and checked nothing, so a member of
        tenant A could add or remove fertiliser dosages inside another tenant's
        plan — and inside a globally seeded system plan, which no tenant may
        mutate. Ownership rather than read access for exactly that reason: this
        is a write, and ``for_write=True`` refuses the global catalog too.
        """
        entry = owned_or_conflict(
            lambda: self._repo.get_phase_entry_or_raise(entry_key),
            lambda: (
                bool(tenant_key)
                and self._repo.stored_owner(self._repo.stored_phase_entry_plan(entry_key) or "") == tenant_key
            ),
            entity="NutrientPlanPhaseEntry",
            key=entry_key,
        )
        if entry is None:
            raise NotFoundError("NutrientPlanPhaseEntry", entry_key)
        try:
            self.get_plan(entry.plan_key, tenant_key=tenant_key, for_write=True)
        except NotFoundError:
            # Named as the entry that was asked for: "no such plan" would say that the entry exists (#3496).
            raise NotFoundError("NutrientPlanPhaseEntry", entry_key) from None
        return entry

    def add_fertilizer_to_channel(
        self,
        entry_key: NutrientPlanPhaseEntryKey,
        channel_id: str,
        fertilizer_key: FertilizerKey,
        ml_per_liter: float,
        optional: bool = False,
        *,
        tenant_key: str,
    ) -> dict:
        entry = self._owned_phase_entry_or_raise(entry_key, tenant_key)
        # Validate channel exists
        channel_ids = [ch.channel_id for ch in entry.delivery_channels]
        if channel_id not in channel_ids:
            raise NotFoundError("DeliveryChannel", channel_id)
        # Unknown was already a 404 here; a foreign key now answers the same (#1713).
        require_visible_fertilizer(self._fert_repo, fertilizer_key, tenant_key=tenant_key, owner="NutrientPlanService")
        return self._repo.add_fertilizer_to_channel(
            entry_key,
            channel_id,
            fertilizer_key,
            ml_per_liter,
            optional,
        )

    def remove_fertilizer_from_channel(
        self,
        entry_key: NutrientPlanPhaseEntryKey,
        channel_id: str,
        fertilizer_key: FertilizerKey,
        *,
        tenant_key: str,
    ) -> bool:
        self._owned_phase_entry_or_raise(entry_key, tenant_key)
        return self._repo.remove_fertilizer_from_channel(
            entry_key,
            channel_id,
            fertilizer_key,
        )

    # ── Plant assignment ─────────────────────────────────────────────

    def assign_to_plant(
        self,
        plant_key: str,
        plan_key: NutrientPlanKey,
        assigned_by: str = "",
        *,
        tenant_key: str,
    ) -> dict:
        """Bind a plant to a plan the caller's tenant may actually read (#950).

        ``tenant_key`` is required and keyword-only. The previous signature had no
        tenant at all and called ``get_plan(plan_key)`` with its empty default,
        which skips the access check: a member of tenant A could bind their own
        plant to tenant B's plan, and every later read — ``GET …/nutrient-plan``,
        ``/current-dosages``, ``/active-channels``, MCP ``get_plant_nutrient_plan``
        — then returned the foreign plan, because those are anchored on the plant
        and the plant genuinely is the caller's.

        Read access, not write access: a globally seeded system plan must stay
        assignable to every tenant, otherwise this becomes the #324 regression.
        """
        self._repo.get_readable_or_raise(plan_key, tenant_key=tenant_key)
        return self._repo.assign_to_plant(plant_key, plan_key, assigned_by)

    def get_plant_plan(self, plant_key: str, *, tenant_key: str) -> NutrientPlan | None:
        """The plan assigned to a plant of ``tenant_key`` (#927)."""
        return self._repo.get_plant_plan(plant_key, tenant_key=tenant_key)

    def remove_plant_plan(self, plant_key: str, *, tenant_key: str) -> bool:
        """Detach a plant of ``tenant_key`` from its plan; the repository verifies the plant (#2107)."""
        return self._repo.remove_plant_plan(plant_key, tenant_key=tenant_key)

    # ── Clone ────────────────────────────────────────────────────────

    def clone_plan(
        self, source_key: NutrientPlanKey, new_name: str, author: str = "", *, tenant_key: str
    ) -> NutrientPlan:
        # The clone is owned by tenant_key (the cloning tenant), never by the
        # source. A tenant may clone a global plan, but the copy must be private
        # and tenant-scoped — inheriting the source's empty tenant_key would make
        # it globally visible to every tenant now that the list unions global rows.
        self.get_plan(source_key, tenant_key=tenant_key)
        return self._repo.clone(source_key, new_name, author, tenant_key=tenant_key)

    # ── Validation ───────────────────────────────────────────────────

    def validate_plan(self, plan_key: NutrientPlanKey, *, tenant_key: str) -> dict:
        self.get_plan(plan_key, tenant_key=tenant_key)
        entries = self._repo.get_phase_entries(plan_key)

        completeness = self._validator.validate_completeness(entries)

        # Channel validation for entries with delivery channels
        channel_validator = DeliveryChannelValidator()
        channel_validations: list[dict] = []
        all_channels_valid = True

        for entry in entries:
            # Load fertilizers for all channels in this entry
            ferts: dict[str, object] = {}
            if entry.delivery_channels:
                for ch in entry.delivery_channels:
                    for dosage in ch.fertilizer_dosages:
                        if dosage.fertilizer_key not in ferts:
                            fert = self._fert_repo.get_by_key(dosage.fertilizer_key)
                            if fert is not None:
                                ferts[dosage.fertilizer_key] = fert

            # Channel validation (includes per-channel EC budget)
            if entry.delivery_channels:
                ch_result = channel_validator.validate_channels(
                    entry.delivery_channels,
                    ferts,  # type: ignore[arg-type]
                    base_water_ec=entry.reference_base_ec,
                )
                if not ch_result["valid"]:
                    all_channels_valid = False
                channel_validations.append(
                    {
                        "entry_key": entry.key,
                        "phase_name": entry.phase_name.value,
                        **ch_result,
                    }
                )

        return {
            "completeness": completeness,
            "channel_validations": channel_validations,
            "valid": completeness["complete"] and all_channels_valid,
        }

    # ── Current dosages ──────────────────────────────────────────────

    def get_current_dosages(
        self,
        plant_key: str,
        position: PlanPosition,
        *,
        tenant_key: str,
        current_week: int | None = None,
        plan_key: NutrientPlanKey | None = None,
    ) -> dict:
        """Per-channel dosages for a plant of ``tenant_key`` (#927), or the reason there are none (#3401).

        ``position`` is where the plant stands; ``current_week`` overrides the derived plan week.
        ``plan_key`` evaluates a plan the caller may read in place of the assigned one (the species'
        default plan the plant page shows); a foreign or unknown plan reads as "no plan".
        """
        if plan_key is None:
            plan = self._repo.get_plant_plan(plant_key, tenant_key=tenant_key)
        else:
            plan = self._plan_for_read(plan_key, tenant_key)
        return self._dosages(plan, position, current_week)

    def get_plan_dosages(
        self,
        plan_key: NutrientPlanKey | None,
        position: PlanPosition | None,
        *,
        tenant_key: str,
        current_week: int | None = None,
    ) -> dict[str, Any]:
        """The answer of :meth:`get_current_dosages` for the plan a planting run follows.

        ``plan_key`` comes from an edge, so the plan is read under ``tenant_key`` (#950); ``position`` is
        ``None`` for a run without a plant in a phase.
        """
        plan = self._plan_for_read(plan_key, tenant_key) if plan_key is not None else None
        return self._dosages(plan, position, current_week)

    def _dosages(
        self, plan: NutrientPlan | None, position: PlanPosition | None, current_week: int | None
    ) -> dict[str, Any]:
        if plan is None or plan.key is None:
            return {"message": NO_DOSAGES_MESSAGE, "reason": "no_plan"}
        match = self._match_entry(plan, position, current_week) if position is not None else None
        if match is None:
            return {"message": NO_DOSAGES_MESSAGE, "reason": "no_matching_entry"}

        entry = match.entry
        return {
            "plan_key": plan.key,
            "plan_name": plan.name,
            "entry_key": entry.key,
            "phase_name": entry.phase_name.value,
            "week_start": entry.week_start,
            "week_end": entry.week_end,
            **_week_fields(match),
            "channels": self._build_channels_data(entry.delivery_channels),
        }

    def get_active_channels_for_plan(
        self,
        plan_key: str,
        position: PlanPosition,
        *,
        tenant_key: str,
        current_week: int | None = None,
    ) -> list[dict]:
        """Return the delivery channels of the effective phase entry with enriched dosage data.

        Works for any entity that has a nutrient plan assigned (plant or run);
        ``position`` is where it stands, ``current_week`` overrides the derived plan week.

        ``tenant_key`` is required and keyword-only (#950). ``plan_key`` reaches
        this method from a ``follows_plan`` edge, and until #950 nothing stopped
        that edge from pointing at another tenant's plan; historical rows written
        before the fix can still do so. A plan the caller may not read yields an
        empty channel list — the same answer as "this entity has no plan" — rather
        than the foreign plan's phase entries, fertilisers and EC targets.
        """
        plan = self._plan_for_read(plan_key, tenant_key)
        match = self._match_entry(plan, position, current_week) if plan is not None else None
        if plan is None or match is None:
            return []

        entry = match.entry
        context = {
            "plan_key": plan.key,
            "plan_name": plan.name,
            "entry_key": entry.key,
            "phase_name": entry.phase_name.value,
            "week_start": entry.week_start,
            "week_end": entry.week_end,
            **_week_fields(match),
        }
        return [{**channel, **context} for channel in self._build_channels_data(entry.delivery_channels)]

    def _match_entry(
        self, plan: NutrientPlan, position: PlanPosition, current_week: int | None
    ) -> PlanEntryMatch[NutrientPlanPhaseEntry] | None:
        if plan.key is None:
            return None
        return resolve_plan_entry(
            self._repo.get_phase_entries(plan.key),
            position,
            plan.cycle_restart_from_sequence,
            today=today_utc(),
            plan_week=current_week,
        )

    def _plan_for_read(self, plan_key: str, tenant_key: str) -> NutrientPlan | None:
        """A plan the caller may read, or ``None`` — never a foreign tenant's (#950)."""
        try:
            return self._repo.get_readable_or_raise(plan_key, tenant_key=tenant_key)
        except NotFoundError:
            return None

    def _build_channels_data(self, channels: list[DeliveryChannel]) -> list[dict]:
        """Build enriched channel data with fertilizer names and mixing priorities."""
        result = []
        for ch in channels:
            dosages_with_priority = []
            for dosage in ch.fertilizer_dosages:
                fert = self._fert_repo.get_by_key(dosage.fertilizer_key)
                priority = fert.mixing_priority if fert else DEFAULT_MIXING_PRIORITY
                dosages_with_priority.append(
                    {
                        "fertilizer_key": dosage.fertilizer_key,
                        "product_name": fert.product_name if fert else "Unknown",
                        "ml_per_liter": dosage.ml_per_liter,
                        "optional": dosage.optional,
                        "mixing_priority": priority,
                    }
                )
            dosages_with_priority.sort(key=lambda d: d["mixing_priority"])
            result.append(
                {
                    "channel_id": ch.channel_id,
                    "label": ch.label,
                    "application_method": ch.application_method.value,
                    "target_ec_ms": ch.target_ec_ms,
                    "target_ph": ch.target_ph,
                    "dosages": dosages_with_priority,
                }
            )
        return result

    # ── Dosage calculation (REQ-004 §4b) ────────────────────────────

    def calculate_dosages(
        self,
        tenant_key: str,
        plan_key: NutrientPlanKey,
        sequence_order: int,
        site_key: str,
        volume_liters: float = 10.0,
        channel_id: str | None = None,
        ro_percent_override: int | None = None,
        location_key: str | None = None,
        plant_count: int | None = None,
    ) -> DosageCalculationResult:
        """Calculate runtime dosages for a phase entry based on site water profile.

        Orchestrates the 3-stage pipeline:
        1. WaterMixCalculator -> effective water profile
        2. CalMag correction -> fill mineral gaps
        3. EC budget scaling -> scale dosages proportionally

        For top-dress (area-based) channels the EC pipeline is bypassed and the
        application area drives the grams. The area is resolved from
        ``location_key`` (Location.area_m2) when provided; ``plant_count`` feeds
        per-plant top-dress rates.
        """
        if self._site_repo is None:
            raise ValidationError("Site repository not configured.")

        # Load plan with tenant isolation
        plan = self.get_plan(plan_key, tenant_key=tenant_key)

        # Find phase entry by sequence_order
        entries = self._repo.get_phase_entries(plan_key)
        entry = None
        for e in entries:
            if e.sequence_order == sequence_order:
                entry = e
                break
        if entry is None:
            raise NotFoundError("NutrientPlanPhaseEntry", f"sequence_order={sequence_order}")

        # Load site with tenant isolation
        site = require_owned_document(self._site_repo.get_site_or_raise, self._site_repo, site_key, tenant_key, "Site")

        # Extract water profiles; use RO defaults if system is enabled but no profile stored
        tap_water = None
        ro_water = None
        if site.water_config:
            tap_water = site.water_config.tap_water_profile
            if site.water_config.has_ro_system:
                ro_water = site.water_config.ro_water_profile or RoWaterProfile()

        # Load all fertilizer products referenced in the channel
        fertilizer_lookup = self._load_fertilizer_lookup(entry)

        # Find CalMag product (tenant's own custom products plus global catalog)
        calmag_product = self._find_calmag_product(tenant_key)

        # Determine substrate type
        substrate_type = ""
        if plan.recommended_substrate_type is not None:
            substrate_type = (
                plan.recommended_substrate_type.value
                if hasattr(plan.recommended_substrate_type, "value")
                else str(plan.recommended_substrate_type)
            )
        if not substrate_type:
            substrate_type = "coco"

        # Resolve plan reference substrate type
        plan_ref_substrate = (
            (
                plan.reference_substrate_type.value
                if hasattr(plan.reference_substrate_type, "value")
                else str(plan.reference_substrate_type)
            )
            if plan.reference_substrate_type
            else "soil"
        )

        # Resolve application area from a location (top-dress / area dosing).
        # Layer discipline (NFR-001): resolution happens in the service, the
        # engine only receives the numeric area.
        area_m2: float | None = None
        if location_key:
            # Anchored on the parent site (#1397). Written as
            # ``getattr(location, "tenant_key", "") not in ("", tenant_key)`` this
            # could never fire: the field is empty on every row the write path
            # produces, and ``"" in ("", tenant_key)`` is always true. The ``""``
            # arm is the hybrid-catalogue idiom (empty means global) applied to a
            # field that is empty for a different reason — there are no global beds.
            # Fail-open, and it leaked ``area_m2`` of any location to any tenant
            # plus a three-way existence oracle (404 / 422 / 200) over foreign keys.
            location = (
                resolve_owned_location(self._site_repo, location_key, tenant_key)
                if tenant_key
                else self._site_repo.get_location_or_raise(location_key)
            )
            if location.area_m2 <= 0:
                raise ValidationError("Location has no area (area_m2) configured for area-based dosing.")
            area_m2 = location.area_m2

        # Build input and run engine
        calc_input = DosageCalculationInput(
            phase_entry=entry,
            channel_id=channel_id,
            volume_liters=volume_liters,
            tap_water=tap_water,
            ro_water=ro_water,
            ro_percent_override=ro_percent_override,
            substrate_type=substrate_type,
            calmag_product=calmag_product,
            fertilizer_lookup=fertilizer_lookup,
            plan_reference_substrate_type=plan_ref_substrate,
            area_m2=area_m2,
            plant_count=plant_count,
        )

        return self._dosage_engine.calculate(calc_input)

    def _load_fertilizer_lookup(self, entry: NutrientPlanPhaseEntry) -> dict[str, Fertilizer]:
        """Load all fertilizer products referenced in a phase entry's channels."""
        lookup: dict[str, Fertilizer] = {}
        for ch in entry.delivery_channels:
            for dosage in ch.fertilizer_dosages:
                if dosage.fertilizer_key not in lookup:
                    fert = self._fert_repo.get_by_key(dosage.fertilizer_key)
                    if fert is not None:
                        lookup[dosage.fertilizer_key] = fert
        return lookup

    def _find_calmag_product(self, tenant_key: str = "") -> Fertilizer | None:
        """Find a CalMag supplement product in the fertilizer catalog.

        The fertilizer repository unions the tenant's own supplements with the
        global catalog when a tenant_key is supplied; a system-context call
        without tenant_key falls back to an explicit all-tenant catalog scan.
        """
        # Search for supplement products with "CalMag" in the name
        # Every supplement, not the first 100 by name: a CalMag sorted past the
        # window was reported as absent (#2015).
        ferts = get_all_pages(
            self._fert_repo,
            filters={"fertilizer_type": "supplement"},
            tenant_key=tenant_key or None,
            all_tenants=not tenant_key,
        )
        for fert in ferts:
            if "calmag" in fert.product_name.lower():
                return fert
        return None

    # ── Water mix recommendation ──────────────────────────────────────

    def get_water_mix_recommendation(
        self,
        tenant_key: str,
        plan_key: NutrientPlanKey,
        sequence_order: int,
        site_key: str,
        substrate_type_override: str | None = None,
    ) -> dict:
        """Calculate optimal RO/tap water mix ratio for a phase entry.

        Loads the nutrient plan, phase entry, and site water config, then
        delegates to WaterMixCalculator.recommend_mix_ratio().

        Raises ValidationError if the site has no RO system configured.
        """
        if self._site_repo is None:
            raise ValidationError("Site repository not configured.")

        # Load plan with tenant isolation
        plan = self.get_plan(plan_key, tenant_key=tenant_key)

        # Load entries and find matching sequence_order
        entries = self._repo.get_phase_entries(plan_key)
        entry = None
        for e in entries:
            if e.sequence_order == sequence_order:
                entry = e
                break
        if entry is None:
            raise NotFoundError("NutrientPlanPhaseEntry", f"sequence_order={sequence_order}")

        # Load site with tenant isolation
        site = require_owned_document(self._site_repo.get_site_or_raise, self._site_repo, site_key, tenant_key, "Site")

        # Validate RO system
        if site.water_config is None or not site.water_config.has_ro_system:
            raise ValidationError("Site does not have an RO system configured.")
        if site.water_config.tap_water_profile is None:
            raise ValidationError("Site does not have a tap water profile configured.")

        # Use stored RO profile or default values for a standard RO membrane
        ro = site.water_config.ro_water_profile or RoWaterProfile()

        # Determine target EC from delivery channels or entry
        target_ec = 0.0
        for ch in entry.delivery_channels or []:
            if ch.target_ec_ms is not None:
                target_ec = ch.target_ec_ms
                break

        if target_ec <= 0:
            raise ValidationError(
                "No target EC configured for this phase entry. Set target_ec_ms on a delivery channel."
            )

        # Determine substrate type
        substrate_type = substrate_type_override or ""
        if not substrate_type and plan.recommended_substrate_type is not None:
            substrate_type = (
                plan.recommended_substrate_type.value
                if hasattr(plan.recommended_substrate_type, "value")
                else str(plan.recommended_substrate_type)
            )
        if not substrate_type:
            substrate_type = "coco"  # sensible default

        # Target Ca/Mg from phase entry
        target_ca = entry.calcium_ppm or 0.0
        target_mg = entry.magnesium_ppm or 0.0

        phase_name_str = entry.phase_name.value if hasattr(entry.phase_name, "value") else str(entry.phase_name)
        recommendation = self._water_calc.recommend_mix_ratio(
            tap=site.water_config.tap_water_profile,
            ro=ro,
            target_ec_ms=target_ec,
            substrate_type=substrate_type,
            target_ca_ppm=target_ca,
            target_mg_ppm=target_mg,
            phase_name=phase_name_str,
        )

        return {
            "recommendation": recommendation.model_dump(),
            "plan_name": plan.name,
            "plan_key": plan.key,
            "phase_name": entry.phase_name.value,
            "sequence_order": entry.sequence_order,
            "site_name": site.name,
            "site_key": site.key,
        }

    def get_water_mix_recommendations_batch(
        self,
        tenant_key: str,
        plan_key: NutrientPlanKey,
        site_key: str,
        substrate_type_override: str | None = None,
    ) -> dict:
        """Calculate optimal RO/tap water mix ratio for ALL phase entries of a plan.

        Loads plan, entries, and site once, then iterates all entries that have
        delivery channels with a target EC > 0. Entries without target EC are
        silently skipped.

        Returns empty recommendations list if the site has no RO system.
        """
        if self._site_repo is None:
            raise ValidationError("Site repository not configured.")

        # Load plan with tenant isolation
        plan = self.get_plan(plan_key, tenant_key=tenant_key)

        # Load site with tenant isolation
        site = require_owned_document(self._site_repo.get_site_or_raise, self._site_repo, site_key, tenant_key, "Site")

        # If no RO system or no tap water profile, return empty recommendations
        if (
            site.water_config is None
            or not site.water_config.has_ro_system
            or site.water_config.tap_water_profile is None
        ):
            return {
                "recommendations": [],
                "site_name": site.name,
                "site_key": site.key,
                "plan_name": plan.name,
                "plan_key": plan.key,
            }

        tap = site.water_config.tap_water_profile
        # Use stored RO profile or default values for a standard RO membrane
        ro = site.water_config.ro_water_profile or RoWaterProfile()

        # Determine substrate type once
        substrate_type = substrate_type_override or ""
        if not substrate_type and plan.recommended_substrate_type is not None:
            substrate_type = (
                plan.recommended_substrate_type.value
                if hasattr(plan.recommended_substrate_type, "value")
                else str(plan.recommended_substrate_type)
            )
        if not substrate_type:
            substrate_type = "coco"

        # Load all entries once
        entries = self._repo.get_phase_entries(plan_key)

        # Build target EC per entry; entries without explicit EC inherit from
        # the nearest neighbour (by sequence_order) so every phase gets a
        # water-mix recommendation.
        def _extract_target_ec(entry) -> float:  # noqa: ANN001
            for ch in entry.delivery_channels or []:
                if ch.target_ec_ms is not None and ch.target_ec_ms > 0:
                    return ch.target_ec_ms
            return 0.0

        sorted_entries = sorted(entries, key=lambda e: e.sequence_order)
        entry_ecs: dict[int, float] = {}
        for e in sorted_entries:
            ec = _extract_target_ec(e)
            if ec > 0:
                entry_ecs[e.sequence_order] = ec

        # Fill gaps: propagate from nearest neighbour with a known EC
        if entry_ecs:
            known_seqs = sorted(entry_ecs.keys())
            for e in sorted_entries:
                if e.sequence_order in entry_ecs:
                    continue
                # Find closest sequence_order that has a target EC
                closest = min(known_seqs, key=lambda s: abs(s - e.sequence_order))
                entry_ecs[e.sequence_order] = entry_ecs[closest]

        recommendations: list[dict] = []
        for entry in sorted_entries:
            target_ec = entry_ecs.get(entry.sequence_order, 0.0)
            if target_ec <= 0:
                continue

            target_ca = entry.calcium_ppm or 0.0
            target_mg = entry.magnesium_ppm or 0.0

            phase_name_str = entry.phase_name.value if hasattr(entry.phase_name, "value") else str(entry.phase_name)
            recommendation = self._water_calc.recommend_mix_ratio(
                tap=tap,
                ro=ro,
                target_ec_ms=target_ec,
                substrate_type=substrate_type,
                target_ca_ppm=target_ca,
                target_mg_ppm=target_mg,
                phase_name=phase_name_str,
            )

            recommendations.append(
                {
                    "recommendation": recommendation.model_dump(),
                    "plan_name": plan.name,
                    "plan_key": plan.key,
                    "phase_name": entry.phase_name.value,
                    "sequence_order": entry.sequence_order,
                    "site_name": site.name,
                    "site_key": site.key,
                }
            )

        return {
            "recommendations": recommendations,
            "site_name": site.name,
            "site_key": site.key,
            "plan_name": plan.name,
            "plan_key": plan.key,
        }
