"""The profile a garden gives one of its plants, and the audit of its changes (REQ-055 §9, §22.2, §22.8; F-39)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.common.enums import (
    AttachmentCategory,
    DatePrecision,
    IdentityStatus,
    IdentityStatusReason,
    IdentityVisibility,
    LocationDisclosure,
    PersonalityPreset,
    ProfileBlockReason,
    ProfileReleaseReason,
    SlugEntryMode,
    SocialActorKind,
    SocialAuditAction,
    SocialConnectionScope,
    VisibilityRestriction,
)
from app.common.link_url import link_url_error
from app.common.text import hidden_character, shows_something
from app.common.types import PlantIdentityKey, PlantInstanceKey, SocialAuditEventKey, TenantKey, UserKey
from app.domain.models.event_policy import DEFAULT_POLICY, EventPolicy

SLUG_MIN_LENGTH = 3
SLUG_MAX_LENGTH = 40
#: PS-PI-010; no double hyphen on top of the shape the spec states.
SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"

#: BCP-47: a language, optionally followed by script, region or variant.
LANGUAGE_PATTERN = r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$"
LANGUAGE_MAX_LENGTH = 35
DISPLAY_NAME_MAX_LENGTH = 60

MAX_LINKS = 4


def _link(url: str) -> str:
    if (error := link_url_error(url)) is not None:
        raise ValueError(error)
    return url


def _nothing_hidden(line: str) -> str:
    if (hidden := hidden_character(line)) is not None:
        raise ValueError(f"This is text without control characters (U+{ord(hidden):04X}).")
    return line


def _name(line: str) -> str:
    if not shows_something(line):
        raise ValueError("This name has no visible character.")
    return _nothing_hidden(line)


def _lines(text: str) -> str:
    lines = text.replace("\r\n", "\n")
    for line in lines.split("\n"):
        _nothing_hidden(line)
    return lines


def _text(max_length: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)


_ONE_LINE = AfterValidator(_nothing_hidden)
DisplayName = Annotated[str, _text(DISPLAY_NAME_MAX_LENGTH), AfterValidator(_name)]
Bio = Annotated[str, _text(500), AfterValidator(_lines)]
AmbienceText = Annotated[str, _text(80), _ONE_LINE]
OriginText = Annotated[str, _text(120), _ONE_LINE]
LocationLabel = Annotated[str, _text(100), _ONE_LINE]
LanguageTag = Annotated[str, StringConstraints(pattern=LANGUAGE_PATTERN, max_length=LANGUAGE_MAX_LENGTH)]
HttpsUrl = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500), AfterValidator(_link)]


class IdentityLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: Annotated[str, _text(60), AfterValidator(_name)] = Field(
        description="What the link is called on the profile."
    )
    url: HttpsUrl = Field(description="An `https` address.")


#: The names a garden gave its species and cultivar, by their field in the public profile.
OWN_NAME_FIELDS = ("scientific_name", "common_name", "cultivar")
#: The fields that name a photo of the plant.
PHOTO_FIELDS = ("avatar_attachment_id", "header_attachment_id")
#: Where such a photo comes from: the plant's gallery or its diary (§9.2).
PHOTO_CATEGORIES = (AttachmentCategory.PLANT, AttachmentCategory.DIARY)


class SlugHistoryEntry(BaseModel):
    """An address a profile had before. It stays taken until ``valid_until``."""

    slug: str = Field(max_length=SLUG_MAX_LENGTH)
    mode: SlugEntryMode
    valid_until: datetime


class PlantIdentity(BaseModel):
    """One profile. With ``status = deleted`` a tombstone: it keeps its addresses taken (§9.5).

    A tombstone with ``status_reason = operator`` is also the platform's block of its plant, until the block is lifted
    or the plant is deleted. It outlives its addresses; only then ``public_slug`` is ``None``.
    """

    model_config = ConfigDict(populate_by_name=True)

    key: PlantIdentityKey | None = Field(default=None, alias="_key")
    tenant_key: TenantKey = Field(min_length=1)
    #: ``None`` on a tombstone, so that the plant can have a new profile.
    plant_instance_key: PlantInstanceKey | None = None
    former_plant_instance_key: PlantInstanceKey | None = None

    public_slug: str | None = Field(
        default=None, min_length=SLUG_MIN_LENGTH, max_length=SLUG_MAX_LENGTH, pattern=SLUG_PATTERN
    )
    slug_history: list[SlugHistoryEntry] = Field(default_factory=list)
    #: Derived: every address above. A unique index over the entries decides whether an address is free (PS-PI-010).
    held_slugs: list[str] = Field(default_factory=list)
    #: The changes of address of the last 30 days (PS-PI-011).
    slug_changed_at: list[datetime] = Field(default_factory=list)

    display_name: DisplayName | None = None
    bio: Bio | None = None
    ambience_text: AmbienceText | None = None
    origin_text: OriginText | None = None
    since_date: date | None = None
    since_precision: DatePrecision = DatePrecision.MONTH
    show_cultivar: bool = True
    age_display: bool = True
    show_lifespan: bool = True
    location_disclosure: LocationDisclosure = LocationDisclosure.NONE
    location_label: LocationLabel | None = None
    #: Each a photo of this plant when it was chosen (PS-SEC-008); whether it still is, is asked at every view.
    avatar_attachment_id: str | None = None
    header_attachment_id: str | None = None
    links: list[IdentityLink] = Field(default_factory=list, max_length=MAX_LINKS)
    language: LanguageTag = "de"
    #: The tone of what the plant tells. Of effect with the templates of its posts (R-25).
    personality_preset: PersonalityPreset = PersonalityPreset.FRIENDLY

    #: The level a person chose. What applies is ``PlantIdentityEngine.effective_visibility``.
    visibility: IdentityVisibility = IdentityVisibility.INTERNAL
    #: The period of the operator's switch in which that was (``PublicProfileSwitch``). A level from another period does
    #: not apply until somebody chooses it again.
    level_chosen_in: str | None = None
    #: Digests of the names the garden itself gave its species and cultivar that somebody has answered for
    #: (PS-SOC-072). A name that is not among them and has a hint is left out of the public page.
    checked_names: list[str] = Field(default_factory=list)
    #: The fields whose text named somebody who has left (``DepartingNameService``): each needs a confirmation.
    #: Names of species and cultivar too, and ``links`` for the label of any link.
    held_texts: list[str] = Field(default_factory=list)
    allow_indexing: bool = False
    unlisted_access_token: str | None = None
    publication_epoch: int = Field(default=0, ge=0)
    og_preview_enabled: bool = False
    show_year_review: bool = False
    show_before_after: bool = False

    status: IdentityStatus = IdentityStatus.ACTIVE
    status_reason: IdentityStatusReason | None = None
    #: While the platform blocks the profile: where lifting the block returns to.
    status_before_block: IdentityStatus | None = None

    #: What the profile tells by itself. ``None`` until somebody changes it: then the default applies (F-44).
    policy: EventPolicy | None = None
    #: Counts the changes of ``policy``, so that nobody writes over rules they have not seen.
    policy_revision: int = Field(default=0, ge=0)

    created_by: UserKey | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    published_at: datetime | None = None
    deleted_at: datetime | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        addresses = [self.public_slug, *(entry.slug for entry in self.slug_history)]
        self.held_slugs = [slug for slug in dict.fromkeys(addresses) if slug is not None]
        if self.status == IdentityStatus.DELETED:
            if self.plant_instance_key is not None or self.deleted_at is None:
                raise ValueError("A deleted profile names no plant and says when it was deleted.")
        elif self.plant_instance_key is None or self.display_name is None or self.public_slug is None:
            raise ValueError("A profile belongs to a plant and has a name and an address.")
        return self

    @property
    def event_policy(self) -> EventPolicy:
        return self.policy or DEFAULT_POLICY

    @property
    def address(self) -> str:
        """``public_slug`` of a profile that is not deleted: it always has one."""
        if self.public_slug is None:
            raise ValueError("The addresses of this deleted profile are free again.")
        return self.public_slug


class SocialActor(BaseModel):
    kind: SocialActorKind
    user_key: UserKey | None = None


class SocialAuditSubject(BaseModel):
    type: str = Field(max_length=50)
    key: str = Field(max_length=254)


class SocialAuditDetails(BaseModel):
    """What changed: names of fields and values of closed lists. There is no field for a text (PS-SOC-080)."""

    model_config = ConfigDict(extra="forbid")

    fields: list[str] | None = None
    from_status: IdentityStatus | None = None
    to_status: IdentityStatus | None = None
    reason: IdentityStatusReason | None = None
    from_visibility: IdentityVisibility | None = None
    to_visibility: IdentityVisibility | None = None
    old_slug_mode: SlugEntryMode | None = None
    operator_reason: ProfileBlockReason | ProfileReleaseReason | None = None
    connection_scope: SocialConnectionScope | None = None


class SocialAuditEvent(BaseModel):
    """One row of ``social_audit_events``; written once, never changed except by an account erasure."""

    model_config = ConfigDict(populate_by_name=True)

    key: SocialAuditEventKey | None = Field(default=None, alias="_key")
    tenant_key: TenantKey = Field(min_length=1)
    occurred_at: datetime
    actor: SocialActor
    action: SocialAuditAction
    subject: SocialAuditSubject
    details: SocialAuditDetails = Field(default_factory=SocialAuditDetails)
    request_id: str | None = Field(default=None, max_length=64)


@dataclass(frozen=True)
class ProfileViews:
    """How often the public page was looked at (PS-UX-016): looks, not people. Only for those who manage the profile.

    Not a field of :class:`PlantIdentity`: what is made from that model cannot tell the number.
    """

    #: Days older than the operator's limit, as one sum (NFR-011 R-66).
    before: int = 0
    #: By day in UTC.
    days: Mapping[date, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return self.before + sum(self.days.values())


@dataclass(frozen=True)
class IdentityChange:
    """The next state of a profile and what the audit says about it. ``details`` ``None``: nothing changed."""

    identity: PlantIdentity
    action: SocialAuditAction
    details: SocialAuditDetails | None


@dataclass(frozen=True)
class IdentityRow:
    """A stored profile with what decides whether its plant is of a regulated species."""

    identity: PlantIdentity
    scientific_name: str | None
    #: Its common names and synonyms.
    other_names: tuple[str, ...] = ()
    plant_removed: bool = False


@dataclass(frozen=True)
class IdentityView:
    """A profile as its garden sees it: the level chosen, and the one that applies."""

    identity: PlantIdentity
    effective_visibility: IdentityVisibility
    restriction: VisibilityRestriction | None
