"""What people outside the garden may see of a plant profile and its events (REQ-055 §23.6, F-40).

Only ``PublicProjectionEngine`` builds these models. A field that is not here cannot leave the garden.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.common.enums import (
    HarvestType,
    IdentityVisibility,
    MilestoneKind,
    PlantEventType,
    PreviewHiddenReason,
    PropagationMethod,
    PropagationRole,
    TerminationType,
    VisibilityRestriction,
)
from app.domain.models.plant_identity import PlantIdentity


@dataclass(frozen=True)
class ProjectionSource:
    """A profile with what other records say about its plant. The caller resolves them for the garden."""

    identity: PlantIdentity
    #: The level that applies (``PlantIdentityEngine.effective_visibility``), never the one that was chosen.
    visibility: IdentityVisibility
    #: The installation shows no profile of this species (PS-PRI-040).
    is_regulated: bool
    scientific_name: str | None = None
    common_name: str | None = None
    cultivar_name: str | None = None
    removed_on: date | None = None
    #: Which of the pictures the profile names are photos of its plant that can be shown (PS-SEC-008). One that is not
    #: in here is not shown, whatever the profile says.
    photos: frozenset[str] = frozenset()


@dataclass(frozen=True)
class EventTexts:
    """Texts of an event's source that can be released. The body of a diary entry has no place here."""

    title: str | None = None
    caption: str | None = None


class _Public(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PublicLink(_Public):
    label: str
    url: str


class PublicLifespan(_Public):
    """Both as exact as the profile says since when the plant is there."""

    since: str | None
    until: str


class PublicProfile(_Public):
    display_name: str
    scientific_name: str | None
    common_name: str | None
    cultivar: str | None
    bio: str | None
    ambience_text: str | None
    origin_text: str | None
    since: str | None = Field(description="`2024`, `2024-03` or `2024-03-14`, as exact as the garden chose.")
    location_label: str | None = Field(description="The place in the garden's own words; `null` unless it shows one.")
    links: list[PublicLink]
    avatar_url: str | None = Field(
        description="Path of the profile photo, at most 512 pixels. It works as long as the profile shows this photo."
    )
    header_url: str | None = Field(description="Path of the title image, at most 1280 pixels; like `avatar_url`.")
    lifespan: PublicLifespan | None = Field(description="Only of an archived profile whose plant left the garden.")


class PublicEventDetails(_Public):
    """Every payload field that can be released, whatever its event type.

    ``FIELD_CLASSES`` decides which of them an event shows; a test holds the two together.
    """

    to_phase_label: str | None = None
    label: str | None = None
    care_category: str | None = None
    height_cm: float | None = None
    leaf_count: float | None = None
    leaf_length_cm: float | None = None
    stem_diameter_mm: float | None = None
    count: float | None = None
    milestone_kind: MilestoneKind | None = None
    pest_name: str | None = None
    harvest_type: HarvestType | None = None
    quantity: float | None = None
    unit: str | None = None
    method: PropagationMethod | None = None
    role: PropagationRole | None = None
    termination_type: TerminationType | None = None


class PublicEventPhoto(_Public):
    url: str = Field(
        description="Path of the photo, at most 1280 pixels. It works as long as the profile shows the event."
    )
    thumbnail_url: str = Field(description="The same photo, at most 512 pixels.")
    alt_text: str = Field(description="From a template, never from the caption.")


class PublicEvent(_Public):
    id: str = Field(description="Tells the events of a profile apart; stands for nothing inside the garden.")
    event_type: PlantEventType
    occurred_on: str = Field(
        description="The day in the garden's time zone. Of `planted`, `removed` and the beginning of a propagated "
        "plant only as exact as the profile says since when the plant is there: `2024`, `2024-03` or `2024-03-14`."
    )
    is_automatic: bool
    text: str
    title: str | None
    caption: str | None
    details: PublicEventDetails | None
    photos: list[PublicEventPhoto]


class PublicYearReview(_Public):
    """A year of the plant in numbers, and nothing finer: no day, no place, nobody (PS-UX-017)."""

    year: int
    watering_count: int = Field(description="How often it was watered.")
    new_leaf_count: int = Field(description="How many new leaves were recorded.")
    photo_count: int = Field(description="How many photos came into its gallery.")


class PublicComparedPhoto(PublicEventPhoto):
    """A photo of an event the profile shows, with the day it shows for it."""

    occurred_on: str


class PublicBeforeAfter(_Public):
    """The oldest and the newest photo the events of the profile show (PS-UX-018)."""

    before: PublicComparedPhoto
    after: PublicComparedPhoto


#: ``<shown day>.<id>``: the last event of a page. It holds what the page shows anyway, never the time of the event.
PUBLIC_EVENT_CURSOR_PATTERN = r"^\d{4}(-\d{2}){0,2}\.[0-9a-f]{24}$"


@dataclass(frozen=True)
class PublicEventList:
    """One page of events, newest shown day first. Days that are shown rounded come after the exact ones in them."""

    items: list[PublicEvent]
    next_cursor: str | None


@dataclass(frozen=True)
class EventPreview:
    """An event as the public page would show it, beside what only the garden may know of it."""

    event: PublicEvent
    event_key: str
    attachment_ids: list[str]


@dataclass(frozen=True)
class EventPreviewList:
    items: list[EventPreview]
    next_cursor: str | None


@dataclass(frozen=True)
class OpenProfile:
    """A profile somebody who is not signed in may see, with everything its events are made from."""

    source: ProjectionSource
    page: PublicPage


@dataclass(frozen=True)
class PublicPage:
    """What an address shows to somebody who is not signed in."""

    profile: PublicProfile
    #: The current address, without a secret part.
    slug: str
    #: The secret part, when the profile is shown only to those who have it.
    token: str | None
    #: The address that was asked for is an earlier one: this is where it leads.
    has_moved: bool
    language: str
    is_indexable: bool
    #: Whether a link preview may say anything about the plant (PS-UX-019).
    shows_link_preview: bool
    publication_epoch: int

    @property
    def address(self) -> str:
        return f"{self.slug}~{self.token}" if self.token else self.slug


@dataclass(frozen=True)
class YearMoments:
    """What happened to a plant around a year, by kind, and the time zone that decides the day."""

    timezone: str
    moments: list[tuple[PlantEventType, datetime]]


@dataclass(frozen=True)
class YearReview:
    """A year as the garden reads it. ``review`` is ``None`` when there is no card for it."""

    year: int
    is_running: bool
    #: The year the public page tells of, when it tells of one.
    public_year: int
    review: PublicYearReview | None


@dataclass(frozen=True)
class PhotoComparison:
    """The pair as the public page shows it, and beside it which photos these are, for the garden."""

    pair: PublicBeforeAfter
    before_attachment_id: str
    after_attachment_id: str


@dataclass(frozen=True)
class ProfileExtras:
    """What the garden has switched on for its public page (PS-UX-017, PS-UX-018)."""

    year_review: PublicYearReview | None = None
    before_after: PublicBeforeAfter | None = None


@dataclass(frozen=True)
class ShownProfile:
    """The whole answer at a public address."""

    page: PublicPage
    extras: ProfileExtras
    #: The profile and its garden when a look at it is counted (PS-UX-016).
    counted: tuple[str, str] | None


@dataclass(frozen=True)
class ShareLink:
    """Where the garden sends people, or ``None`` while nobody outside it can see the profile."""

    url: str | None
    og_preview_enabled: bool


@dataclass(frozen=True)
class ProfileStart:
    """What a garden is told about a plant before it has a profile."""

    #: The name a new profile gets unless somebody chooses another.
    display_name: str
    since: date
    #: Why nobody outside the garden could see it, whatever level is chosen.
    restriction: VisibilityRestriction | None


@dataclass(frozen=True)
class ProfilePreview:
    """What the public page would show at ``visibility``; without a profile, why it would show nothing.

    The public addresses in ``profile`` do not work before the profile can be seen. ``avatar_attachment_id`` and
    ``header_attachment_id`` name the same pictures for the garden, and stand beside ``profile`` for that reason.
    """

    visibility: IdentityVisibility
    profile: PublicProfile | None
    hidden_because: PreviewHiddenReason | None
    avatar_attachment_id: str | None = None
    header_attachment_id: str | None = None
    #: What a photo in the gallery is described with on the public page (PS-SOC-031).
    photo_alt_text: str | None = None
    #: Own names of the garden that the page leaves out until somebody answers for them (PS-SOC-072).
    withheld_names: tuple[str, ...] = ()
