"""The rules of a plant profile: its address, its states, who may see it (REQ-055 §9, §17.5; F-39). Pure logic."""

from __future__ import annotations

import re
import secrets
import unicodedata
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any

from app.common.enums import (
    EventMode,
    IdentityStatus,
    IdentityStatusReason,
    IdentityVisibility,
    OldSlugMode,
    PlantEventType,
    ProfileBlockReason,
    ProfileReleaseReason,
    SlugEntryMode,
    SocialActorKind,
    SocialAuditAction,
    TextHint,
    VisibilityRestriction,
)
from app.common.exceptions import (
    IdentityInvalidTransitionError,
    IdentityNotUnlistedError,
    IdentitySlugChangeLimitError,
    IdentitySlugInvalidError,
    IdentitySlugReservedError,
    IdentitySlugTakenError,
    PolicyFieldNotDisclosableError,
    PolicyUnknownEventTypeError,
    WriteConflictError,
)
from app.common.locale import DEFAULT_LOCALE
from app.common.request_context import current_request_id
from app.common.text import LOOKALIKES, shows_something, without_hidden_characters
from app.domain.engines.tenant_engine import TenantEngine
from app.domain.models.event_policy import DEFAULT_POLICY, EventPolicy, EventRule
from app.domain.models.plant_event import disclosable_fields
from app.domain.models.plant_identity import (
    DISPLAY_NAME_MAX_LENGTH,
    LANGUAGE_MAX_LENGTH,
    LANGUAGE_PATTERN,
    OWN_NAME_FIELDS,
    PHOTO_FIELDS,
    SLUG_MAX_LENGTH,
    SLUG_MIN_LENGTH,
    SLUG_PATTERN,
    IdentityChange,
    IdentityRow,
    PlantIdentity,
    SlugHistoryEntry,
    SocialActor,
    SocialAuditDetails,
    SocialAuditEvent,
    SocialAuditSubject,
)
from app.domain.models.public_projection import ProjectionSource

#: PS-PI-011, PS-PI-016, §9.5.
REDIRECT_DAYS = 365
TOMBSTONE_DAYS = 90
SLUG_CHANGE_WINDOW = timedelta(days=30)
MAX_SLUG_CHANGES = 3
SUGGESTIONS = 3

#: NFR-011 R-31 - how long the log of the profiles is kept.
SOCIAL_AUDIT_RETENTION_DAYS = 365

#: The modules of the application (REQ-042); ``src/frontend/src/config/moduleCatalog.ts`` owns the list,
#: ``test_plant_identity_rules_match_their_source.py`` compares the two.
MODULE_KEYS: frozenset[str] = frozenset(
    {
        "ai",
        "ai_assistant",
        "aquaponics",
        "automation",
        "calculators",
        "calendar",
        "companion",
        "dashboard",
        "diary",
        "garden_planner",
        "glossary",
        "harvest",
        "inventory",
        "ipm",
        "locations",
        "master_data",
        "nutrition",
        "onboarding",
        "overwintering",
        "phases",
        "plants",
        "post_harvest",
        "propagation",
        "runs",
        "settings",
        "substrates",
        "tanks",
        "tasks",
        "watering",
    }
)

#: PS-PI-010 — addresses no profile gets. A module key is written as it would look in an address.
RESERVED_SLUGS: frozenset[str] = frozenset(
    {
        "activitypub",
        "admin",
        "api",
        "app",
        "assets",
        "auth",
        "health",
        "impressum",
        "inbox",
        "kamerplanter",
        "login",
        "mastodon",
        "outbox",
        "p",
        "privacy",
        "register",
        "static",
        "t",
        "users",
        "well-known",
    }
) | frozenset(key.replace("_", "-") for key in MODULE_KEYS)

#: What a person may do with the status of a profile (§9.5). The platform's block is neither set nor lifted here.
_USER_TRANSITIONS: Mapping[IdentityStatus, frozenset[IdentityStatus]] = {
    IdentityStatus.ACTIVE: frozenset({IdentityStatus.PAUSED, IdentityStatus.ARCHIVED}),
    IdentityStatus.PAUSED: frozenset({IdentityStatus.ACTIVE, IdentityStatus.ARCHIVED}),
    IdentityStatus.ARCHIVED: frozenset({IdentityStatus.ACTIVE}),
}

#: From the closest circle to everybody.
_LEVELS = (IdentityVisibility.INTERNAL, IdentityVisibility.UNLISTED, IdentityVisibility.PUBLIC)

#: §17.5 — cannabis within a word, also misspelt with one n or a K, and the species that "C." may stand for.
_CANNABIS = re.compile(r"[ck]an+abis|mari[hj]uana")
_CANNABIS_SPECIES = frozenset({"sativa", "indica", "ruderalis"})
#: What hemp is called, and what may stand beside it without making another plant of it: "Sunn hemp", "Hanf-Palme".
_HEMP = frozenset(
    {"hanf", "hemp", "nutzhanf", "faserhanf", "industriehanf", "kulturhanf", "medizinalhanf", "hanfpflanze"}
)
_OF_HEMP = frozenset(
    {"echter", "gewohnlicher", "gewoehnlicher", "gemeiner", "indischer", "medizinischer"}
    | {"industrial", "common", "true", "fibre", "fiber", "medical", "pflanze", "plant"}
)


def _words(name: str) -> list[str]:
    """The runs of letters in ``name``, without accents and without characters nobody sees."""
    return re.findall(r"[^\W\d_]+", _plain(name))


def _plain(name: str) -> str:
    seen = "".join(
        c
        for c in unicodedata.normalize("NFKD", name.translate(LOOKALIKES))
        if unicodedata.category(c) not in ("Cf", "Mn")
    )
    return seen.casefold()


def _names_cannabis(name: str) -> bool:
    """Whether a scientific or common name is one of cannabis. A word counts as one across "-", "." and the like."""
    words = [word for word in _words(name) if word != "x"]
    joined = re.sub(r"[^\w\s]|[\d_]", "", _plain(name))
    short = words[:1] == ["c"] and not _CANNABIS_SPECIES.isdisjoint(words[1:2])
    hemp = not _HEMP.isdisjoint(words) and _HEMP.union(_OF_HEMP).issuperset(words)
    return _CANNABIS.search(joined) is not None or short or hemp


class PlantIdentityEngine:
    # ── Address ───────────────────────────────────────────────────────

    @staticmethod
    def require_valid_slug(slug: str) -> None:
        if not SLUG_MIN_LENGTH <= len(slug) <= SLUG_MAX_LENGTH or not re.fullmatch(SLUG_PATTERN, slug):
            raise IdentitySlugInvalidError
        if slug in RESERVED_SLUGS:
            raise IdentitySlugReservedError

    @classmethod
    def is_usable_slug(cls, slug: str) -> bool:
        try:
            cls.require_valid_slug(slug)
        except IdentitySlugInvalidError, IdentitySlugReservedError:
            return False
        return True

    @staticmethod
    def _transliterated(text: str | None) -> str:
        # The leading letter keeps generate_slug from answering "tenant" for a text without a Latin letter.
        return TenantEngine.generate_slug(f"x {text or ''}").removeprefix("x").strip("-")

    @classmethod
    def slug_candidates(cls, display_name: str, common_name: str | None) -> Iterator[str]:
        """Addresses to propose, best first: name and common name, then numbered, then with a random ending."""
        name, kind = cls._transliterated(display_name), cls._transliterated(common_name)
        if kind and f"-{kind}-" not in f"-{name}-":
            name = f"{name}-{kind}"
        base = name.strip("-") or "plant"
        if len(base) < SLUG_MIN_LENGTH:
            base = f"{base}-plant"

        def ending(suffix: str) -> str:
            return base[: SLUG_MAX_LENGTH - len(suffix)].rstrip("-") + suffix

        yield from filter(cls.is_usable_slug, (ending(""), *(ending(f"-{number}") for number in range(2, 20))))
        while True:
            yield ending(f"-{secrets.token_hex(3)}")

    @classmethod
    def change_slug(
        cls, identity: PlantIdentity, slug: str, *, old_slug_mode: OldSlugMode, now: datetime
    ) -> IdentityChange:
        """Give the profile another address; the old one redirects for a year or is blocked (PS-PI-016)."""
        cls._require_kept(identity)
        cls._require_not_blocked(identity)
        cls.require_valid_slug(slug)
        if slug == identity.public_slug:
            return IdentityChange(identity, SocialAuditAction.IDENTITY_CHANGED, None)
        recent = [changed for changed in identity.slug_changed_at if changed > now - SLUG_CHANGE_WINDOW]
        if len(recent) >= MAX_SLUG_CHANGES:
            raise IdentitySlugChangeLimitError(min(recent) + SLUG_CHANGE_WINDOW - now)
        history = []
        for entry in identity.slug_history:
            if entry.slug != slug:
                history.append(entry)
            elif entry.mode == SlugEntryMode.BLOCKED:
                raise IdentitySlugTakenError([])  # its own address too: the block was asked for
        redirects = old_slug_mode == OldSlugMode.REDIRECT
        mode = SlugEntryMode.REDIRECT if redirects else SlugEntryMode.BLOCKED
        history.append(
            SlugHistoryEntry(
                slug=identity.address,
                mode=mode,
                valid_until=now + timedelta(days=REDIRECT_DAYS if redirects else TOMBSTONE_DAYS),
            )
        )
        changes: dict[str, Any] = {
            "public_slug": slug,
            "slug_history": history,
            "slug_changed_at": [*recent, now],
            "publication_epoch": identity.publication_epoch + 1,
        }
        if identity.visibility == IdentityVisibility.UNLISTED:
            changes["unlisted_access_token"] = cls.new_access_token()
        return IdentityChange(
            cls._with(identity, changes),
            SocialAuditAction.IDENTITY_CHANGED,
            SocialAuditDetails(fields=["public_slug"], old_slug_mode=mode),
        )

    @staticmethod
    def new_access_token() -> str:
        """The secret part of the link to an unlisted profile: 32 characters, 128 bit."""
        return secrets.token_hex(16)

    @classmethod
    def rotate_link(cls, identity: PlantIdentity) -> IdentityChange:
        """Another secret part; the old link and the old picture addresses end (PS-PRI-016).

        Also while the operator blocks the profile: whoever wants a link to stop working need not wait for that.
        """
        cls._require_kept(identity)
        if identity.visibility != IdentityVisibility.UNLISTED:
            raise IdentityNotUnlistedError
        changes = {
            "unlisted_access_token": cls.new_access_token(),
            "publication_epoch": identity.publication_epoch + 1,
        }
        return IdentityChange(
            cls._with(identity, changes), SocialAuditAction.IDENTITY_LINK_ROTATED, SocialAuditDetails()
        )

    @staticmethod
    def leads_on(identity: PlantIdentity, slug: str, *, now: datetime) -> bool:
        """Whether ``slug`` is an earlier address of the profile that still leads to the current one."""
        return any(
            entry.slug == slug and entry.mode == SlugEntryMode.REDIRECT and entry.valid_until > now
            for entry in identity.slug_history
        )

    # ── Fields ────────────────────────────────────────────────────────

    @staticmethod
    def language_of(locale: str) -> str:
        """The language of an account as a language tag. An account holds free text: ``de_DE``, ``DE``, ``german``."""
        primary: str
        primary, hyphen, rest = locale.strip().replace("_", "-").partition("-")
        tag = primary.lower() + hyphen + rest
        fits = re.fullmatch(LANGUAGE_PATTERN, tag) and len(tag) <= LANGUAGE_MAX_LENGTH
        return tag if fits else DEFAULT_LOCALE

    @staticmethod
    def first_name(*names: str | None) -> str:
        """The first of ``names`` that can name a profile. They come from other records, which hold any text."""
        usable = (without_hidden_characters(name or "").strip()[:DISPLAY_NAME_MAX_LENGTH] for name in names)
        return next(filter(shows_something, usable), "")

    @classmethod
    def change_fields(cls, identity: PlantIdentity, values: Mapping[str, Any]) -> IdentityChange:
        """Set exactly ``values``; the audit names the fields that differ, not what they say."""
        cls._require_kept(identity)
        changed = sorted(name for name, value in values.items() if getattr(identity, name) != value)
        details = SocialAuditDetails(fields=changed) if changed else None
        return IdentityChange(cls._with(identity, values), SocialAuditAction.IDENTITY_CHANGED, details)

    @classmethod
    def change_policy(cls, identity: PlantIdentity, policy: EventPolicy, *, base_revision: int) -> IdentityChange:
        """Another set of rules. The audit names the kinds of event whose rule differs.

        Raises:
            WriteConflictError: the rules are no longer those of ``base_revision``.
        """
        cls._require_kept(identity)
        if identity.policy_revision != base_revision:
            raise WriteConflictError("PlantIdentity", "the rules were changed since they were read")
        before = identity.event_policy
        changed = [kind.value for kind, rule in policy.rules.items() if before.rules[kind] != rule]
        if before.show_own_actions_immediately != policy.show_own_actions_immediately:
            changed.append("show_own_actions_immediately")
        stored = None if policy == DEFAULT_POLICY else policy
        details = SocialAuditDetails(fields=changed) if changed else None
        revision = base_revision + 1 if changed else base_revision
        fields = {"policy": stored, "policy_revision": revision}
        return IdentityChange(cls._with(identity, fields), SocialAuditAction.POLICY_CHANGED, details)

    @staticmethod
    def policy_of(
        rules: Mapping[str, tuple[EventMode, Sequence[str]]], *, show_own_actions_immediately: bool
    ) -> EventPolicy:
        """The policy somebody sent; the errors name what the model only refuses."""
        for name, (_, disclose) in rules.items():
            if name not in PlantEventType:
                raise PolicyUnknownEventTypeError(name)
            for field in sorted(set(disclose) - disclosable_fields(PlantEventType(name))):
                raise PolicyFieldNotDisclosableError(name, field)
        return EventPolicy(
            rules={
                PlantEventType(name): EventRule(mode=mode, disclose=list(disclose))
                for name, (mode, disclose) in rules.items()
            },
            show_own_actions_immediately=show_own_actions_immediately,
        )

    @classmethod
    def without_photos(cls, identity: PlantIdentity, gone: Collection[str]) -> IdentityChange:
        """The photos in ``gone`` are photos of the plant no longer: the profile lets go of them (F-41)."""
        emptied = {name: None for name in PHOTO_FIELDS if getattr(identity, name) in gone}
        details = SocialAuditDetails(fields=sorted(emptied)) if emptied else None
        return IdentityChange(cls._with(identity, emptied), SocialAuditAction.IDENTITY_CHANGED, details)

    @classmethod
    def with_checked_names(cls, change: IdentityChange, digests: Collection[str]) -> IdentityChange:
        """``change``, and the garden answered for the own names with these digests."""
        wanted = sorted(digests)
        if wanted == change.identity.checked_names:
            return change
        details = change.details or SocialAuditDetails(fields=["checked_names"])
        return IdentityChange(cls._with(change.identity, {"checked_names": wanted}), change.action, details)

    # ── Visibility ────────────────────────────────────────────────────

    @staticmethod
    def is_regulated(scientific_name: str | None, other_names: Iterable[str] = ()) -> bool:
        """Cannabis by its names (§17.5). In doubt yes: a species without a readable name is not shown either."""
        words = _words(scientific_name or "")
        if not words or words[0] in _HEMP:  # "Hanf Finola": no scientific name begins with hemp
            return True
        return any(map(_names_cannabis, (scientific_name or "", *other_names)))

    @classmethod
    def restriction(
        cls,
        scientific_name: str | None,
        other_names: Iterable[str],
        *,
        allow_regulated: bool,
        public_profiles_enabled: bool,
    ) -> VisibilityRestriction | None:
        if not allow_regulated and cls.is_regulated(scientific_name, other_names):
            return VisibilityRestriction.REGULATED_SPECIES
        return None if public_profiles_enabled else VisibilityRestriction.PUBLIC_PROFILES_DISABLED

    @classmethod
    def standing(cls, row: IdentityRow, *, period: str | None, allow_regulated: bool) -> VisibilityRestriction | None:
        """What keeps the profile from being shown at its level in the ``period`` of the operator's switch."""
        restriction = cls.restriction(
            row.scientific_name,
            row.other_names,
            allow_regulated=allow_regulated,
            public_profiles_enabled=period is not None,
        )
        if restriction is not None:
            return restriction
        is_confirmed = cls.confirmed_level(row.identity, period) == row.identity.visibility
        return None if is_confirmed else VisibilityRestriction.NOT_CONFIRMED

    @classmethod
    def decisive(cls, row: IdentityRow, *, period: str | None, allow_regulated: bool) -> ProjectionSource:
        """What decides whether the profile is shown, without anything that is shown."""
        restriction = cls.standing(row, period=period, allow_regulated=allow_regulated)
        return ProjectionSource(
            row.identity,
            visibility=cls.effective_visibility(row.identity, restriction),
            is_regulated=restriction == VisibilityRestriction.REGULATED_SPECIES,
        )

    @staticmethod
    def effective_visibility(identity: PlantIdentity, restriction: VisibilityRestriction | None) -> IdentityVisibility:
        """The level that applies. Decided anew on every read: the plant's species or the setting may change later."""
        hidden = restriction is not None or identity.status in (IdentityStatus.SUSPENDED, IdentityStatus.DELETED)
        return IdentityVisibility.INTERNAL if hidden else identity.visibility

    @staticmethod
    def confirmed_level(identity: PlantIdentity, period: str | None) -> IdentityVisibility:
        """The level somebody chose in the current ``period`` of the operator's switch (``None``: it is off).

        It says nothing about a block of the profile or its species: both can end, and then this level applies.
        """
        is_confirmed = period is not None and identity.level_chosen_in == period
        return identity.visibility if is_confirmed else IdentityVisibility.INTERNAL

    @staticmethod
    def is_raise(old: IdentityVisibility, new: IdentityVisibility) -> bool:
        """Whether more people would see the profile at ``new``."""
        return _LEVELS.index(new) > _LEVELS.index(old)

    @classmethod
    def change_visibility(
        cls,
        identity: PlantIdentity,
        visibility: IdentityVisibility,
        *,
        allow_indexing: bool,
        period: str | None,
        now: datetime,
    ) -> IdentityChange:
        """Choose the level in this ``period`` of the operator's switch.

        The level the profile has already counts as chosen anew when it is from another period: it is published again,
        so the link and the picture addresses are new ones.
        """
        cls._require_kept(identity)
        shown = visibility != IdentityVisibility.INTERNAL
        if cls.is_raise(cls.confirmed_level(identity, period), visibility):
            cls._require_not_blocked(identity)
        changes: dict[str, Any] = {}
        details = SocialAuditDetails()
        if visibility != identity.visibility or (shown and identity.level_chosen_in != period):
            unlisted = visibility == IdentityVisibility.UNLISTED
            changes = {
                "visibility": visibility,
                "level_chosen_in": period if shown else None,
                "publication_epoch": identity.publication_epoch + 1,
                "unlisted_access_token": cls.new_access_token() if unlisted else None,
                "published_at": identity.published_at or (now if shown else None),
            }
            details.from_visibility, details.to_visibility = identity.visibility, visibility
        indexing = allow_indexing and visibility == IdentityVisibility.PUBLIC
        if indexing != identity.allow_indexing:
            changes["allow_indexing"] = indexing
            details.fields = ["allow_indexing"]
        return IdentityChange(
            cls._with(identity, changes), SocialAuditAction.IDENTITY_CHANGED, details if changes else None
        )

    # ── The platform's block ──────────────────────────────────────────

    @classmethod
    def block(cls, identity: PlantIdentity, reason: ProfileBlockReason) -> IdentityChange:
        """The operator blocks the profile (§9.5). Its chosen level stays; its picture addresses end."""
        if identity.status not in (IdentityStatus.ACTIVE, IdentityStatus.PAUSED, IdentityStatus.ARCHIVED):
            raise IdentityInvalidTransitionError(identity.status, IdentityStatus.SUSPENDED)
        remembering = cls._with(identity, {"status_before_block": identity.status})
        change = cls._to_status(remembering, IdentityStatus.SUSPENDED, IdentityStatusReason.OPERATOR)
        return cls._by_operator(change, reason)

    @classmethod
    def release(cls, identity: PlantIdentity, reason: ProfileReleaseReason, *, plant_removed: bool) -> IdentityChange:
        """The operator lifts the block: at the profile, or at what is left of a deleted one (PS-PI-017).

        It is what it was before the block: one the garden had paused stays paused. A profile whose plant left the
        garden meanwhile goes to the archive. Who sees it is what the garden chose.
        """
        if cls.is_block_marker(identity):
            lifted = cls._with(identity, {"status_reason": None})
            details = SocialAuditDetails(from_status=identity.status, to_status=identity.status)
            return cls._by_operator(IdentityChange(lifted, SocialAuditAction.OPERATOR_SUSPEND, details), reason)
        if identity.status != IdentityStatus.SUSPENDED:
            raise IdentityInvalidTransitionError(identity.status, IdentityStatus.ACTIVE)
        if plant_removed:
            change = cls._to_status(identity, IdentityStatus.ARCHIVED, IdentityStatusReason.PLANT_REMOVED)
        else:
            before = identity.status_before_block or IdentityStatus.ACTIVE
            change = cls._to_status(
                identity, before, None if before == IdentityStatus.ACTIVE else IdentityStatusReason.USER
            )
        return cls._by_operator(
            IdentityChange(cls._with(change.identity, {"status_before_block": None}), change.action, change.details),
            reason,
        )

    @staticmethod
    def is_block_marker(identity: PlantIdentity) -> bool:
        return identity.status == IdentityStatus.DELETED and identity.status_reason == IdentityStatusReason.OPERATOR

    @staticmethod
    def _by_operator(change: IdentityChange, reason: ProfileBlockReason | ProfileReleaseReason) -> IdentityChange:
        details = (change.details or SocialAuditDetails()).model_copy(update={"operator_reason": reason})
        return IdentityChange(change.identity, SocialAuditAction.OPERATOR_SUSPEND, details)

    # ── Life ──────────────────────────────────────────────────────────

    @classmethod
    def created(
        cls, identity: PlantIdentity, *, plant_blocked: bool, held_texts: Collection[str] = ()
    ) -> IdentityChange:
        """A new profile. That of a plant whose deleted profile the platform had blocked starts blocked.

        ``held_texts``: what the deleted ones of the plant held. The rules start at a random revision, so that a page
        opened for a deleted profile cannot write over them.
        """
        identity = cls._with(identity, {"policy_revision": secrets.randbelow(2**31), "held_texts": sorted(held_texts)})
        details = SocialAuditDetails()
        if plant_blocked:
            details.to_status, details.reason = IdentityStatus.SUSPENDED, IdentityStatusReason.OPERATOR
            identity = cls._with(identity, {"status": details.to_status, "status_reason": details.reason})
        return IdentityChange(identity, SocialAuditAction.IDENTITY_CREATED, details)

    @classmethod
    def change_status(cls, identity: PlantIdentity, status: IdentityStatus, *, plant_removed: bool) -> IdentityChange:
        """A person's change (§9.5). A profile of a plant that left the garden stays archived."""
        if status not in _USER_TRANSITIONS.get(identity.status, frozenset()):
            raise IdentityInvalidTransitionError(identity.status, status)
        if plant_removed and status != IdentityStatus.ARCHIVED:
            raise IdentityInvalidTransitionError(identity.status, status)
        return cls._to_status(identity, status, IdentityStatusReason.USER)

    @classmethod
    def archive_for_removed_plant(cls, identity: PlantIdentity) -> IdentityChange | None:
        """The plant left the garden. The platform's block outlasts that: an archived profile could be seen again."""
        if identity.status not in (IdentityStatus.ACTIVE, IdentityStatus.PAUSED):
            return None
        return cls._to_status(identity, IdentityStatus.ARCHIVED, IdentityStatusReason.PLANT_REMOVED)

    @classmethod
    def _to_status(
        cls, identity: PlantIdentity, status: IdentityStatus, reason: IdentityStatusReason | None
    ) -> IdentityChange:
        return IdentityChange(
            cls._with(
                identity,
                {"status": status, "status_reason": reason, "publication_epoch": identity.publication_epoch + 1},
            ),
            SocialAuditAction.IDENTITY_STATUS_CHANGED,
            SocialAuditDetails(from_status=identity.status, to_status=status, reason=reason),
        )

    @classmethod
    def tombstone(cls, identity: PlantIdentity, *, now: datetime, plant_removed: bool = False) -> IdentityChange:
        """What a deleted profile leaves: its addresses, blocked, and nothing it said (§9.5).

        A profile the platform blocked also leaves the block: deleting it and starting anew would undo it otherwise.
        When the plant is deleted too, ``lift_block_left_by_deletion`` ends it.
        """
        if identity.status == IdentityStatus.DELETED:
            raise IdentityInvalidTransitionError(identity.status, IdentityStatus.DELETED)
        blocked = identity.status == IdentityStatus.SUSPENDED
        until = now + timedelta(days=TOMBSTONE_DAYS)
        left = PlantIdentity(
            _key=identity.key,
            tenant_key=identity.tenant_key,
            former_plant_instance_key=identity.plant_instance_key,
            public_slug=identity.public_slug,
            slug_history=[
                SlugHistoryEntry(slug=entry.slug, mode=SlugEntryMode.BLOCKED, valid_until=max(entry.valid_until, until))
                for entry in identity.slug_history
            ],
            status=IdentityStatus.DELETED,
            status_reason=IdentityStatusReason.OPERATOR if blocked else None,
            deleted_at=now,
            held_texts=cls._names_to_ask_about(identity),
        )
        reason = IdentityStatusReason.PLANT_REMOVED if plant_removed else IdentityStatusReason.USER
        return IdentityChange(
            left, SocialAuditAction.IDENTITY_DELETED, SocialAuditDetails(from_status=identity.status, reason=reason)
        )

    @staticmethod
    def _names_to_ask_about(identity: PlantIdentity) -> list[str]:
        """Of the own names, which the next profile of the plant shows again; its other texts are new.

        The confirmations end here. Which name one was about is not stored, so the next profile asks about each.
        """
        is_answered = f"{TextHint.PERSON_NAME}:" in " ".join(identity.checked_names)
        return [name for name in OWN_NAME_FIELDS if is_answered or name in identity.held_texts]

    # ── Archive of a garden ───────────────────────────────────────────

    @staticmethod
    def travels(row: Mapping[str, Any]) -> bool:
        """Whether a stored profile goes into, or comes out of, a garden archive (REQ-056 §8.3)."""
        return row.get("status") not in (IdentityStatus.DELETED, IdentityStatus.SUSPENDED)

    @staticmethod
    def plant_had_left(plant: Mapping[str, Any]) -> bool:
        """Whether a plant of an archive had left its garden."""
        return plant.get("removed_on") is not None

    @classmethod
    def imported(
        cls,
        row: Mapping[str, Any],
        *,
        taken: Collection[str],
        removed_plants: Collection[str],
        photos: Collection[str] = (),
        now: datetime,
    ) -> dict[str, Any]:
        """A profile from an archive: seen by its garden only, at an address that is free here.

        ``taken`` holds the wished addresses that this installation or an earlier row of the archive has. Anybody can
        edit an archive, so a field is taken over by name or not at all. ``removed_plants`` are the plants of the
        archive that had left their garden, ``photos`` the keys here of the photos the archive has of this plant: a
        profile photo or title image that is none of them stays behind.
        """
        slug = str(row.get("public_slug") or "")
        if slug in taken or not cls.is_usable_slug(slug):
            base = slug if cls.is_usable_slug(slug) else str(row.get("display_name") or "")
            slug = f"{cls._transliterated(base)[: SLUG_MAX_LENGTH - 7].strip('-') or 'plant'}-{secrets.token_hex(3)}"
        profile: dict[str, Any] = {
            **{name: row[name] for name in _IMPORTED if row.get(name) is not None},
            **{name: row[name] for name in PHOTO_FIELDS if row.get(name) in photos},
            "public_slug": slug,
            "held_slugs": [slug],
            "slug_history": [],
            "slug_changed_at": [],
            "visibility": IdentityVisibility.INTERNAL.value,
            "allow_indexing": False,
            "publication_epoch": 0,
            "created_at": row.get("created_at") or now.isoformat(),
            "updated_at": now.isoformat(),
        }
        if row.get("plant_instance_key") in removed_plants:
            profile["status"] = IdentityStatus.ARCHIVED.value
            profile["status_reason"] = IdentityStatusReason.PLANT_REMOVED.value
        elif row.get("status_reason") == IdentityStatusReason.USER:
            profile["status_reason"] = IdentityStatusReason.USER.value
        return profile

    # ── Audit ─────────────────────────────────────────────────────────

    @staticmethod
    def audit_event(
        change: IdentityChange, identity_key: str, *, tenant_key: str, now: datetime, actor_key: str | None
    ) -> SocialAuditEvent:
        """The row about ``change``. Without an account the application itself acted."""
        kind = SocialActorKind.USER if actor_key else SocialActorKind.SYSTEM
        if change.action == SocialAuditAction.OPERATOR_SUSPEND:
            kind = SocialActorKind.OPERATOR
        return SocialAuditEvent(
            tenant_key=tenant_key,
            occurred_at=now,
            actor=SocialActor(kind=kind, user_key=actor_key),
            action=change.action,
            subject=SocialAuditSubject(type="plant_identity", key=identity_key),
            details=change.details or SocialAuditDetails(),
            request_id=current_request_id(),
        )

    @classmethod
    def import_audit(cls, profile: Mapping[str, Any], *, now: datetime) -> dict[str, Any]:
        """The row about a profile that :meth:`imported` made."""
        identity = PlantIdentity.model_validate(profile)
        change = IdentityChange(identity, SocialAuditAction.IDENTITY_CREATED, SocialAuditDetails())
        event = cls.audit_event(change, identity.key or "", tenant_key=identity.tenant_key, now=now, actor_key=None)
        return event.model_dump(mode="json", exclude={"key"}, exclude_none=True)

    # ── Helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _require_kept(identity: PlantIdentity) -> None:
        if identity.status == IdentityStatus.DELETED:
            raise IdentityInvalidTransitionError(identity.status, identity.status)

    @staticmethod
    def _require_not_blocked(identity: PlantIdentity) -> None:
        if identity.status == IdentityStatus.SUSPENDED:
            raise IdentityInvalidTransitionError(identity.status, identity.status)

    @staticmethod
    def _with(identity: PlantIdentity, changes: Mapping[str, Any]) -> PlantIdentity:
        """``identity`` with ``changes``, validated as a whole (``model_copy`` would not)."""
        fields = {name: getattr(identity, name) for name in PlantIdentity.model_fields}
        return PlantIdentity.model_validate({**fields, **changes})


#: What a profile from an archive brings along; the rest starts as in a new one. No consent to a preview: it was given
#: for a link that does not work here.
_IMPORTED = (
    "_key",
    "tenant_key",
    "plant_instance_key",
    "display_name",
    "bio",
    "ambience_text",
    "origin_text",
    "since_date",
    "since_precision",
    "show_cultivar",
    "age_display",
    "show_lifespan",
    "location_disclosure",
    "location_label",
    "links",
    "language",
    "personality_preset",
    "show_year_review",
    "show_before_after",
    "policy",
    "status",
    "created_by",
)
