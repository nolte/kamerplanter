"""The rules of a plant profile: its address, its states, who may see it (REQ-055 §9, §17.5; F-39). Pure logic."""

from __future__ import annotations

import re
import secrets
import unicodedata
from collections.abc import Collection, Iterable, Iterator, Mapping
from datetime import datetime, timedelta
from typing import Any

from app.common.enums import (
    IdentityStatus,
    IdentityStatusReason,
    IdentityVisibility,
    OldSlugMode,
    SlugEntryMode,
    SocialAuditAction,
    VisibilityRestriction,
)
from app.common.exceptions import (
    IdentityInvalidTransitionError,
    IdentitySlugChangeLimitError,
    IdentitySlugInvalidError,
    IdentitySlugReservedError,
    IdentitySlugTakenError,
)
from app.common.locale import DEFAULT_LOCALE
from app.common.text import without_hidden_characters
from app.domain.engines.tenant_engine import TenantEngine
from app.domain.models.plant_identity import (
    DISPLAY_NAME_MAX_LENGTH,
    LANGUAGE_MAX_LENGTH,
    LANGUAGE_PATTERN,
    SLUG_MAX_LENGTH,
    SLUG_MIN_LENGTH,
    SLUG_PATTERN,
    IdentityChange,
    PlantIdentity,
    SlugHistoryEntry,
    SocialAuditDetails,
)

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

#: §17.5 — what cannabis is called, and the species that "C." may stand for.
_HEMP = frozenset({"hanf", "hemp"})
_CANNABIS = _HEMP | {"cannabis", "marihuana", "marijuana"}
_CANNABIS_SPECIES = frozenset({"sativa", "indica", "ruderalis"})


def _words(name: str) -> list[str]:
    """The runs of letters in ``name``, without accents and without characters nobody sees."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if unicodedata.category(c) not in ("Cf", "Mn"))
    return re.findall(r"[^\W\d_]+", plain.casefold())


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
                slug=identity.public_slug,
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

    # ── Fields ────────────────────────────────────────────────────────

    @staticmethod
    def language_of(locale: str) -> str:
        """The language of an account as a language tag. An account holds free text: ``de_DE``, ``DE``, ``german``."""
        primary, hyphen, rest = locale.strip().replace("_", "-").partition("-")
        tag = primary.lower() + hyphen + rest
        fits = re.fullmatch(LANGUAGE_PATTERN, tag) and len(tag) <= LANGUAGE_MAX_LENGTH
        return tag if fits else DEFAULT_LOCALE

    @staticmethod
    def first_name(*names: str | None) -> str:
        """The first of ``names`` that can name a profile. They come from other records, which hold any text."""
        usable = (without_hidden_characters(name or "").strip()[:DISPLAY_NAME_MAX_LENGTH] for name in names)
        return next(filter(None, usable), "")

    @classmethod
    def change_fields(cls, identity: PlantIdentity, values: Mapping[str, Any]) -> IdentityChange:
        """Set exactly ``values``; the audit names the fields that differ, not what they say."""
        cls._require_kept(identity)
        changed = sorted(name for name, value in values.items() if getattr(identity, name) != value)
        details = SocialAuditDetails(fields=changed) if changed else None
        return IdentityChange(cls._with(identity, values), SocialAuditAction.IDENTITY_CHANGED, details)

    # ── Visibility ────────────────────────────────────────────────────

    @staticmethod
    def is_regulated(scientific_name: str | None, other_names: Iterable[str] = ()) -> bool:
        """Cannabis by its names (§17.5). In doubt yes: a species without a readable name is not shown either."""
        words = [word for word in _words(scientific_name or "") if word != "x"]
        if not words or _CANNABIS & set(words) or (words[0] == "c" and words[1:2] and words[1] in _CANNABIS_SPECIES):
            return True
        # "Sunn hemp" and "Hanf-Palme" are other plants: as a common name these two count only on their own.
        return any(
            (_CANNABIS - _HEMP) & set(known) or (len(known) == 1 and known[0] in _HEMP)
            for known in map(_words, other_names)
        )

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

    @staticmethod
    def effective_visibility(identity: PlantIdentity, restriction: VisibilityRestriction | None) -> IdentityVisibility:
        """The level that applies. Decided anew on every read: the plant's species or the setting may change later."""
        hidden = restriction is not None or identity.status in (IdentityStatus.SUSPENDED, IdentityStatus.DELETED)
        return IdentityVisibility.INTERNAL if hidden else identity.visibility

    @classmethod
    def change_visibility(
        cls, identity: PlantIdentity, visibility: IdentityVisibility, *, allow_indexing: bool, now: datetime
    ) -> IdentityChange:
        cls._require_kept(identity)
        changes: dict[str, Any] = {}
        details = SocialAuditDetails()
        if visibility != identity.visibility:
            shown = visibility != IdentityVisibility.INTERNAL
            unlisted = visibility == IdentityVisibility.UNLISTED
            changes = {
                "visibility": visibility,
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

    # ── Life ──────────────────────────────────────────────────────────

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
        cls, identity: PlantIdentity, status: IdentityStatus, reason: IdentityStatusReason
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
        """What a deleted profile leaves: its addresses, blocked, and nothing it said (§9.5)."""
        if identity.status == IdentityStatus.DELETED:
            raise IdentityInvalidTransitionError(identity.status, IdentityStatus.DELETED)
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
            deleted_at=now,
        )
        reason = IdentityStatusReason.PLANT_REMOVED if plant_removed else IdentityStatusReason.USER
        return IdentityChange(
            left, SocialAuditAction.IDENTITY_DELETED, SocialAuditDetails(from_status=identity.status, reason=reason)
        )

    @classmethod
    def deleted_by_person(cls, identity: PlantIdentity, *, now: datetime) -> IdentityChange:
        """A lead deletes. A blocked profile stays: deleting it and starting anew would undo the block."""
        if identity.status == IdentityStatus.SUSPENDED:
            raise IdentityInvalidTransitionError(identity.status, IdentityStatus.DELETED)
        return cls.tombstone(identity, now=now)

    # ── Archive of a garden ───────────────────────────────────────────

    @staticmethod
    def travels(row: Mapping[str, Any]) -> bool:
        """Whether a stored profile goes into, or comes out of, a garden archive (REQ-056 §8.3)."""
        return row.get("status") not in (IdentityStatus.DELETED, IdentityStatus.SUSPENDED)

    @classmethod
    def imported(cls, row: Mapping[str, Any], *, taken: Collection[str]) -> dict[str, Any]:
        """A profile from an archive: seen by its garden only, at an address that is free here.

        ``taken`` holds the wished addresses that this installation or an earlier row of the archive has.
        """
        kept = {name: value for name, value in row.items() if name not in _NOT_IMPORTED}
        slug = str(row.get("public_slug") or "")
        if slug in taken or not cls.is_usable_slug(slug):
            base = slug if cls.is_usable_slug(slug) else str(row.get("display_name") or "")
            slug = f"{cls._transliterated(base)[: SLUG_MAX_LENGTH - 7].strip('-') or 'plant'}-{secrets.token_hex(3)}"
        return {
            **kept,
            "public_slug": slug,
            "held_slugs": [slug],
            "slug_history": [],
            "slug_changed_at": [],
            "visibility": IdentityVisibility.INTERNAL.value,
            "allow_indexing": False,
            "publication_epoch": 0,
        }

    # ── Helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _require_kept(identity: PlantIdentity) -> None:
        if identity.status == IdentityStatus.DELETED:
            raise IdentityInvalidTransitionError(identity.status, identity.status)

    @staticmethod
    def _with(identity: PlantIdentity, changes: Mapping[str, Any]) -> PlantIdentity:
        """``identity`` with ``changes``, validated as a whole (``model_copy`` would not)."""
        fields = {name: getattr(identity, name) for name in PlantIdentity.model_fields}
        return PlantIdentity.model_validate({**fields, **changes})


#: What a profile from an archive never brings along, whatever the archive says.
_NOT_IMPORTED = frozenset({"unlisted_access_token", "published_at", "former_plant_instance_key", "deleted_at"})
