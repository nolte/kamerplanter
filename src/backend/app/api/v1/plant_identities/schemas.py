from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic.config import JsonDict

from app.api.v1.auth.schemas import CredentialStepUp
from app.common.enums import (
    DatePrecision,
    EventMode,
    IdentityStatus,
    IdentityStatusReason,
    IdentityVisibility,
    LocationDisclosure,
    OldSlugMode,
    PersonalityPreset,
    PlantEventType,
    PreviewHiddenReason,
    SlugEntryMode,
    TextHint,
    VisibilityRestriction,
)
from app.domain.engines.public_projection_engine import AVATAR_SIZE, EVENT_THUMBNAIL_SIZE, HEADER_SIZE
from app.domain.engines.public_text_rules_engine import TextFinding
from app.domain.models.event_policy import DEFAULT_MODES, DEFAULT_POLICY
from app.domain.models.plant_event import disclosable_fields
from app.domain.models.plant_identity import (
    MAX_LINKS,
    AmbienceText,
    Bio,
    DisplayName,
    IdentityLink,
    IdentityView,
    LanguageTag,
    LocationLabel,
    OriginText,
    PlantIdentity,
    ProfileViews,
)
from app.domain.models.public_projection import (
    EventPreviewList,
    PhotoComparison,
    ProfilePreview,
    ProfileStart,
    PublicComparedPhoto,
    PublicEvent,
    PublicProfile,
    PublicYearReview,
    YearReview,
)

_ADDRESS = "3 to 40 characters: lower-case letters, digits and single hyphens. Unique across the installation."

#: Fields that always have a value: ``null`` is refused, leaving them out keeps or defaults them.
_NEVER_NULL = (
    "display_name",
    "since_precision",
    "show_cultivar",
    "age_display",
    "show_lifespan",
    "location_disclosure",
    "links",
    "language",
    "personality_preset",
    "og_preview_enabled",
    "show_year_review",
    "show_before_after",
)

_CONFIRM_HINTS = (
    "Keep these texts although they may say too much: field, hint and digest of every entry in `details` "
    "of the 409 `identity.text_hints`. A hint that is not among them, or about a text that changed meanwhile, is "
    "asked about again. Only of effect while people outside the garden may see the profile, or are about to."
)


#: One budget for every route that can answer with a hint, or sets the text it is about.
IDENTITY_CHANGES = "identity-changes"


class ConfirmedHint(BaseModel):
    """One entry of a 409 `identity.text_hints`, as it was answered."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"field": "bio", "hint": "person_name", "digest": "9f86d081884c7d65"}]},
    )

    field: str = Field(max_length=50)
    hint: TextHint
    digest: str = Field(max_length=64, description="Stands for exactly the text that was asked about.")


class IdentityFields(BaseModel):
    """The fields of a profile. Only those sent are written; `null` empties a field that can be empty."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"display_name": "Mona", "bio": "Fensterblatt mit Charakter."}]},
    )

    display_name: DisplayName | None = Field(
        default=None, description="Never `null`. When creating: the plant's name, else the common name of its species."
    )
    bio: Bio | None = Field(default=None, description="Plain text.")
    ambience_text: AmbienceText | None = Field(default=None, description='Where it stands, e.g. "Ostfenster, hell".')
    origin_text: OriginText | None = Field(default=None, description='Where it comes from, e.g. "a cutting".')
    since_date: date | None = Field(default=None, description="When creating: the day the plant was planted.")
    since_precision: DatePrecision | None = Field(default=None, description="Never `null`. `month` when creating.")
    show_cultivar: bool | None = Field(default=None, description="Never `null`. `true` when creating.")
    age_display: bool | None = Field(default=None, description="Never `null`. `true` when creating.")
    show_lifespan: bool | None = Field(default=None, description="Never `null`. `true` when creating.")
    location_disclosure: LocationDisclosure | None = Field(
        default=None, description="How closely the profile says where the plant lives. Never `null`; `none` at first."
    )
    location_label: LocationLabel | None = Field(default=None, description="The place as the profile names it.")
    avatar_attachment_id: str | None = Field(
        default=None,
        max_length=254,
        description="The profile photo: a photo from the plant's gallery or its diary. When creating: the cover photo.",
    )
    header_attachment_id: str | None = Field(
        default=None, max_length=254, description="The title image: a photo from the plant's gallery or its diary."
    )
    links: list[IdentityLink] | None = Field(
        default=None, max_length=MAX_LINKS, description="Never `null`; `[]` empties it."
    )
    language: LanguageTag | None = Field(
        default=None, description="BCP 47. Never `null`. When creating: the language of the account."
    )
    personality_preset: PersonalityPreset | None = Field(
        default=None,
        description="How the plant talks in what it tells: as itself (`friendly`) or matter-of-fact (`minimalist`). "
        "Never `null`. `friendly` when creating. Posts use it once there are templates for them.",
    )
    og_preview_enabled: bool | None = Field(default=None, description="Never `null`. `false` when creating.")
    show_year_review: bool | None = Field(default=None, description="Never `null`. `false` when creating.")
    show_before_after: bool | None = Field(default=None, description="Never `null`. `false` when creating.")

    @field_validator(*_NEVER_NULL)
    @classmethod
    def _always_has_a_value(cls, value: Any) -> Any:
        """Runs only for a field that was sent."""
        if value is None:
            raise ValueError("cannot be null; leave it out to keep it")
        return value

    def sent(self) -> dict[str, Any]:
        """The fields of the request and nothing else, an explicit ``null`` included."""
        return {name: getattr(self, name) for name in self.model_fields_set}


class IdentityUpdate(IdentityFields):
    confirm_hints: list[ConfirmedHint] = Field(default_factory=list, max_length=100, description=_CONFIRM_HINTS)

    def sent(self) -> dict[str, Any]:
        """Without the confirmation: it is no field of the profile."""
        return {name: value for name, value in super().sent().items() if name != "confirm_hints"}


class IdentityCreate(IdentityFields):
    """Everything is optional. The profile starts active and is seen by its garden only."""

    public_slug: str | None = Field(
        default=None, max_length=100, description=f"{_ADDRESS} Left out: a free one is made from the names."
    )

    @field_validator("public_slug")
    @classmethod
    def _slug_is_text(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("cannot be null; leave it out to get a proposed address")
        return value


class IdentitySlugChange(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"public_slug": "monstera-mona"}]})

    public_slug: str = Field(max_length=100, description=_ADDRESS)
    old_slug_mode: OldSlugMode = Field(
        default=OldSlugMode.REDIRECT,
        description="`redirect`: the old address leads to the new one for a year. `invalidate`: it stops working "
        "at once and stays blocked for 90 days.",
    )


class IdentityVisibilityChange(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"visibility": "internal"}]})

    visibility: IdentityVisibility
    allow_indexing: bool = Field(default=False, description="Whether search engines may list it; only with `public`.")
    confirm_hints: list[ConfirmedHint] = Field(default_factory=list, max_length=100, description=_CONFIRM_HINTS)


class EventRuleBody(BaseModel):
    """What the profile tells by itself of one kind of event."""

    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"mode": "auto", "disclose": ["leaf_length_cm"]}]}
    )

    mode: EventMode = Field(
        description="`auto`: it appears on the profile. `review` and `none`: not until somebody releases that event; "
        "the two differ once an account is linked. Once a week is not offered yet."
    )
    disclose: list[Annotated[str, StringConstraints(max_length=50)]] = Field(
        default_factory=list,
        max_length=20,
        description="Details shown with every event of this kind that appears; see `disclosable`.",
    )


class EventPolicyUpdate(BaseModel):
    """The whole policy: a kind of event that is left out gets `none`."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "rules": {"new_leaf": {"mode": "auto", "disclose": ["leaf_length_cm"]}},
                    "show_own_actions_immediately": True,
                    "base_revision": 3,
                }
            ]
        },
    )

    base_revision: int = Field(ge=0, description="The `revision` of the rules this change was made on.")
    rules: dict[str, EventRuleBody] = Field(max_length=100, description="By `event_type`.")
    show_own_actions_immediately: bool = Field(
        default=True,
        description="Whether a photo or milestone appears at once on a shared profile when a signed-in person records "
        "their own, whatever the mode of its kind says.",
    )


class EventPolicyReset(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"base_revision": 3}]})

    base_revision: int = Field(ge=0, description="The `revision` of the rules that were shown.")


class EventPolicyResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "rules": {"new_leaf": {"mode": "auto", "disclose": ["leaf_length_cm"]}},
                    "show_own_actions_immediately": True,
                    "revision": 3,
                    "is_default": False,
                    "defaults": {"new_leaf": "review"},
                    "disclosable": {"new_leaf": ["caption", "leaf_count", "leaf_length_cm", "title"]},
                }
            ]
        }
    )

    rules: dict[PlantEventType, EventRuleBody] = Field(description="One for every kind of event.")
    show_own_actions_immediately: bool
    revision: int = Field(description="Counts the changes; send it back as `base_revision`.")
    is_default: bool = Field(description="Whether these are the default rules.")
    defaults: dict[PlantEventType, EventMode] = Field(description="What a reset sets; it releases no detail.")
    disclosable: dict[PlantEventType, list[str]] = Field(description="The details each kind of event can release.")


_PREVIEW_ITEM: JsonDict = {
    "event": {
        "id": "5f0c2e8a1d4b4c559a392b8e",
        "event_type": "new_leaf",
        "occurred_on": "2026-05-04",
        "is_automatic": False,
        "text": "🍃 Ein neues Blatt.",
        "title": None,
        "caption": None,
        "details": {"leaf_length_cm": 24.0},
        "photos": [],
    },
    "event_key": "01JTD3M8Q4V7X2B9K6N5R0HZWE",
    "member_photo_urls": [],
}


class EventPreviewItem(BaseModel):
    """An event as the public sees it, and beside it what only the garden gets."""

    model_config = ConfigDict(json_schema_extra={"examples": [_PREVIEW_ITEM]})

    event: PublicEvent
    event_key: str = Field(description="`key` of the event in the timeline.")
    member_photo_urls: list[str] = Field(
        description="The photos for the garden, at most 512 pixels, in the order of `event.photos`; with sign-in."
    )


class EventPreviewResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"is_preview": True, "visibility": "unlisted", "items": [_PREVIEW_ITEM], "next_cursor": None}]
        }
    )

    is_preview: Literal[True] = True
    visibility: IdentityVisibility = Field(description="The level asked about, not the one the profile has.")
    items: list[EventPreviewItem]
    next_cursor: str | None = Field(description="Pass it as `cursor` for the next page; `null` on the last one.")


class ViewsOfDay(BaseModel):
    day: date = Field(description="In UTC.", examples=["2026-10-04"])
    count: int = Field(examples=[4])


class IdentityViewsResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"total": 128, "days": [{"day": "2026-10-04", "count": 4}]}]}
    )

    total: int = Field(description="Since the profile exists.")
    days: list[ViewsOfDay] = Field(
        description="The days with a look, oldest first; older ones are only in `total` (30 days, or fewer when the "
        "operator keeps them shorter)."
    )


class YearReviewResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "year": 2026,
                    "is_running": False,
                    "public_year": 2026,
                    "review": {"year": 2026, "watering_count": 42, "new_leaf_count": 5, "photo_count": 12},
                }
            ]
        }
    )

    year: int
    is_running: bool = Field(description="Whether the numbers can still grow.")
    public_year: int = Field(description="The year the public page tells of: the last whole one.")
    review: PublicYearReview | None = Field(description="`null`: there is no card for this year.")


class MemberComparedPhoto(BaseModel):
    occurred_on: str = Field(examples=["2025-02-01"])
    alt_text: str = Field(examples=["Foto von Mona, Fensterblatt"])
    member_photo_url: str = Field(
        description="The photo for the garden, at most 512 pixels; with sign-in.",
        examples=["/api/v1/t/mein-garten/attachments/01J8Z4/thumbnails/512"],
    )


_PHOTO_PAIR_EXAMPLE: JsonDict = {
    "before": {
        "occurred_on": "2025-02-01",
        "alt_text": "Foto von Mona, Fensterblatt",
        "member_photo_url": "/api/v1/t/mein-garten/attachments/01J8Z4/thumbnails/512",
    },
    "after": {
        "occurred_on": "2026-03-01",
        "alt_text": "Foto von Mona, Fensterblatt",
        "member_photo_url": "/api/v1/t/mein-garten/attachments/01K2A7/thumbnails/512",
    },
}


class MemberPhotoPair(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [_PHOTO_PAIR_EXAMPLE]})

    before: MemberComparedPhoto
    after: MemberComparedPhoto


class BeforeAfterResponse(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"pair": _PHOTO_PAIR_EXAMPLE}]})

    pair: MemberPhotoPair | None


class IdentityStatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"status": "archived"}]})

    status: Literal[IdentityStatus.ACTIVE, IdentityStatus.PAUSED, IdentityStatus.ARCHIVED]


class IdentityDelete(CredentialStepUp):
    """The address of the profile, typed, and the requester's step-up (``plant_identity_deletion``).

    In light mode the step-up is not asked for.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"confirm_slug": "mona-monstera", "current_password": "<your own current password>"}]
        },
    )

    confirm_slug: str = Field(max_length=100, description="The current address of the profile.")


class IdentityStartResponse(BaseModel):
    """What the empty tab of a plant without a profile says (PS-UX-002)."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "display_name": "Mona",
                    "since": "2024-03-14",
                    "photo_count": 3,
                    "watering_count": 12,
                    "visibility_restriction": None,
                }
            ]
        }
    )

    display_name: str = Field(description="The name a new profile gets unless another is sent.")
    since: date = Field(description="The day the plant was planted.")
    photo_count: int | None = Field(description="Photos the garden has of the plant. `null`: could not be counted now.")
    watering_count: int | None = Field(description="How often it was watered. `null`: could not be counted now.")
    visibility_restriction: VisibilityRestriction | None = Field(
        description="Why the profile could not be seen outside its garden. `operator_blocked`: a deleted profile of "
        "this plant was blocked, and a new one starts blocked. `null`: nothing stands in the way."
    )


class IdentityNudgeResponse(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"is_due": True}]})

    is_due: bool = Field(
        description="The plant is in the garden and has a photo or was watered, it has no profile, and the caller has "
        "not dismissed the hint for it."
    )


class SlugSuggestionsResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"suggestions": ["mona-monstera", "mona-monstera-2", "mona-monstera-3"]}]}
    )

    suggestions: list[str] = Field(description="Three addresses that are free now, best first.")


class IdentityPreviewResponse(BaseModel):
    """What the public page would show. For the garden only; no public answer has this form."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "is_preview": True,
                    "visibility": "unlisted",
                    "hidden_because": None,
                    "profile": {
                        "display_name": "Mona",
                        "scientific_name": "Monstera deliciosa",
                        "common_name": "Fensterblatt",
                        "cultivar": None,
                        "bio": "Fensterblatt mit Charakter.",
                        "ambience_text": "Ostfenster, hell",
                        "origin_text": None,
                        "since": "2023-04",
                        "location_label": None,
                        "links": [],
                        "avatar_url": "/api/v1/public/media/Zk3sQmJ1bWVkLW5vdC1hLXJlYWwtYWRkcmVzcw",
                        "header_url": None,
                        "lifespan": None,
                    },
                    "member_avatar_url": "/api/v1/t/mein-garten/attachments/01J8Z4/thumbnails/512",
                    "member_header_url": None,
                    "photo_alt_text": "Foto von Mona, Fensterblatt",
                    "withheld_names": [],
                }
            ]
        }
    )

    is_preview: Literal[True] = True
    visibility: IdentityVisibility = Field(description="The level asked about, not the one the profile has.")
    hidden_because: PreviewHiddenReason | None = Field(description="Why the public page would show nothing.")
    profile: PublicProfile | None = Field(description="`null` exactly when `hidden_because` is set.")
    member_avatar_url: str | None = Field(
        description="The profile photo for the garden, with sign-in; never part of a public answer."
    )
    member_header_url: str | None = Field(description="The title image for the garden; like `member_avatar_url`.")
    photo_alt_text: str | None = Field(
        description="What a photo from the gallery is described with on the public page; `null` like `profile`."
    )
    withheld_names: list[str] = Field(
        description="Public fields that stay empty, because a name the garden gave holds a hint nobody confirmed."
    )


class ShareLinkResponse(BaseModel):
    """The address to pass on."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"url": "https://plants.example/p/mona-monstera", "og_preview_enabled": False}]}
    )

    url: str | None = Field(description="With the secret part for `unlisted`; `null` while only the garden sees it.")
    og_preview_enabled: bool = Field(description="Whether messengers may show name and picture in a link preview.")


class SlugHistoryResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"slug": "mona", "mode": "redirect", "valid_until": "2027-12-31T09:30:00+00:00"}]
        }
    )

    slug: str
    mode: SlugEntryMode = Field(description="`redirect`: leads to the current address. `blocked`: leads nowhere.")
    valid_until: datetime = Field(description="After this the address is free for anybody.")


class IdentityResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "key": "48213",
                    "plant_instance_key": "47110",
                    "public_slug": "mona-monstera",
                    "slug_history": [],
                    "display_name": "Mona",
                    "bio": "Fensterblatt mit Charakter.",
                    "ambience_text": "Ostfenster, hell",
                    "origin_text": None,
                    "since_date": "2023-04-01",
                    "since_precision": "month",
                    "show_cultivar": True,
                    "age_display": True,
                    "show_lifespan": True,
                    "location_disclosure": "none",
                    "location_label": None,
                    "avatar_attachment_id": "01J8Z4",
                    "header_attachment_id": None,
                    "links": [],
                    "language": "de",
                    "personality_preset": "friendly",
                    "og_preview_enabled": False,
                    "show_year_review": False,
                    "show_before_after": False,
                    "visibility": "internal",
                    "effective_visibility": "internal",
                    "visibility_restriction": "public_profiles_disabled",
                    "allow_indexing": False,
                    "status": "active",
                    "status_reason": None,
                    "created_at": "2026-12-31T09:30:00+00:00",
                    "updated_at": "2026-12-31T09:30:00+00:00",
                    "published_at": None,
                }
            ]
        }
    )

    key: str
    plant_instance_key: str
    public_slug: str
    slug_history: list[SlugHistoryResponse]
    display_name: str
    bio: str | None
    ambience_text: str | None
    origin_text: str | None
    since_date: date | None
    since_precision: DatePrecision
    show_cultivar: bool
    age_display: bool
    show_lifespan: bool
    location_disclosure: LocationDisclosure
    location_label: str | None
    avatar_attachment_id: str | None = Field(description="The attachment that is the profile photo.")
    header_attachment_id: str | None = Field(description="The attachment that is the title image.")
    links: list[IdentityLink]
    language: str
    personality_preset: PersonalityPreset
    og_preview_enabled: bool
    show_year_review: bool
    show_before_after: bool
    visibility: IdentityVisibility = Field(description="The level that was chosen.")
    effective_visibility: IdentityVisibility = Field(
        description="The level that applies. `internal` whenever `visibility_restriction` is set."
    )
    visibility_restriction: VisibilityRestriction | None = Field(
        description="Why the profile cannot be seen outside its garden: a cannabis plant, no page that "
        "shows profiles, or a level chosen before such pages were last turned on. `null`: nothing stands in the way."
    )
    allow_indexing: bool
    status: IdentityStatus
    status_reason: IdentityStatusReason | None
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None


def confirmed_findings(confirmed: list[ConfirmedHint]) -> list[TextFinding]:
    return [TextFinding(entry.field, entry.hint, entry.digest) for entry in confirmed]


def policy_to_response(identity: PlantIdentity) -> EventPolicyResponse:
    policy = identity.event_policy
    return EventPolicyResponse(
        rules={kind: EventRuleBody(mode=rule.mode, disclose=rule.disclose) for kind, rule in policy.rules.items()},
        show_own_actions_immediately=policy.show_own_actions_immediately,
        revision=identity.policy_revision,
        is_default=policy == DEFAULT_POLICY,
        defaults=dict(DEFAULT_MODES),
        disclosable={kind: sorted(disclosable_fields(kind)) for kind in PlantEventType},
    )


def event_preview_to_response(
    preview: EventPreviewList, visibility: IdentityVisibility, tenant_slug: str
) -> EventPreviewResponse:
    return EventPreviewResponse(
        visibility=visibility,
        items=[
            EventPreviewItem(
                event=item.event,
                event_key=item.event_key,
                member_photo_urls=[
                    f"/api/v1/t/{tenant_slug}/attachments/{key}/thumbnails/{EVENT_THUMBNAIL_SIZE}"
                    for key in item.attachment_ids
                ],
            )
            for item in preview.items
        ],
        next_cursor=preview.next_cursor,
    )


def identity_to_response(view: IdentityView) -> IdentityResponse:
    """Never the secret part of the link to an unlisted profile, nor who created it (REQ-055 §9.2)."""
    return IdentityResponse.model_validate(
        {
            **view.identity.model_dump(include=set(IdentityResponse.model_fields)),
            "effective_visibility": view.effective_visibility,
            "visibility_restriction": view.restriction,
        }
    )


def start_to_response(start: ProfileStart, known: Mapping[PlantEventType, int] | None) -> IdentityStartResponse:
    """``known`` is ``None`` when counting took too long: the tab works without the numbers."""
    return IdentityStartResponse(
        display_name=start.display_name,
        since=start.since,
        photo_count=None if known is None else known.get(PlantEventType.PHOTO_ADDED, 0),
        watering_count=None if known is None else known.get(PlantEventType.WATERED, 0),
        visibility_restriction=start.restriction,
    )


def preview_to_response(preview: ProfilePreview, tenant_slug: str) -> IdentityPreviewResponse:
    def for_members(attachment_id: str | None, size: int) -> str | None:
        return attachment_id and f"/api/v1/t/{tenant_slug}/attachments/{attachment_id}/thumbnails/{size}"

    return IdentityPreviewResponse(
        visibility=preview.visibility,
        hidden_because=preview.hidden_because,
        profile=preview.profile,
        member_avatar_url=for_members(preview.avatar_attachment_id, AVATAR_SIZE),
        member_header_url=for_members(preview.header_attachment_id, HEADER_SIZE),
        photo_alt_text=preview.photo_alt_text,
        withheld_names=list(preview.withheld_names),
    )


def views_to_response(views: ProfileViews) -> IdentityViewsResponse:
    return IdentityViewsResponse(
        total=views.total, days=[ViewsOfDay(day=day, count=count) for day, count in sorted(views.days.items())]
    )


def year_review_to_response(found: YearReview) -> YearReviewResponse:
    return YearReviewResponse(
        year=found.year, is_running=found.is_running, public_year=found.public_year, review=found.review
    )


def before_after_to_response(compared: PhotoComparison | None, tenant_slug: str) -> BeforeAfterResponse:
    def for_members(photo: PublicComparedPhoto, attachment_id: str) -> MemberComparedPhoto:
        return MemberComparedPhoto(
            occurred_on=photo.occurred_on,
            alt_text=photo.alt_text,
            member_photo_url=f"/api/v1/t/{tenant_slug}/attachments/{attachment_id}/thumbnails/{EVENT_THUMBNAIL_SIZE}",
        )

    if compared is None:
        return BeforeAfterResponse(pair=None)
    return BeforeAfterResponse(
        pair=MemberPhotoPair(
            before=for_members(compared.pair.before, compared.before_attachment_id),
            after=for_members(compared.pair.after, compared.after_attachment_id),
        )
    )
