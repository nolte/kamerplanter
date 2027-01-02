"""The profile a garden gives one of its plants (REQ-055 §9, §17.5, §23.1; F-39)."""

from __future__ import annotations

import hmac
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import cached_property, partial
from itertools import islice
from typing import Any

import structlog

from app.common.datetimes import now_utc
from app.common.enums import (
    EntitlementDimension,
    IdentityStatus,
    IdentityVisibility,
    OldSlugMode,
    VisibilityRestriction,
)
from app.common.exceptions import (
    AttachmentNotFoundError,
    DuplicateError,
    IdentityConfirmSlugMismatchError,
    IdentityMissingError,
    IdentityPublicProfilesDisabledError,
    IdentityRegulatedSpeciesError,
    IdentitySlugTakenError,
    IdentityTextHintsError,
    PlantIdentityAddressLimitError,
    WriteConflictError,
)
from app.common.log_privacy import log_tenant
from app.common.tenant_guard import require_owned_document
from app.common.types import PlantIdentityKey, PlantInstanceKey, SpeciesKey, TenantKey
from app.domain.engines.plant_identity_engine import SUGGESTIONS, PlantIdentityEngine
from app.domain.engines.public_media_address_engine import PublicImage, PublicMediaAddressEngine
from app.domain.engines.public_projection_engine import PublicProjectionEngine
from app.domain.engines.public_text_rules_engine import (
    NameMarks,
    Phrases,
    PublicTextRulesEngine,
    TextFinding,
    answered_digest,
    text_digest,
)
from app.domain.engines.storage.thumbnail_generator import can_render
from app.domain.interfaces.membership_repository import IMembershipRepository
from app.domain.interfaces.plant_identity_repository import IPlantIdentityRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.interfaces.species_repository import ISpeciesRepository
from app.domain.models.attachment import Attachment
from app.domain.models.event_policy import EventPolicy
from app.domain.models.plant_identity import (
    PHOTO_FIELDS,
    IdentityChange,
    IdentityRow,
    IdentityView,
    PlantIdentity,
    ProfileViews,
)
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.public_projection import (
    OpenProfile,
    ProfilePreview,
    ProfileStart,
    ProjectionSource,
    PublicPage,
    ShareLink,
)
from app.domain.models.species import Cultivar
from app.domain.models.species_names import localized_vernacular_name
from app.domain.models.user import User
from app.domain.services.entitlement_service import EntitlementService
from app.domain.services.species_visibility import readable_cultivar, readable_species
from app.domain.services.step_up_service import StepUpVerifier, echo_matches

logger = structlog.get_logger(__name__)

#: How often a proposed address that somebody else took meanwhile is replaced by the next one.
_PROPOSAL_ATTEMPTS = 3
#: How many candidates are looked up at once for three free ones.
_CANDIDATES_PER_READ = 12

#: Stands for the key and the address of a profile that is only looked at.
_UNSAVED = "unsaved"

#: What is projected when an address has no profile: the same steps run, and nothing comes of them (PS-SEC-010).
_NOBODY = ProjectionSource(
    PlantIdentity(
        tenant_key="nobody",
        status=IdentityStatus.DELETED,
        deleted_at=datetime(2000, 1, 1, tzinfo=UTC),
    ),
    visibility=IdentityVisibility.INTERNAL,
    is_regulated=True,
)


@dataclass(frozen=True)
class _Names:
    """What the profile calls its plant, and which of these names the garden typed itself, by public field."""

    common_name: str | None
    cultivar: str | None
    own: Mapping[str, str]


class PlantIdentityService:
    def __init__(
        self,
        repo: IPlantIdentityRepository,
        plant_repo: IPlantInstanceRepository,
        species_repo: ISpeciesRepository,
        membership_repo: IMembershipRepository,
        entitlements: EntitlementService,
        step_up_verifier: StepUpVerifier,
        *,
        blocked_terms: Phrases,
        name_marks: NameMarks,
        app_base_url: str,
        public_period: Callable[[], str | None],
        allow_regulated_species: bool,
        sign_in_required: bool,
        image_addresses: PublicMediaAddressEngine | None,
    ) -> None:
        """``public_period`` says in which period of the operator's switch we are (``PublicProfileSwitch.period``).

        Without ``image_addresses`` no profile shows a picture outside its garden.
        """
        self._repo = repo
        self._plants = plant_repo
        self._species = species_repo
        self._memberships = membership_repo
        self._entitlements = entitlements
        self._step_up_verifier = step_up_verifier
        self._blocked_terms = blocked_terms
        self._name_marks = name_marks
        self._app_base_url = app_base_url
        self._image_addresses = image_addresses
        self._public_period = public_period
        self._allow_regulated = allow_regulated_species
        self._sign_in_required = sign_in_required

    @cached_property
    def _period(self) -> str | None:
        """Read once for each request, and only by what needs it: a failure belongs to the answer, not to the wiring."""
        return self._public_period()

    @cached_property
    def projection(self) -> PublicProjectionEngine:
        return PublicProjectionEngine(
            public_profiles_enabled=self._period is not None, image_addresses=self._image_addresses
        )

    # ── Read ──────────────────────────────────────────────────────────

    def get(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> IdentityView:
        self._own_plant(plant_key, tenant_key)
        row = self._repo.get_for_plant(plant_key, tenant_key=tenant_key)
        if row is None:
            raise IdentityMissingError
        return self._view(row)

    def views(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> ProfileViews:
        """How often the public page was looked at (PS-UX-016). Only for those who may change the profile."""
        self._own_plant(plant_key, tenant_key)
        views = self._repo.get_views(plant_key, tenant_key=tenant_key)
        if views is None:
            raise IdentityMissingError
        return views

    def count_view(self, identity_key: PlantIdentityKey, *, tenant_key: TenantKey) -> None:
        """One more look at the public page today. Nothing about who looked comes here."""
        self._repo.count_view(identity_key, tenant_key=tenant_key, day=now_utc().date())

    def start(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey, actor: User) -> ProfileStart:
        """What somebody has to know before they give the plant a profile (PS-UX-002)."""
        plant = self._own_plant(plant_key, tenant_key)
        row = self._unsaved(plant, {}, tenant_key=tenant_key, actor=actor)
        return ProfileStart(
            display_name=row.identity.display_name or "",
            since=plant.planted_on,
            restriction=self._restriction_before(row),
        )

    def can_be_shared(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> bool:
        """Whether a profile this plant got now could be seen outside its garden."""
        plant = self._own_plant(plant_key, tenant_key)
        identity = PlantIdentity(
            tenant_key=tenant_key, plant_instance_key=plant.key, public_slug=_UNSAVED, display_name=_UNSAVED
        )
        return self._restriction_before(self._before(plant, identity)) is None

    def preview_unsaved(
        self,
        plant_key: PlantInstanceKey,
        visibility: IdentityVisibility,
        *,
        display_name: str,
        tenant_key: TenantKey,
        actor: User,
    ) -> ProfilePreview:
        """:meth:`preview` of the profile that :meth:`create` would make with this name. Nothing is stored (PS-UX-004).

        The public addresses of its pictures lead nowhere: there is no profile yet they could belong to.
        """
        plant = self._own_plant(plant_key, tenant_key)
        row = self._unsaved(plant, {"display_name": display_name}, tenant_key=tenant_key, actor=actor)
        source = self._source(row, plant, self._names(row.identity, plant), frozenset())
        return self.projection.profile_at_chosen_level(source, visibility)

    def preview(
        self, plant_key: PlantInstanceKey, visibility: IdentityVisibility, *, tenant_key: TenantKey
    ) -> ProfilePreview:
        """What the public page would show at ``visibility``, whatever level the profile has now (§23.1).

        That no page exists yet, or that the operator has turned them off, does not empty a preview. What keeps the
        profile itself from being shown does.
        """
        source, withheld = self.preview_source(plant_key, visibility, tenant_key=tenant_key)
        preview = self.projection.profile_at_chosen_level(source, visibility)
        return replace(preview, withheld_names=tuple(sorted(withheld)))

    def preview_source(
        self, plant_key: PlantInstanceKey, visibility: IdentityVisibility, *, tenant_key: TenantKey
    ) -> tuple[ProjectionSource, frozenset[str]]:
        """What a preview at ``visibility`` is made from, and the own names it leaves out."""
        plant = self._own_plant(plant_key, tenant_key)
        row = self._repo.get_for_plant(plant_key, tenant_key=tenant_key)
        if row is None:
            raise IdentityMissingError
        names = self._names(row.identity, plant)
        seen_at = PlantIdentityEngine.confirmed_level(row.identity, self._period)
        # Before more people see the profile, somebody answers for every name; only what is seen already can lack one.
        is_asked_first = PlantIdentityEngine.is_raise(seen_at, visibility)
        withheld = frozenset[str]() if is_asked_first else self._withheld_names(row.identity, names.own)
        return self._source(row, plant, names, withheld), withheld

    def standing_source(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> ProjectionSource | None:
        """The profile with what decides whether it is shown, and nothing that is; ``None`` without a profile."""
        row = self._repo.get_for_plant(plant_key, tenant_key=tenant_key)
        return self._decisive(row) if row is not None else None

    def share_link(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> ShareLink:
        """Where the garden can send people. It holds the secret part: only for those who may change the profile."""
        view = self.get(plant_key, tenant_key=tenant_key)
        identity = view.identity
        url: str | None = None
        if view.effective_visibility != IdentityVisibility.INTERNAL:
            token = identity.unlisted_access_token
            secret = f"~{token}" if view.effective_visibility == IdentityVisibility.UNLISTED else ""
            url = f"{self._page_url(identity)}{secret}"
        return ShareLink(url=url, og_preview_enabled=identity.og_preview_enabled)

    def public_page(self, slug: str, token: str | None) -> PublicPage | None:
        """The profile at ``slug`` for somebody who is not signed in (:meth:`open_profile`)."""
        found = self.open_profile(slug, token)
        return found.page if found is not None else None

    def open_profile(self, slug: str, token: str | None) -> OpenProfile | None:
        """What somebody who is not signed in sees at ``slug``, or ``None`` for everybody's reason (PS-SEC-010).

        Whether there is anything to see is decided first, with the same reads for every address. Names, photos and
        members are loaded only for a page that is shown: their time would tell that there is a profile.
        """
        projection = self.projection  # reads the period of the switch: before a record that cannot be read ends this
        row = self._repo.get_by_address(slug)
        source = self._decisive(row) if row is not None else _NOBODY
        identity = source.identity
        is_open = projection.is_open(source)
        secret = identity.unlisted_access_token or ""
        has_secret = hmac.compare_digest(secret.encode(), (token or "").encode()) and bool(secret)
        is_unlisted = source.visibility != IdentityVisibility.PUBLIC
        has_moved = slug != identity.public_slug
        leads_on = PlantIdentityEngine.leads_on(identity, slug, now=now_utc())
        if row is None or not is_open or (is_unlisted and not has_secret) or (has_moved and not leads_on):
            return None
        plant = self._own_plant(identity.plant_instance_key or "", identity.tenant_key)
        names = self._names(identity, plant)
        shown = self._source(row, plant, names, self._withheld_names(identity, names.own))
        profile = projection.profile(shown)
        if profile is None:
            return None
        page = PublicPage(
            profile=profile,
            slug=identity.address,
            token=secret if is_unlisted else None,
            has_moved=has_moved,
            language=identity.language,
            is_indexable=identity.allow_indexing and not is_unlisted,
            shows_link_preview=identity.og_preview_enabled or not is_unlisted,
            publication_epoch=identity.publication_epoch,
        )
        return OpenProfile(source=shown, page=page)

    def public_picture(
        self, address: str, *, in_an_event: Callable[[ProjectionSource, PublicImage], bool]
    ) -> tuple[Attachment, int] | None:
        """The photo behind a public address and the size it is shown in, or ``None`` for everybody else's reason.

        Everything is decided now and by the projection: whether the profile can be seen, at which level, and whether
        it shows this photo in this place, or one of its events does (``in_an_event``, asked for every address that was
        made here: otherwise its time would tell which of the two said no). The photo itself is looked up only then. An
        address that was not made here is refused before any profile is looked up: that tells only that nobody has ever
        been given it.
        """
        image = self.projection.image_at(address)
        row = self._repo.get_in_open_garden(image.identity_key) if image else None
        if image is None:
            return None
        source = replace(self._decisive(row) if row else _NOBODY, photos=frozenset({image.attachment_id}))
        is_shown_in_event = in_an_event(source, image)
        if not (is_shown_in_event or self.projection.shows_image(source, image)):
            return None
        photo = next(iter(self.showable_photos(source.identity, [image.attachment_id])), None)
        return (photo, image.size) if photo is not None else None

    def list_window(
        self,
        *,
        tenant_key: TenantKey,
        status: IdentityStatus | None = None,
        visibility: IdentityVisibility | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[IdentityView]:
        rows = self._repo.list_window(
            tenant_key=tenant_key, status=status, visibility=visibility, offset=offset, limit=limit
        )
        return [self._view(row) for row in rows]

    def suggest_slugs(
        self, display_name: str, species_key: SpeciesKey | None, *, tenant_key: TenantKey, language: str
    ) -> list[str]:
        """Three free addresses. Free now: whether one is still free is decided when the profile is stored."""
        return self._free_slugs(display_name, self._common_name(species_key, tenant_key, language))

    # ── Write ─────────────────────────────────────────────────────────

    def create(
        self, plant_key: PlantInstanceKey, values: Mapping[str, Any], *, tenant_key: TenantKey, actor: User
    ) -> IdentityView:
        """Give the plant a profile: active, and seen by its garden only (PS-PI-001).

        ``values`` holds the fields that were sent; one that was not gets its default, one sent empty stays empty.

        Raises:
            NotFoundError: the plant does not exist or belongs to another garden.
            AttachmentNotFoundError: a picture is no photo of this plant, whether it exists or not.
            IdentityPlantRemovedError: the plant is no longer in the garden.
            IdentityExistsError: the plant has a profile.
            IdentitySlugTakenError: somebody has the address that was asked for.
            PlantIdentityLimitReachedError: the garden's quota is used up.
            PlantIdentityAddressLimitError: its deleted profiles hold as many addresses as the quota admits profiles.
        """
        plant = self._own_plant(plant_key, tenant_key)
        self._require_photos_of_plant(plant_key, values, tenant_key=tenant_key)
        base, common_name = self._first_values(plant, values, tenant_key=tenant_key, actor=actor)
        wished = values.get("public_slug")
        if wished is not None:
            PlantIdentityEngine.require_valid_slug(wished)
        row = self._store_new(base, wished, common_name)
        logger.info("social_identity_created", tenant=log_tenant(tenant_key))
        return self._view(row)

    def _first_values(
        self, plant: PlantInstance, values: Mapping[str, Any], *, tenant_key: TenantKey, actor: User
    ) -> tuple[dict[str, Any], str | None]:
        """The fields of a new profile except its address, and the common name of its species."""
        language = values.get("language") or PlantIdentityEngine.language_of(actor.locale)
        common_name = self._common_name(plant.species_key, tenant_key, language)
        base: dict[str, Any] = {
            "tenant_key": tenant_key,
            "plant_instance_key": plant.key,
            "created_by": actor.key,
            "display_name": PlantIdentityEngine.first_name(plant.plant_name, common_name, plant.instance_id),
            "since_date": plant.planted_on,
            "language": language,
            "avatar_attachment_id": self._cover_photo(plant, tenant_key),
            **{name: value for name, value in values.items() if name != "public_slug"},
        }
        return base, common_name

    def _unsaved(
        self, plant: PlantInstance, values: Mapping[str, Any], *, tenant_key: TenantKey, actor: User
    ) -> IdentityRow:
        """A profile as :meth:`create` would begin it, without an address or a place in the database."""
        base, _ = self._first_values(plant, values, tenant_key=tenant_key, actor=actor)
        return self._before(plant, PlantIdentity.model_validate({**base, "_key": _UNSAVED, "public_slug": _UNSAVED}))

    def _before(self, plant: PlantInstance, identity: PlantIdentity) -> IdentityRow:
        """``identity`` as it would be stored: with its species, and blocked when the platform blocks the plant."""
        tenant_key = identity.tenant_key
        species = readable_species(self._species, plant.species_key, tenant_key) if plant.species_key else None
        is_blocked = self._repo.is_plant_blocked(plant.key or "", tenant_key=tenant_key)
        return IdentityRow(
            PlantIdentityEngine.created(identity, plant_blocked=is_blocked).identity,
            scientific_name=species.scientific_name if species else None,
            other_names=(*species.common_names, *species.synonyms) if species else (),
            plant_removed=plant.removed_on is not None,
        )

    def _store_new(self, base: dict[str, Any], wished: str | None, common_name: str | None) -> IdentityRow:
        for attempt in range(1, _PROPOSAL_ATTEMPTS + 1):
            slug = wished or self._free_slugs(base["display_name"], common_name)[0]
            identity = PlantIdentity.model_validate({**base, "public_slug": slug})
            try:
                return self._repo.create(identity, admit=partial(self._admit, base["tenant_key"]))
            except (DuplicateError, WriteConflictError) as exc:
                self._require_taken(slug, exc)
                if wished is not None or attempt == _PROPOSAL_ATTEMPTS:
                    raise self._taken(base["display_name"], common_name) from exc
        raise AssertionError("unreachable")  # pragma: no cover

    def update(
        self,
        plant_key: PlantInstanceKey,
        values: Mapping[str, Any],
        *,
        confirm_hints: Collection[TextFinding] = (),
        tenant_key: TenantKey,
        actor: User,
    ) -> IdentityView:
        """Set exactly the fields sent; ``None`` empties one. The address stays (PS-PI-011).

        Raises:
            AttachmentNotFoundError: a new picture is no photo of this plant, whether it exists or not.
            IdentityTextHintsError: people outside the garden may see the profile, and a changed text has a hint that
                is not in ``confirm_hints``.
        """
        self._own_plant(plant_key, tenant_key)
        row = self._repo.get_for_plant(plant_key, tenant_key=tenant_key)
        # A photo that stays may be one of the plant no longer: the public does not see it, and the night clears it.
        new = {name: photo for name, photo in values.items() if row is None or photo != getattr(row.identity, name)}
        self._require_photos_of_plant(plant_key, new, tenant_key=tenant_key)
        return self._change(
            plant_key,
            lambda row: PlantIdentityEngine.change_fields(row.identity, values),
            confirm_hints=confirm_hints,
            tenant_key=tenant_key,
            actor=actor,
        )

    def change_slug(
        self,
        plant_key: PlantInstanceKey,
        slug: str,
        *,
        old_slug_mode: OldSlugMode,
        tenant_key: TenantKey,
        actor: User,
    ) -> IdentityView:
        """PS-PI-011, PS-PI-016. Raises like :meth:`create`, and ``IdentitySlugChangeLimitError``."""
        plant = self._own_plant(plant_key, tenant_key)
        name = ""

        def changed(row: IdentityRow) -> IdentityChange:
            nonlocal name
            name = row.identity.display_name or ""
            return PlantIdentityEngine.change_slug(row.identity, slug, old_slug_mode=old_slug_mode, now=now_utc())

        try:
            return self._change(plant_key, changed, tenant_key=tenant_key, actor=actor)
        except (DuplicateError, WriteConflictError, IdentitySlugTakenError) as exc:
            self._require_taken(slug, exc)
            raise self._taken(name, self._common_name(plant.species_key, tenant_key, actor.locale)) from exc

    def set_visibility(
        self,
        plant_key: PlantInstanceKey,
        visibility: IdentityVisibility,
        *,
        allow_indexing: bool,
        confirm_hints: Collection[TextFinding] = (),
        tenant_key: TenantKey,
        actor: User,
    ) -> IdentityView:
        """Choose who may see the profile. Refused above ``internal`` for cannabis and while the operator's switch is
        off.

        Choosing the level the profile has is also how somebody answers for its own names after they changed.

        Raises:
            IdentityTextHintsError: more people would see the profile, and one of its texts has a hint that is not in
                ``confirm_hints``.
        """

        def changed(row: IdentityRow) -> IdentityChange:
            if visibility != IdentityVisibility.INTERNAL:
                self._refuse_restricted(row)
            return PlantIdentityEngine.change_visibility(
                row.identity, visibility, allow_indexing=allow_indexing, period=self._period, now=now_utc()
            )

        return self._change(
            plant_key, changed, confirm_hints=confirm_hints, asks_names=True, tenant_key=tenant_key, actor=actor
        )

    def set_policy(
        self,
        plant_key: PlantInstanceKey,
        policy: EventPolicy,
        *,
        base_revision: int,
        tenant_key: TenantKey,
        actor: User,
    ) -> IdentityView:
        """Say what the profile tells by itself, for each kind of event (PS-SOC-004). It holds at once, also for events
        recorded before. A released text with a hint nobody has answered for is left out (PS-SOC-072).

        Raises:
            WriteConflictError: somebody changed the rules since ``base_revision``.
        """
        return self._change(
            plant_key,
            lambda row: PlantIdentityEngine.change_policy(row.identity, policy, base_revision=base_revision),
            tenant_key=tenant_key,
            actor=actor,
        )

    def rotate_link(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey, actor: User) -> ShareLink:
        """Make a new secret part for the link; whoever has the old one sees nothing any more (PS-PRI-016).

        Raises:
            IdentityNotUnlistedError: the profile has no such link.
        """
        self._change(
            plant_key, lambda row: PlantIdentityEngine.rotate_link(row.identity), tenant_key=tenant_key, actor=actor
        )
        return self.share_link(plant_key, tenant_key=tenant_key)

    def set_status(
        self, plant_key: PlantInstanceKey, status: IdentityStatus, *, tenant_key: TenantKey, actor: User
    ) -> IdentityView:
        """Pause, resume or archive (§9.5)."""
        return self._change(
            plant_key,
            lambda row: PlantIdentityEngine.change_status(row.identity, status, plant_removed=row.plant_removed),
            tenant_key=tenant_key,
            actor=actor,
        )

    def delete(
        self,
        plant_key: PlantInstanceKey,
        *,
        confirm_slug: str,
        tenant_key: TenantKey,
        requester: User,
        current_password: str | None,
        step_up_code: str | None,
        step_up_token: str | None,
        authenticated_with_api_key: bool,
        client_ip: str | None,
    ) -> None:
        """Delete the profile for good, confirmed by its address and the requester's step-up (PS-SEC-014).

        In light mode nobody signs in, so there is no sign-in to confirm: the typed address is enough there (operator
        decision 2027-01-01). The addresses stay blocked for 90 days; the plant can have a new profile at once, which
        is blocked when this one was.
        """
        identity = self.get(plant_key, tenant_key=tenant_key).identity
        if not echo_matches(confirm_slug, identity.address):
            raise IdentityConfirmSlugMismatchError
        if self._sign_in_required:
            self._step_up_verifier.verify(
                requester,
                action="plant_identity_deletion",
                target=identity.key or "",
                echo_ok=True,
                password=current_password,
                code=step_up_code,
                reauth_token=step_up_token,
                authenticated_with_api_key=authenticated_with_api_key,
                client_ip=client_ip,
            )

        def deleted(row: IdentityRow) -> IdentityChange:
            if row.identity.key != identity.key:  # another profile meanwhile: not the one that was confirmed
                raise IdentityMissingError
            return PlantIdentityEngine.tombstone(row.identity, now=now_utc())

        self._change(plant_key, deleted, tenant_key=tenant_key, actor=requester)
        logger.info("social_identity_deleted", tenant=log_tenant(tenant_key))

    # ── Helpers ───────────────────────────────────────────────────────

    def _change(
        self,
        plant_key: PlantInstanceKey,
        change: Callable[[IdentityRow], IdentityChange],
        *,
        confirm_hints: Collection[TextFinding] = (),
        asks_names: bool = False,
        tenant_key: TenantKey,
        actor: User,
    ) -> IdentityView:
        """``asks_names``: also about the own names nobody has answered for yet, whatever else changes."""
        plant = self._own_plant(plant_key, tenant_key)
        asked = partial(self._without_hints, change, frozenset(confirm_hints), plant, asks_names)
        return self._view(self._repo.change(plant_key, asked, tenant_key=tenant_key, actor_key=actor.key or ""))

    def _without_hints(
        self,
        change: Callable[[IdentityRow], IdentityChange],
        confirmed: frozenset[TextFinding],
        plant: PlantInstance,
        asks_names: bool,
        row: IdentityRow,
    ) -> IdentityChange:
        """PS-SOC-072, for every change: of all texts when more people would see them, else of those that changed.

        Everybody in the garden is told of a hint, and nobody which word it is about. One hint that was not confirmed
        brings all of them again, so that the answer is always the whole list to confirm.
        """
        changed = change(row)
        identity = changed.identity
        level = PlantIdentityEngine.confirmed_level(identity, self._period)
        if level == IdentityVisibility.INTERNAL:
            return changed
        own = self._names(identity, plant).own
        is_raised = PlantIdentityEngine.is_raise(PlantIdentityEngine.confirmed_level(row.identity, self._period), level)
        fields = changed.details.fields or () if changed.details else ()
        texts = PublicTextRulesEngine.texts_of(identity, own, None if is_raised else fields)
        known = row.identity.checked_names
        findings = [
            finding
            for finding in self.findings(identity, {**own, **texts} if asks_names else texts, held=identity.held_texts)
            if finding.field in texts or not finding.answers.issubset(known)
        ]
        if set(findings) - confirmed:
            raise IdentityTextHintsError((finding.field, finding.hint, finding.digest) for finding in findings)
        digests = {text_digest(name) for name in own.values()}
        answered = {answer for answer in known if answered_digest(answer) in digests}
        answered |= {answer for finding in findings if finding.field in own for answer in finding.answers}
        return PlantIdentityEngine.with_checked_names(changed, answered)

    def _own_plant(self, plant_key: PlantInstanceKey, tenant_key: TenantKey) -> PlantInstance:
        """A plant of another garden answers like one that does not exist, readable or not."""
        return require_owned_document(self._plants.get_or_raise, self._plants, plant_key, tenant_key, "PlantInstance")

    def _require_photos_of_plant(
        self, plant_key: PlantInstanceKey, values: Mapping[str, Any], *, tenant_key: TenantKey
    ) -> None:
        """PS-SEC-008. Another plant's photo and another garden's answer like one that does not exist."""
        named = [values[field] for field in PHOTO_FIELDS if values.get(field) is not None]
        own = {photo.key for photo in self._repo.photos_of_plant(plant_key, named, tenant_key=tenant_key)}
        for attachment_id in named:
            if attachment_id not in own:
                raise AttachmentNotFoundError(attachment_id)

    def _cover_photo(self, plant: PlantInstance, tenant_key: TenantKey) -> str | None:
        """The photo a new profile starts with (§9.2)."""
        cover = [plant.cover_photo_ref] if plant.cover_photo_ref else []
        photos = self._repo.photos_of_plant(plant.key or "", cover, tenant_key=tenant_key)
        return photos[0].key if photos else None

    def _photos(self, identity: PlantIdentity) -> list[Attachment]:
        """The pictures the profile names, as far as they are photos of its plant that can have a rendition."""
        return self.showable_photos(
            identity, [photo for field in PHOTO_FIELDS if (photo := getattr(identity, field)) is not None]
        )

    def showable_photos(self, identity: PlantIdentity, attachment_ids: Collection[str]) -> list[Attachment]:
        """Those of ``attachment_ids`` that are photos of the profile's plant and can have a rendition."""
        photos = self._repo.photos_of_plant(
            identity.plant_instance_key or "", attachment_ids, tenant_key=identity.tenant_key
        )
        return [photo for photo in photos if can_render(photo.mime_type) and not photo.renditions_failed]

    @staticmethod
    def _keys_of(photos: Collection[Attachment]) -> frozenset[str]:
        return frozenset(photo.key for photo in photos if photo.key)

    def _admit(self, tenant_key: TenantKey, projected: int, given_up_addresses: int) -> None:
        """Deleted profiles cost no quota but keep their addresses from everybody: these have the same limit."""
        limit = self._entitlements.require(tenant_key, EntitlementDimension.PLANT_IDENTITIES, projected=projected)
        if limit is not None and given_up_addresses >= limit:
            raise PlantIdentityAddressLimitError(limit)

    def _restriction(self, row: IdentityRow) -> VisibilityRestriction | None:
        return PlantIdentityEngine.standing(row, period=self._period, allow_regulated=self._allow_regulated)

    def _restriction_before(self, row: IdentityRow) -> VisibilityRestriction | None:
        """:meth:`_restriction` of a profile that does not exist yet: nobody can read its status."""
        if row.identity.status == IdentityStatus.SUSPENDED:
            return VisibilityRestriction.OPERATOR_BLOCKED
        return self._restriction(row)

    def _refuse_restricted(self, row: IdentityRow) -> None:
        match self._restriction(row):
            case VisibilityRestriction.REGULATED_SPECIES:
                raise IdentityRegulatedSpeciesError
            case VisibilityRestriction.PUBLIC_PROFILES_DISABLED:
                raise IdentityPublicProfilesDisabledError

    def findings(
        self, identity: PlantIdentity, texts: Mapping[str, str], *, held: Collection[str]
    ) -> list[TextFinding]:
        """The hints for ``texts`` of this profile or its events, by the names of ``texts``; ``held`` are those that
        named somebody who has left."""
        if not texts:
            return []
        return PublicTextRulesEngine.findings(
            texts,
            links=identity.links,
            own_address=self._page_url(identity),
            people=Phrases.of_people(self._memberships.active_people_names(tenant_key=identity.tenant_key)),
            blocked=self._blocked_terms,
            marks=self._name_marks,
            held=held,
        )

    def _page_url(self, identity: PlantIdentity) -> str:
        """Without a secret part."""
        return f"{self._app_base_url.rstrip('/')}/p/{identity.address}"

    def _names(self, identity: PlantIdentity, plant: PlantInstance) -> _Names:
        species = readable_species(self._species, plant.species_key, identity.tenant_key)
        cultivar = self._cultivar(plant, identity.tenant_key)
        common_name = (
            localized_vernacular_name(species.common_names, species.common_names_i18n, identity.language)
            if species
            else None
        )
        own: dict[str, str | None] = {}
        if species is not None and species.tenant_key:
            own = {"scientific_name": species.scientific_name, "common_name": common_name}
        if cultivar is not None and cultivar.tenant_key and identity.show_cultivar:
            own["cultivar"] = cultivar.name
        return _Names(
            common_name=common_name,
            cultivar=cultivar.name if cultivar else None,
            own={field: name for field, name in own.items() if name},
        )

    def _withheld_names(self, identity: PlantIdentity, own: Mapping[str, str]) -> frozenset[str]:
        """The own names with a hint nobody has answered for (PS-SOC-072).

        A species or cultivar can be renamed, exchanged, imported over or lent by another garden while the profile is
        seen. Whichever way a name came, it is judged here, when it would be shown.
        """
        return frozenset(
            finding.field
            for finding in self.findings(identity, own, held=identity.held_texts)
            if not finding.answers.issubset(identity.checked_names)
        )

    def _decisive(self, row: IdentityRow) -> ProjectionSource:
        return PlantIdentityEngine.decisive(row, period=self._period, allow_regulated=self._allow_regulated)

    def _source(
        self, row: IdentityRow, plant: PlantInstance, names: _Names, withheld: Collection[str]
    ) -> ProjectionSource:
        decisive = self._decisive(row)
        return ProjectionSource(
            row.identity,
            visibility=decisive.visibility,
            is_regulated=decisive.is_regulated,
            scientific_name=None if "scientific_name" in withheld else row.scientific_name,
            common_name=None if "common_name" in withheld else names.common_name,
            cultivar_name=None if "cultivar" in withheld else names.cultivar,
            removed_on=plant.removed_on,
            photos=self._keys_of(self._photos(row.identity)),
        )

    def _cultivar(self, plant: PlantInstance, tenant_key: TenantKey) -> Cultivar | None:
        return readable_cultivar(self._species, plant.cultivar_key, tenant_key) if plant.cultivar_key else None

    def _view(self, row: IdentityRow) -> IdentityView:
        restriction = self._restriction(row)
        return IdentityView(
            row.identity, PlantIdentityEngine.effective_visibility(row.identity, restriction), restriction
        )

    def _common_name(self, species_key: SpeciesKey | None, tenant_key: TenantKey, language: str) -> str | None:
        species = readable_species(self._species, species_key, tenant_key) if species_key else None
        if species is None:
            return None
        return localized_vernacular_name(species.common_names, species.common_names_i18n, language)

    def _require_taken(self, slug: str, exc: Exception) -> None:
        """A write conflict can also come from another change of the same profile: then it stays a conflict (409)."""
        if isinstance(exc, WriteConflictError) and not self._repo.taken_slugs([slug]):
            raise exc

    def _free_slugs(self, display_name: str, common_name: str | None) -> list[str]:
        candidates = PlantIdentityEngine.slug_candidates(display_name, common_name)
        free: list[str] = []
        while len(free) < SUGGESTIONS:
            batch = list(islice(candidates, _CANDIDATES_PER_READ))
            taken = self._repo.taken_slugs(batch)
            free.extend(slug for slug in batch if slug not in taken)
        return free[:SUGGESTIONS]

    def _taken(self, display_name: str, common_name: str | None) -> IdentitySlugTakenError:
        return IdentitySlugTakenError(self._free_slugs(display_name, common_name))
