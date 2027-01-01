from collections.abc import Callable
from typing import Any

from app.common.enums import DataOrigin, TenantRole
from app.common.exceptions import ForbiddenError, NotFoundError, StoredDocumentInvalidError, ValidationError
from app.common.stored_documents import owned_or_conflict
from app.common.types import CultivarKey, FamilyKey, SpeciesKey
from app.domain.calculators.scientific_name import normalize_scientific_name
from app.domain.engines.companion_planting_engine import CompanionPlantingEngine
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.engines.phase_role_map import core_phase
from app.domain.interfaces.garden_phase_target_repository import IGardenPhaseTargetRepository
from app.domain.interfaces.graph_repository import IGraphRepository
from app.domain.interfaces.nutrient_plan_repository import INutrientPlanRepository
from app.domain.interfaces.species_repository import ISpeciesRepository
from app.domain.models.species import Cultivar, Species, prune_common_names_i18n
from app.domain.services.catalogue_authorization import (
    require_platform_admin_for_global_catalogue,
)
from app.domain.services.catalogue_authorization import (
    require_role_for_catalogue_create as _authorize_tenant_owned_create,
)
from app.domain.services.fields_kept_on_edit import keep_stored_fields
from app.domain.services.phase_sequence_binder import PhaseSequenceBinder
from app.domain.services.species_visibility import readable_cultivar, readable_species

#: Identity / provenance fields the synonym-inheritance (#975) must NEVER copy or
#: overwrite. ``scientific_name``/``scientific_name_normalized`` are the record's
#: identity (and the dedup key), ``origin`` is server-managed provenance,
#: ``synonyms`` is the very field the match is derived from, ``key`` is the
#: document key, and ``created_at``/``updated_at`` are set by the repository.
_INHERIT_PROTECTED_FIELDS: frozenset[str] = frozenset(
    {
        "key",
        "scientific_name",
        "scientific_name_normalized",
        "origin",
        "synonyms",
        # Names phases of the record's own sequence, which is bound per record (REQ-003 E6).
        "premature_bolting_from_phases",
        "created_at",
        "updated_at",
    }
)

#: Provenance markers that identify the authoritative catalogue — a synonym match
#: against one of these is preferred over a tenant/import record when several
#: fuller candidates exist (REQ-048, #975).
_AUTHORITATIVE_ORIGINS: frozenset[DataOrigin] = frozenset({DataOrigin.SYSTEM, DataOrigin.ENRICHMENT})

#: Species fields ``PUT /species/{key}`` does not carry (``SpeciesCreate`` lacks
#: them), so :meth:`SpeciesService.update_species` takes them from the stored
#: record. The route rebuilds the model from the body, which held each at its
#: default: ``traits`` / ``pruning_months`` became ``[]`` and
#: ``green_manure_suitable`` became ``False`` on every edit, and the repository
#: wrote them. The fields are written by the seed, the enrichment and the
#: reference-image pipeline (REQ-029-A §4), and ``origin`` is server-managed
#: provenance (REQ-001/REQ-011). The ``None``-default ones survived anyway — the
#: species repository merges and drops a ``None`` — and are listed so the rule
#: does not hang on that repository mode. ``scientific_name_normalized`` is not
#: here: the model derives it from ``scientific_name``, which the body does carry.
SPECIES_FIELDS_KEPT_ON_EDIT: tuple[str, ...] = (
    "allergen_info",
    "cultivation_flexible",
    "default_crop_coefficient_kc",
    "effective_root_depth_cm",
    "green_manure_suitable",
    "light_compensation_point_ppfd_max",
    "light_compensation_point_ppfd_min",
    # REQ-053 M6 (#2325): sourced bed-planning facts live in the seeds / Steckbrief
    # pipeline; the edit body does not carry them, so an edit keeps them.
    "light_requirement",
    "nitrogen_fixing",
    "nutrient_demand",
    "nutrient_demand_confidence",
    "nutrient_demand_level",
    "nutrient_demand_source",
    "origin",
    "pruning_months",
    "pruning_type",
    "representative_image_attribution",
    "representative_image_license",
    "representative_image_url",
    "rotation_pause_years",
    "row_spacing_cm",
    "salt_tolerance_class",
    "salt_tolerance_ece_threshold_ds_m",
    "salt_tolerance_slope_pct",
    "seed_profile",
    "shade_tolerance",
    "soil_ph_preference",
    "toxicity",
    "toxicity_severity",
    "traits",
    "waterlogging_tolerance",
)


def _companion_species_fields(vertex: dict[str, Any]) -> dict[str, Any]:
    """The species fields a companion row passes through from the graph vertex.

    Both names travel verbatim: ``common_names`` for search and context, and
    ``common_names_i18n`` from which the presentation layer picks the display name
    (UI language -> de -> scientific name, REQ-001/#2902) — the order of
    ``common_names`` carries no language meaning.
    """
    return {
        "scientific_name": vertex.get("scientific_name"),
        "common_names": vertex.get("common_names", []),
        "common_names_i18n": vertex.get("common_names_i18n") or {},
    }


def _is_unset(value: object) -> bool:
    """Whether ``value`` is genuinely unset for inheritance purposes (#975).

    "Unset" is exactly ``None``, an empty string, an empty list or an empty dict.
    Everything else — crucially ``0``, ``0.0``, ``False`` and any non-empty enum
    (e.g. ``growth_habit=HERB``) — counts as *set* and is never touched. This is
    why a field left at a non-empty default (``growth_habit`` defaults to ``HERB``,
    ``base_temp`` to ``10.0``) is NOT corrected: the value carries no signal about
    whether it was chosen or defaulted, so the safe rule is to leave every
    non-empty value alone and only fill true blanks.
    """
    return value is None or value == "" or value == [] or value == {}


def _populated_field_count(species: Species) -> int:
    """Count the genuinely-populated fields on a species (fuller-record ranking).

    Used both to pick the *more-populated* synonym match and to rank shadow pairs
    in the report. A field is populated when it is not :func:`_is_unset`.
    """
    return sum(1 for value in species.model_dump().values() if not _is_unset(value))


def _authorize_tenant_owned_write(
    existing: Species | Cultivar,
    key: str,
    *,
    entity: str,
    plural_noun: str,
    tenant_key: str | None,
    caller_role: TenantRole | None,
    is_platform_admin: bool,
    can_role_write: Callable[[TenantRole], bool],
) -> None:
    """Gate a hybrid-catalogue mutation on ownership, platform-admin and domain role.

    The single decision shared by the two hybrid-catalogue entities of this
    service — Species (SEC-002, #808) and Cultivar (C-4, #1090). It is deliberately
    **one** function rather than a per-entity copy: both gates must answer the same
    four questions the same way, and a second copy is exactly how the delete
    boundary drifted apart between the router surface and :class:`MembershipEngine`
    before REQ-049 §2.3 was re-pinned. The caller supplies only the two
    entity-dependent strings (the 404 entity name and the noun in the refusal
    message) and the role predicate.

    Four-way decision, mirroring the task-template tenant checks in
    :class:`TaskService` (foreign→404, global→refuse-mutation, own→proceed):

    * ``tenant_key is None`` — the unscoped **system-context** write (a
      migration/seed/enrichment path with no HTTP caller). No ownership/role gate,
      same as the pre-gate behaviour, so those callers keep working.
    * a *foreign* tenant's row (``existing.tenant_key`` is neither the caller's
      nor global) — :class:`NotFoundError` (404). Ownership hiding: the caller
      must not learn a foreign row exists, so this is never a 403.
    * the *global* seed catalogue (``existing.tenant_key == ""``) — only a
      platform admin may mutate it. The row is visible to everyone, so an
      under-privileged refusal is the honest 403, not a 404.
    * the caller's *own* row — the domain role gate (``can_role_write``): a
      viewer must not write (REQ-049 §2.3). A platform admin (the light-mode
      operator, REQ-027, or a ``platform`` lead) bypasses the domain rank.

    The row must be loaded **unscoped** by the caller: the foreign→404 arm needs
    the real stored owner to tell it apart from the global→403 one, which a scoped
    load would have collapsed into a plain 404 before the gate ever ran.
    """
    if tenant_key is None:
        return
    if existing.tenant_key not in (tenant_key, ""):
        raise NotFoundError(entity, key)
    if existing.tenant_key == "":
        require_platform_admin_for_global_catalogue(is_platform_admin=is_platform_admin, entity=entity)
        return
    if not is_platform_admin and not (caller_role is not None and can_role_write(caller_role)):
        raise ForbiddenError(f"Your role may not modify {plural_noun} in this tenant.")


class SpeciesService:
    def __init__(
        self,
        species_repo: ISpeciesRepository,
        graph_repo: IGraphRepository,
        phase_sequence_binder: PhaseSequenceBinder | None = None,
        *,
        nutrient_plan_repo: INutrientPlanRepository | None = None,
        garden_targets: IGardenPhaseTargetRepository | None = None,
    ) -> None:
        self._repo = species_repo
        self._graph = graph_repo
        # #1872 C14: the default plan a species names must be usable by its owner.
        self._nutrient_plan_repo = nutrient_plan_repo
        # Optional so the many call sites constructing this service for read paths
        # (and their tests) keep working; when absent, create_species simply does not
        # bind — the same state as before #1006, not a crash.
        self._phase_sequence_binder = phase_sequence_binder
        # REQ-003 §3a (#3460): the gardens' own targets for a species go with it.
        self._garden_targets = garden_targets

    def list_species(
        self, offset: int = 0, limit: int = 50, *, tenant_key: str | None = None
    ) -> tuple[list[Species], int]:
        """List the species catalogue, tenant-scoped when a ``tenant_key`` is given (F-5, #808).

        ``tenant_key`` is threaded straight to the repository's hybrid-catalogue
        union: the caller's own rows plus the global seeds, never a foreign
        tenant's (#324 both directions). ``None`` (the default) is the unscoped
        system-context read for internal callers; the global HTTP list route
        always supplies the caller's resolved active tenant (``""`` for an
        anonymous/light-mode caller → global-only).
        """
        return self._repo.get_all(offset, limit, tenant_key=tenant_key)

    def get_species(self, key: SpeciesKey, *, tenant_key: str | None = None) -> Species:
        """Return one species by key, tenant-scoped when ``tenant_key`` is given (SEC-001, #808).

        ``tenant_key`` mirrors :meth:`list_species`:

        * ``None`` (the default) — the unscoped **system-context** load internal
          callers use (the update/delete ownership check below, the cultivar and
          companion existence checks, migrations/enrichment): they must resolve a
          species regardless of owner. Never reachable from a raw HTTP read.
        * a string (including ``""``) — the hybrid-catalogue read check: the
          caller's own rows plus the global seeds (``tenant_key == ""``) are
          visible, but a *foreign* tenant's species raises
          :class:`NotFoundError`. It is a 404, never a 403 — ownership hiding, so
          the by-key endpoint cannot be used as a cross-tenant existence oracle.
          An empty ``""`` (anonymous / light-mode / no personal tenant) collapses
          the check to global-only.

        Since #1092 an **explicit grant** is a third way in. The edge is consulted
        only after ownership and global both fail, so the common read still costs
        no extra query — but it has to be consulted *here* and not only in the
        list query: a species that appears in the list and then 404s when opened
        is a grant shipped half-done, and the half that is missing is the one the
        recipient actually uses.
        """
        if tenant_key is None:
            return self._repo.get_or_raise(key)
        species = readable_species(self._repo, key, tenant_key, read=self._repo.get_or_raise)
        if species is None:
            raise NotFoundError("Species", key)
        return species

    def create_species(
        self,
        species: Species,
        *,
        tenant_key: str,
        caller_role: TenantRole,
        is_platform_admin: bool,
    ) -> Species:
        """Create (or idempotently resolve) a species, role-gated — SEC-005 (#1113).

        ``caller_role`` / ``is_platform_admin`` are the create pendant of the pair
        :meth:`update_species` takes; a viewer is refused (see
        :func:`_authorize_tenant_owned_create`). Required since #2107: the only
        caller is the HTTP route — the seeders, the CSV import and the enrichment
        paths write through the repository (measured) — so a defaulted "system
        context" here was an escape no caller used and any future caller could fall
        into.

        ``tenant_key`` is the owner, keyword-only without a default (#2107), and this
        method stamps it on the model: the **one** source of ownership. It used to
        trust the ``tenant_key`` the route had set on the model; a caller that forgot
        to set it created a *global* species (the model default is ``""``) and
        checked its default nutrient plan against the global catalogue. The route
        passes the value of :func:`~app.common.auth.get_creating_tenant_key` here —
        the same one it builds the model with — and this stamp is the one that holds.
        """
        species.tenant_key = tenant_key
        _authorize_tenant_owned_create(
            plural_noun="species",
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
        )
        # Idempotent create (REQ-048 Stufe 1 / R5): when a species with the same
        # canonical dedup key already exists — even if it only differs by the
        # hybrid marker (× vs x), casing or whitespace — return that existing
        # record instead of raising or inserting a duplicate. This is the
        # operator-confirmed resolution: the identify→create path must never
        # accumulate normalization duplicates. The dedup is an atomic UPSERT on
        # scientific_name_normalized (SEC-003), so the check-then-insert window is
        # closed server-side.
        #
        # REQ-048 / #975 — synonym-shadow field inheritance. When no exact
        # normalized duplicate exists, a *new* record may still be a sparse shadow
        # of a fuller one that only differs by name but is linked through synonyms
        # (the sparse `Yucca gigantea` listing the full `Yucca elephantipes` among
        # its synonyms). Before inserting, fill the new record's genuinely-empty
        # fields from that fuller record so the phase-sequence resolver sees the
        # same inputs regardless of which record a plant hangs off — this is what
        # #949 (evergreen perennial routed onto a 126-day annual cycle) tripped on.
        # Additive only: it never overwrites a caller-set value, never touches
        # identity/provenance, and never hides the fuller/global record (#324).
        # Gated on "no exact match" so an idempotent re-create of an existing
        # taxon stays a plain no-op resolve; the UPSERT below still closes the
        # insert race.
        # Scoped to the creating tenant since #1162: the dedup key is now
        # (tenant_key, normalized name), so "is there already an exact match?" is
        # only answerable within a tenant. Asking unscoped would find a *foreign*
        # tenant's row, skip the synonym inheritance for a record that genuinely
        # has no twin here, and then insert anyway — the inheritance would be
        # suppressed by a row the caller can never see.
        self._require_usable_nutrient_plan(species.default_nutrient_plan_key, species.tenant_key)
        self._require_bolting_phases_of_the_sequence(species)
        if self._repo.get_by_normalized_scientific_name_for_tenant(species.scientific_name, species.tenant_key) is None:
            species = self._inherit_unset_from_synonym_match(species)
            # An inherited plan is kept only when the new owner may use it
            # (security review of #1872, W1): the synonym match can be a granted or
            # legacy row pointing at another tenant's private plan. Dropped, not
            # refused — the caller never sent the key.
            if species.default_nutrient_plan_key and not self._nutrient_plan_usable(
                species.default_nutrient_plan_key, species.tenant_key
            ):
                species.default_nutrient_plan_key = None
        created = self._repo.upsert_by_normalized_scientific_name(species)
        # Give the species the phase sequence the seed would have given it (#1006).
        # Without this, every plant created for a runtime-minted species (identify →
        # create, REQ-048) resolved no initial phase and was stored with
        # ``current_phase_key: null`` — the lifecycle engine had nothing to run against.
        # Idempotent: the binder is a no-op when a binding already exists, so the
        # dedup-upsert path returning an existing record does not rebind it.
        if self._phase_sequence_binder is not None:
            self._phase_sequence_binder.bind_default(created)
        return created

    def _require_bolting_phases_of_the_sequence(self, species: Species) -> None:
        """422 unless every premature-bolting start phase is on the linear path of the species' sequence (REQ-003 E6).

        A record without a binding yet (create) is checked against the sequence it will be bound to. Fails closed
        without a sequence to check against.
        """
        declared = species.premature_bolting_from_phases
        if not declared:
            return
        binder = self._phase_sequence_binder
        on_path = binder.linear_phase_names(species) if binder is not None else []
        allowed = [name for name in on_path if core_phase(name) != "dormancy"]
        refused = [name for name in declared if name not in allowed]
        if refused:
            raise ValidationError(
                f"Premature bolting cannot start from {', '.join(refused)}. Phases of the species' phase sequence "
                f"that can be named: {', '.join(allowed) or 'none'}."
            )

    def _nutrient_plan_usable(self, plan_key: str, species_owner: str) -> bool:
        try:
            self._require_usable_nutrient_plan(plan_key, species_owner)
        except NotFoundError:
            return False
        return True

    def _require_usable_nutrient_plan(self, plan_key: str | None, species_owner: str) -> None:
        """404 unless the default plan is global or the species owner's own (#1872 C14).

        The key was stored as given. A global species (owner ``""``) may name only
        a global plan — a tenant's private plan would otherwise travel to every
        tenant with it. Fails closed without the plan repository.
        """
        if not plan_key:
            return
        plans, usable_from = self._nutrient_plan_repo, ("", species_owner)
        if plans is None:
            raise NotFoundError("NutrientPlan", plan_key)
        plan = owned_or_conflict(
            lambda: plans.get_by_key(plan_key),
            lambda: plans.stored_owner(plan_key) in usable_from,
            entity="NutrientPlan",
            key=plan_key,
        )
        if plan is None or (plan.tenant_key or "") not in usable_from:
            raise NotFoundError("NutrientPlan", plan_key)

    # ── REQ-048 / #975 — synonym-shadow field inheritance ────────────────────

    def _inherit_unset_from_synonym_match(self, species: Species) -> Species:
        """Return ``species`` with its unset fields filled from a fuller synonym match.

        Returns the input unchanged when no more-populated synonym-linked record
        exists. Never mutates the matched record (it is read-only here), so the
        global/system catalogue is untouched (#324).
        """
        match = self._find_fuller_synonym_match(species)
        if match is None:
            return species
        return self._inherit_unset_fields(species, match)

    def _find_fuller_synonym_match(self, species: Species) -> Species | None:
        """Pick the best more-populated record synonym-linked to ``species``.

        The repository AQL prefilter is re-confirmed here with the canonical
        normalization utility (``_is_synonym_linked``) so the match is never
        decided by the looser inline AQL. Only records with strictly more
        populated fields than the new one qualify (a match that is itself empty
        has nothing to give). Among those, an authoritative-origin
        (``system``/``enrichment``) record wins, then the most-populated one.
        """
        candidates = [
            c
            for c in self._repo.find_synonym_match_candidates(species, tenant_key=species.tenant_key)
            if self._is_synonym_linked(species, c)
        ]
        new_count = _populated_field_count(species)
        fuller = [c for c in candidates if _populated_field_count(c) > new_count]
        if not fuller:
            return None
        fuller.sort(
            key=lambda c: (c.origin in _AUTHORITATIVE_ORIGINS, _populated_field_count(c)),
            reverse=True,
        )
        return fuller[0]

    @staticmethod
    def _is_synonym_linked(new: Species, existing: Species) -> bool:
        """Whether two records are synonym-linked under canonical normalization.

        True when the records have *different* canonical names (an exact match is
        the already-handled dedup case, not a shadow) and either lists the other's
        canonical name among its normalized synonyms.
        """
        new_norm = new.scientific_name_normalized
        existing_norm = existing.scientific_name_normalized
        if new_norm == existing_norm:
            return False
        new_syn_norms = {normalize_scientific_name(s) for s in new.synonyms}
        existing_syn_norms = {normalize_scientific_name(s) for s in existing.synonyms}
        return existing_norm in new_syn_norms or new_norm in existing_syn_norms

    @staticmethod
    def _inherit_unset_fields(target: Species, source: Species) -> Species:
        """Copy every genuinely-unset field of ``target`` from ``source``.

        Only fields :func:`_is_unset` on ``target`` and *set* on ``source`` are
        copied; identity/provenance fields (:data:`_INHERIT_PROTECTED_FIELDS`) are
        never touched. A non-empty-but-default value on ``target`` (e.g.
        ``growth_habit=HERB``) is *not* corrected — see :func:`_is_unset`.
        """
        updates: dict[str, object] = {}
        for field_name in type(target).model_fields:
            if field_name in _INHERIT_PROTECTED_FIELDS:
                continue
            if not _is_unset(getattr(target, field_name)):
                continue
            source_value = getattr(source, field_name)
            if _is_unset(source_value):
                continue
            updates[field_name] = source_value
        if not updates:
            return target
        return target.model_copy(update=updates)

    def list_shadow_pairs(self) -> list[dict]:
        """List species shadow pairs, richest-first — the findable report (#975).

        A shadow pair is two records that describe the same taxon: they share a
        normalized name (a legacy exact duplicate) OR are synonym-linked. Each
        entry names the richer and the sparser record with its populated-field
        count and the link type, so the size of the shadowing problem is
        measurable. Read-only and additive: it hides nothing (#324).
        """
        species = self._repo.list_all_species()
        counts = {id(sp): _populated_field_count(sp) for sp in species}
        pairs: list[dict] = []
        for index, first in enumerate(species):
            for second in species[index + 1 :]:
                link = self._shadow_link(first, second)
                if link is None:
                    continue
                richer, sparser = (first, second) if counts[id(first)] >= counts[id(second)] else (second, first)
                pairs.append(
                    {
                        "link": link,
                        "richer": {
                            "key": richer.key,
                            "scientific_name": richer.scientific_name,
                            "populated_field_count": counts[id(richer)],
                        },
                        "sparser": {
                            "key": sparser.key,
                            "scientific_name": sparser.scientific_name,
                            "populated_field_count": counts[id(sparser)],
                        },
                    }
                )
        pairs.sort(key=lambda pair: pair["richer"]["populated_field_count"], reverse=True)
        return pairs

    @classmethod
    def _shadow_link(cls, first: Species, second: Species) -> str | None:
        """Classify how two records shadow each other, or ``None`` if they do not.

        ``"normalized_name"`` when they share the canonical dedup key (a legacy
        exact duplicate the create-time UPSERT would now collapse), otherwise
        ``"synonym"`` when synonym-linked, otherwise ``None``.
        """
        if first.scientific_name_normalized == second.scientific_name_normalized:
            return "normalized_name"
        if cls._is_synonym_linked(first, second):
            return "synonym"
        return None

    def _authorize_species_write(
        self,
        existing: Species,
        key: SpeciesKey,
        *,
        tenant_key: str | None,
        caller_role: TenantRole | None,
        is_platform_admin: bool,
        can_role_write: Callable[[TenantRole], bool],
    ) -> None:
        """Gate a species mutation (SEC-002, #808) — the species binding of the shared gate.

        Thin binding of :func:`_authorize_tenant_owned_write`, which documents the
        four-way decision and is shared with the cultivar mutations (C-4, #1090) so
        the two catalogues can never drift on who may edit or delete what.
        """
        _authorize_tenant_owned_write(
            existing,
            key,
            entity="Species",
            plural_noun="species",
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            can_role_write=can_role_write,
        )

    def _authorize_cultivar_write(
        self,
        existing: Cultivar,
        key: CultivarKey,
        *,
        tenant_key: str | None,
        caller_role: TenantRole | None,
        is_platform_admin: bool,
        can_role_write: Callable[[TenantRole], bool],
    ) -> None:
        """Gate a cultivar mutation (C-4, #1090) — the cultivar binding of the shared gate.

        The Cultivar pendant of :meth:`_authorize_species_write`: same four-way
        decision, same shared implementation in
        :func:`_authorize_tenant_owned_write`, only the entity name in the 404 and
        the noun in the 403 message differ. Before C-4 the cultivar mutations had
        no gate whatsoever — any authenticated caller could edit or delete any
        tenant's cultivar, and the global seed catalogue too.
        """
        _authorize_tenant_owned_write(
            existing,
            key,
            entity="Cultivar",
            plural_noun="cultivars",
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            can_role_write=can_role_write,
        )

    def update_species(
        self,
        key: SpeciesKey,
        species: Species,
        *,
        tenant_key: str,
        caller_role: TenantRole,
        is_platform_admin: bool,
        keep_stored_common_names_i18n: bool = False,
        keep_stored_kc_plant_type: bool = False,
        keep_stored_premature_bolting: bool = False,
    ) -> Species:
        """Full-replace update of a species master record.

        ``keep_stored_kc_plant_type`` is set when the edit body did not name ``kc_plant_type`` (F-36): the
        stored plant type is kept. A body that names it sets it, and an explicit ``None`` clears it - the
        repository merges and drops a ``None``, so the clearing is passed to it by name (``cleared``).

        ``keep_stored_premature_bolting`` is set when the edit body did not carry ``premature_bolting_from_phases``
        (REQ-003 E6): the stored list is kept, unchecked, so an unrelated edit never fails on it.

        ``keep_stored_common_names_i18n`` is set when the edit body did not carry
        ``common_names_i18n`` (an edit form that predates the field, #2902): the stored
        language map is kept, minus every name the edit removed from ``common_names``,
        so saving such a form neither wipes the map nor fails on a name the user deleted.
        """
        # Unscoped load so a foreign key resolves and is answered with the
        # ownership-hiding 404 below, not a leaky "exists but forbidden".
        existing = self.get_species(key, tenant_key=tenant_key)
        self._authorize_species_write(
            existing,
            key,
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            can_role_write=MembershipEngine.can_edit_resource,
        )
        # Every field the edit body does not carry — the reference image, the
        # provenance marker, cultivation_flexible, the traits, the pruning months,
        # the green-manure flag, ... — comes from the stored record; see
        # SPECIES_FIELDS_KEPT_ON_EDIT for the list and why.
        keep_stored_fields(species, existing, SPECIES_FIELDS_KEPT_ON_EDIT)
        if keep_stored_common_names_i18n:
            species.common_names_i18n = prune_common_names_i18n(species.common_names, existing.common_names_i18n)
        # tenant ownership (REQ-001 v4.0, #808) is server-managed and never
        # submitted by the edit form — preserve it so a full-replace update never
        # resets a tenant-owned species back to the global default (tenant_key ""),
        # which would silently move it out of its owner's catalogue into the shared
        # one. Mirrors the origin preservation above.
        species.tenant_key = existing.tenant_key
        if species.default_nutrient_plan_key != existing.default_nutrient_plan_key:
            self._require_usable_nutrient_plan(species.default_nutrient_plan_key, existing.tenant_key)
        if keep_stored_premature_bolting:
            species.premature_bolting_from_phases = existing.premature_bolting_from_phases
        else:
            species.key = existing.key
            self._require_bolting_phases_of_the_sequence(species)
        if keep_stored_kc_plant_type:
            species.kc_plant_type = existing.kc_plant_type
        elif species.kc_plant_type is None and existing.kc_plant_type is not None:
            # An explicit clear of a stored type. Only then is the keyword passed, so the plain merge
            # stays the write for every other edit.
            return self._repo.update(key, species, cleared=("kc_plant_type",))
        return self._repo.update(key, species)

    # ── explicit masterdata grants (#1092) ──────────────────────────────────

    def grant_species_access(
        self,
        key: SpeciesKey,
        *,
        to_tenant_key: str,
        tenant_key: str,
        caller_role: TenantRole | None = None,
        is_platform_admin: bool = False,
    ) -> None:
        """Share one of *this tenant's own* species with another tenant.

        The use case #1092 was decided on: a community garden shares a cultivar it
        maintains with a member tenant, without making it global.

        Gated through the same :func:`_authorize_tenant_owned_write` the edit path
        uses, so the four arms answer identically — a *foreign* row is 404 (never a
        403, which would confirm it exists), the *global* seed catalogue is
        platform-admin only, and the caller's *own* row needs a writing role.
        Sharing is a write about the row even though it does not change the row.

        Note what is deliberately absent: granting to a tenant the caller is not a
        member of is allowed. The grant gives *away* visibility, so it cannot be
        used to widen the caller's own reach — the direction that would need
        guarding is the reverse one, and it does not exist here.
        """
        existing = self.get_species(key, tenant_key=tenant_key)
        self._authorize_species_write(
            existing,
            key,
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            can_role_write=MembershipEngine.can_edit_resource,
        )
        if to_tenant_key == existing.tenant_key:
            # Granting to the owner is meaningless, and silently writing the edge
            # would leave a grant that revocation has no reason to look for.
            raise ValidationError("A species cannot be granted to the tenant that already owns it.")
        self._repo.grant_access(key, to_tenant_key)

    def revoke_species_access(
        self,
        key: SpeciesKey,
        *,
        from_tenant_key: str,
        tenant_key: str,
        caller_role: TenantRole | None = None,
        is_platform_admin: bool = False,
    ) -> bool:
        """Withdraw a grant. Same authority as making one.

        A grant that cannot be taken back is a permanent share wearing a revocable
        label, so this is not an optional companion to the method above.
        """
        existing = self.get_species(key, tenant_key=tenant_key)
        self._authorize_species_write(
            existing,
            key,
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            can_role_write=MembershipEngine.can_edit_resource,
        )
        return self._repo.revoke_access(key, from_tenant_key)

    def list_species_grants(
        self,
        key: SpeciesKey,
        *,
        tenant_key: str,
        caller_role: TenantRole | None = None,
        is_platform_admin: bool = False,
    ) -> list[str]:
        """Who this species has been shared with. Owner-only.

        A grantee must not be able to enumerate the other grantees: that would turn
        a share into a directory of which tenants exist.
        """
        existing = self.get_species(key, tenant_key=tenant_key)
        self._authorize_species_write(
            existing,
            key,
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            can_role_write=MembershipEngine.can_edit_resource,
        )
        return self._repo.list_grants(key)

    # The cultivar pendants. Same three operations, same gate, different entity —
    # and the record type the #1092 use case actually names: a community garden
    # shares a cultivar it maintains. They are written out rather than folded into
    # one generic helper because the gate they call is already the shared one; a
    # second layer of indirection would hide *which* entity's 404 a caller gets.

    def grant_cultivar_access(
        self,
        key: CultivarKey,
        *,
        to_tenant_key: str,
        tenant_key: str,
        caller_role: TenantRole | None = None,
        is_platform_admin: bool = False,
    ) -> None:
        """Share one of this tenant's own cultivars with another tenant."""
        existing = self.get_cultivar(key, tenant_key=tenant_key)
        self._authorize_cultivar_write(
            existing,
            key,
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            can_role_write=MembershipEngine.can_edit_resource,
        )
        if to_tenant_key == existing.tenant_key:
            raise ValidationError("A cultivar cannot be granted to the tenant that already owns it.")
        self._repo.grant_cultivar_access(key, to_tenant_key)

    def revoke_cultivar_access(
        self,
        key: CultivarKey,
        *,
        from_tenant_key: str,
        tenant_key: str,
        caller_role: TenantRole | None = None,
        is_platform_admin: bool = False,
    ) -> bool:
        """Withdraw a cultivar grant. Same authority as making one."""
        existing = self.get_cultivar(key, tenant_key=tenant_key)
        self._authorize_cultivar_write(
            existing,
            key,
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            can_role_write=MembershipEngine.can_edit_resource,
        )
        return self._repo.revoke_cultivar_access(key, from_tenant_key)

    def list_cultivar_grants(
        self,
        key: CultivarKey,
        *,
        tenant_key: str,
        caller_role: TenantRole | None = None,
        is_platform_admin: bool = False,
    ) -> list[str]:
        """Who this cultivar has been shared with. Owner-only, like the species list."""
        existing = self.get_cultivar(key, tenant_key=tenant_key)
        self._authorize_cultivar_write(
            existing,
            key,
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            can_role_write=MembershipEngine.can_edit_resource,
        )
        return self._repo.list_cultivar_grants(key)

    def delete_species(
        self,
        key: SpeciesKey,
        *,
        tenant_key: str,
        caller_role: TenantRole,
        is_platform_admin: bool,
    ) -> bool:
        existing = self.get_species(key, tenant_key=tenant_key)
        self._authorize_species_write(
            existing,
            key,
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            # Delete is the irreversibility boundary (REQ-049 §2.3): only a lead.
            can_role_write=MembershipEngine.can_delete_resource,
        )
        deleted = self._repo.delete(key)
        # For a shared species; an own one takes them in its own transaction. After the species: a failed delete must
        # not cost a garden its values. A change that races this one can leave a
        # row behind; it applies to no plant, stays out of the garden's export and can still be reset.
        if deleted and self._garden_targets is not None:
            self._garden_targets.delete_for_species(key)
        return deleted

    def search_species(
        self,
        name: str | None = None,
        family_key: FamilyKey | None = None,
        *,
        tenant_key: str | None = None,
    ) -> list[Species]:
        """Search the species catalogue, tenant-scoped when ``tenant_key`` is given (SEC-005, #808).

        No HTTP caller reaches this today, but the scoping closes the regression
        trap: ``tenant_key`` threads straight into the repository's hybrid-catalogue
        union (own rows + global seeds, never a foreign tenant's), so a future
        search endpoint cannot re-open the leak F-5 closed for the list read.
        ``None`` (the default) stays the unscoped system-context search.
        """
        return self._repo.search(name=name, family_key=family_key, tenant_key=tenant_key)

    def list_cultivars(self, species_key: SpeciesKey, *, tenant_key: str | None = None) -> list[Cultivar]:
        """List a species' cultivars, tenant-scoped when ``tenant_key`` is given (C-3, #1090).

        ``tenant_key`` mirrors :meth:`list_species` and is threaded straight into
        the repository's hybrid-catalogue union — the caller's own cultivars plus
        the global seeds, never a foreign tenant's (#324 both directions).
        ``None`` (the default) is the unscoped system-context read internal callers
        rely on (P5); the HTTP route always supplies the caller's resolved active
        tenant (``""`` for an anonymous/light-mode caller → global-only).

        The species-existence check is **co-scoped** (operator decision Q3): the same
        ``tenant_key`` is passed to :meth:`get_species`, so asking for the cultivars
        of a *foreign* tenant's species raises :class:`NotFoundError` instead of
        answering an empty list — an empty list would confirm the species key exists
        and turn this route into the cross-tenant oracle SEC-001 closed on the
        species read itself.
        """
        self.get_species(species_key, tenant_key=tenant_key)
        return self._repo.get_cultivars(species_key, tenant_key=tenant_key)

    def create_cultivar(
        self,
        cultivar: Cultivar,
        *,
        tenant_key: str,
        caller_role: TenantRole,
        is_platform_admin: bool,
    ) -> Cultivar:
        """Create a cultivar under a species, co-scoping the parent lookup (C-4, #1090).

        ``tenant_key`` scopes the **parent species** existence check and is the new
        row's owner: this method stamps it on the model (#2107), so the scope the
        parent is resolved in and the owner the row is written under cannot differ.
        Keyword-only without a default since #2107: the only caller is the HTTP
        route — the seed loaders and the CSV import write cultivars through the
        repository (measured) — so the former ``None`` "system context" default was
        an unscoped create no caller needed. The parent species must be the caller's
        own, global or granted, otherwise :class:`NotFoundError`; ``""`` (light
        mode) collapses the check to the global catalogue.

        Without the co-scoping (the state C-4 inherited) a POST under a *foreign*
        tenant's species answered 201: it confirmed that species key exists — a
        cross-tenant existence oracle the by-key read had already closed — and it
        attached a ``has_cultivar`` edge to a foreign tenant's species, a write into
        a graph the caller may not even read. Same rule and same reasoning as the
        co-scoped list read (operator decision Q3).

        ``caller_role`` / ``is_platform_admin`` are the SEC-005 (#1113) role gate,
        the create pendant of the pair :meth:`update_cultivar` takes; required, like
        ``tenant_key``. See :func:`_authorize_tenant_owned_create`.

        Order: the parent-species scope is decided **first**, so a cultivar
        addressed under a species the caller cannot see answers 404 regardless of
        their role — the same structural-before-privilege order
        :meth:`update_cultivar` and :meth:`delete_cultivar` use, and for the same
        reason (:meth:`get_cultivar` spells it out): a refusal that varies with
        privilege can be probed by varying privilege.
        """
        self.get_species(cultivar.species_key, tenant_key=tenant_key)
        cultivar.tenant_key = tenant_key
        _authorize_tenant_owned_create(
            plural_noun="cultivars",
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
        )
        return self._repo.create_cultivar(cultivar)

    def get_cultivar(
        self,
        key: CultivarKey,
        *,
        species_key: SpeciesKey | None = None,
        tenant_key: str | None = None,
    ) -> Cultivar:
        """Return one cultivar by key, scoped to its species and the caller's tenant.

        Two independent narrowings, each optional so the internal callers keep
        working, and each answering with the very same :class:`NotFoundError`:

        * ``species_key`` (SEC-007, C-10, #1090) — the cultivar routes are nested
          under ``/species/{species_key}/cultivars/…`` but nothing used to compare
          the two segments, so every cultivar resolved under *any* species. Passing
          the path value here binds the row to the species it is addressed under.
          ``None`` (the default) is the by-key-only load the dereference paths, the
          seed loaders and this service's own gate loads use.
        * ``tenant_key`` (C-3, #1090) — the Cultivar pendant of :meth:`get_species`:
          ``None`` is the unscoped **system-context** load; a string (including
          ``""``) admits the caller's own cultivars plus the global catalogue
          (``tenant_key == ""``, which after migration ``v0038`` still holds every
          pre-#1090 row) and hides a *foreign* tenant's row.

        Both checks run **after** an unscoped load, so a mis-addressed row, a
        foreign row and an absent key are indistinguishable to the caller: all three
        are a 404, never a 403 — the by-key endpoint must not become a cross-tenant
        existence oracle.

        Order matters for exactly one case, and the species check deliberately comes
        first. For a *foreign* row the two arms agree (404 either way), so the order
        is unobservable. For a *global* row it is not: with ownership first, a
        non-admin PUT to the wrong species would fall through to the caller's
        role gate and answer 403 ("only a platform admin may modify the global
        catalogue") — confirming that the key exists and is global, for a URL that
        addresses no resource at all. Deciding the species first answers 404 there,
        which is both the honest answer and strictly less information. It is also
        role-independent, so it cannot be probed by varying privileges.
        """
        try:
            cultivar = (
                self._repo.get_cultivar_or_raise(key)
                if tenant_key is None
                # Own, global or explicitly granted (#1092) - the rule of the list query, because a
                # cultivar that lists but 404s when opened is a share shipped half-done.
                else readable_cultivar(self._repo, key, tenant_key, read=self._repo.get_cultivar_or_raise)
            )
        except StoredDocumentInvalidError:
            # The order above holds for a damaged row too: under a species that is not its own it is absent.
            if species_key is not None and self._repo.stored_cultivar_species(key) != species_key:
                raise NotFoundError("Cultivar", key) from None
            raise
        if cultivar is None or (species_key is not None and cultivar.species_key != species_key):
            raise NotFoundError("Cultivar", key)
        return cultivar

    def update_cultivar(
        self,
        key: CultivarKey,
        cultivar: Cultivar,
        *,
        species_key: SpeciesKey | None = None,
        tenant_key: str,
        caller_role: TenantRole,
        is_platform_admin: bool,
    ) -> Cultivar:
        # Tenant-unscoped load (no ``tenant_key=``) on purpose: the ownership gate
        # below needs the *stored* owner to answer a foreign row with 404 and a
        # global one with 403. A scoped load would collapse both into the same 404
        # and silently drop the platform-admin arm for the global catalogue.
        #
        # ``species_key`` *is* passed through (SEC-007, C-10): a cultivar addressed
        # under a species that is not its own must 404 before any role decision, so
        # the refusal never depends on — or reveals — the caller's privileges. See
        # get_cultivar for the full order rationale.
        existing = self.get_cultivar(key, species_key=species_key, tenant_key=tenant_key)
        self._authorize_cultivar_write(
            existing,
            key,
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            can_role_write=MembershipEngine.can_edit_resource,
        )
        # Preserve the server-managed provenance marker across a full-replace
        # update (the edit form never submits it).
        cultivar.origin = existing.origin
        # tenant ownership (REQ-001 v4.0, #1090) is server-managed and never submitted
        # by the edit form — preserve it so a full-replace update never resets a
        # tenant-owned cultivar back to the global default (tenant_key ""), which would
        # silently move it out of its owner's catalogue into the shared one. Mirrors
        # the origin preservation above and ``update_species``. The repository repeats
        # this guard for the callers that bypass the service (seed upsert, #1090 P2).
        cultivar.tenant_key = existing.tenant_key
        # The parent species is structural, not payload (SEC-007, C-10). The route
        # builds the model from the *path* segment and the edit form submits no
        # species, so a full-replace update must carry the stored parent over
        # whatever arrives — otherwise a PUT re-parents the document while the
        # ``has_cultivar`` edge, written once by ``create_cultivar``, stays on the
        # old species and catalogue and graph disagree. The 404 above already blocks
        # the HTTP path; this covers the system-context writers (the seeders, the
        # CSV import) that pass no ``species_key`` and are gated by nothing.
        cultivar.species_key = existing.species_key
        return self._repo.update_cultivar(key, cultivar)

    def delete_cultivar(
        self,
        key: CultivarKey,
        *,
        species_key: SpeciesKey | None = None,
        tenant_key: str,
        caller_role: TenantRole,
        is_platform_admin: bool,
    ) -> bool:
        # Tenant-unscoped but species-scoped load, same reasoning as update_cultivar:
        # the gate needs the real stored owner to separate foreign→404 from
        # global→403, while a cultivar addressed under the wrong species is simply
        # not there (SEC-007, C-10).
        existing = self.get_cultivar(key, species_key=species_key, tenant_key=tenant_key)
        self._authorize_cultivar_write(
            existing,
            key,
            tenant_key=tenant_key,
            caller_role=caller_role,
            is_platform_admin=is_platform_admin,
            # Delete is the irreversibility boundary (REQ-049 §2.3): only a lead.
            can_role_write=MembershipEngine.can_delete_resource,
        )
        return self._repo.delete_cultivar(key)

    def get_compatible_species(self, species_key: SpeciesKey, *, tenant_key: str | None) -> list[dict]:
        """The anchor's compatible companions the caller can see (MT-054, #2144).

        ``tenant_key`` scopes the anchor (a foreign one is 404) **and** the far end of
        each edge; ``None`` is the system context.
        """
        self.get_species(species_key, tenant_key=tenant_key)
        raw = self._graph.get_compatible_species(species_key, tenant_key=tenant_key)
        # Names pass straight through from the graph vertex (no extra query), see
        # _companion_species_fields.
        # The neighbour's key is named here, next to the tenant-resolved read above: the stored-species-key guard
        # (#2082) derives its readers from the function that names ``species_key``.
        return [
            {
                "species_key": item["species"].get("_key", ""),
                **_companion_species_fields(item["species"]),
                "score": item.get("score", 0.0),
            }
            for item in raw
        ]

    def get_incompatible_species(self, species_key: SpeciesKey, *, tenant_key: str | None) -> list[dict]:
        self.get_species(species_key, tenant_key=tenant_key)
        raw = self._graph.get_incompatible_species(species_key, tenant_key=tenant_key)
        return [
            {
                "species_key": item["species"].get("_key", ""),
                **_companion_species_fields(item["species"]),
                "reason": item.get("reason", ""),
            }
            for item in raw
        ]

    def get_companion_counts(self, *, tenant_key: str | None) -> dict[str, dict[str, int]]:
        # Whole-catalogue aggregate: per-species compatible/incompatible companion
        # counts computed in a single batch AQL (no N+1). Counted over the edges whose
        # both ends ``tenant_key`` can see (MT-054); ``None`` counts every edge.
        return self._graph.get_companion_counts(tenant_key=tenant_key)

    def get_companion_recommendations(self, species_key: SpeciesKey, *, tenant_key: str | None) -> dict:
        self.get_species(species_key, tenant_key=tenant_key)
        engine = CompanionPlantingEngine(self._graph, None, self._repo)  # type: ignore[arg-type]
        return engine.get_companion_recommendations(species_key, tenant_key=tenant_key)
