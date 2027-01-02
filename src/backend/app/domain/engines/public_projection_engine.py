"""The one place where a public view of a plant profile or of its events is made (REQ-055 §17, §23.6; F-40).

It names what goes out; everything else stays, also a field added later. Which payload fields of an event may go out
is decided by their class in ``plant_event.py`` and nowhere else. This module must not reach the models of places,
readings and people, not even through another module (PS-ACC-034): what it cannot see it cannot show.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Collection, Mapping
from datetime import UTC, date, datetime, time

from app.common.datetimes import local_date
from app.common.enums import (
    SYSTEM_PHASE_NAMES,
    DatePrecision,
    EventOrigin,
    EventVisibility,
    IdentityStatus,
    IdentityVisibility,
    LocationDisclosure,
    PhaseEventLabel,
    PlantEventType,
    PreviewHiddenReason,
    PropagationRole,
    VisibilityRestriction,
)
from app.common.locale import DEFAULT_LOCALE, normalize_locale
from app.domain.engines.public_media_address_engine import PublicImage, PublicMediaAddressEngine
from app.domain.models.plant_event import PAYLOAD_MODELS, SOURCE_TEXT_CLASSES, FieldClass, PlantEvent
from app.domain.models.plant_identity import PlantIdentity
from app.domain.models.public_projection import (
    EventTexts,
    ProfilePreview,
    ProjectionSource,
    PublicBeforeAfter,
    PublicComparedPhoto,
    PublicEvent,
    PublicEventDetails,
    PublicEventPhoto,
    PublicLifespan,
    PublicLink,
    PublicProfile,
    PublicYearReview,
    YearMoments,
)

_SHOWN_LEVELS = frozenset({IdentityVisibility.UNLISTED, IdentityVisibility.PUBLIC})
#: PS-SEC-010. A paused profile stays visible: pausing stops posts, not the page (§9.5).
_SHOWN_STATUSES = frozenset({IdentityStatus.ACTIVE, IdentityStatus.PAUSED, IdentityStatus.ARCHIVED})
#: PS-PRI-031.
_AUTOMATIC = frozenset({EventOrigin.SENSOR, EventOrigin.HOME_ASSISTANT, EventOrigin.AUTOMATION, EventOrigin.AI})
#: PS-PRI-014. The only two sizes that go out, each for its place on the page.
AVATAR_SIZE, HEADER_SIZE = 512, 1280
#: Of a photo of an event: in the list, and enlarged.
EVENT_THUMBNAIL_SIZE, EVENT_PHOTO_SIZE = 512, 1280
#: What a year is told by. How often is public; how much, with what and the count of leaves in a diary entry are not.
YEAR_REVIEW_TYPES = (PlantEventType.WATERED, PlantEventType.NEW_LEAF, PlantEventType.PHOTO_ADDED)
_PRECISION_LENGTH: Mapping[DatePrecision, int] = {
    DatePrecision.YEAR: len("2024"),
    DatePrecision.MONTH: len("2024-03"),
    DatePrecision.DAY: len("2024-03-14"),
}

#: What an event says without any of its data, in every language of ``SUPPORTED_LOCALES``.
_TEXTS: Mapping[PlantEventType | PhaseEventLabel, Mapping[str, str]] = {
    PlantEventType.PLANTED: {"de": "🌱 Gepflanzt.", "en": "🌱 Planted."},
    PlantEventType.PHASE_CHANGED: {"de": "🌿 Neue Wachstumsphase.", "en": "🌿 New growth phase."},
    PhaseEventLabel.GERMINATED: {"de": "🌱 Gekeimt.", "en": "🌱 Germinated."},
    PhaseEventLabel.FLOWERING_STARTED: {"de": "🌸 Die Blüte beginnt.", "en": "🌸 Flowering has started."},
    PlantEventType.WATERED: {"de": "💧 Gegossen.", "en": "💧 Watered."},
    PlantEventType.FERTILIZED: {"de": "🧪 Gedüngt.", "en": "🧪 Fertilized."},
    PlantEventType.CARE_DONE: {"de": "✅ Gepflegt.", "en": "✅ Cared for."},
    PlantEventType.REPOTTED: {"de": "🪴 Umgetopft.", "en": "🪴 Repotted."},
    PlantEventType.PRUNED: {"de": "✂️ Geschnitten.", "en": "✂️ Pruned."},
    PlantEventType.MOVED: {"de": "📦 Umgezogen.", "en": "📦 Moved."},
    PlantEventType.NEW_LEAF: {"de": "🍃 Ein neues Blatt.", "en": "🍃 A new leaf."},
    PlantEventType.FLOWER: {"de": "🌸 Eine Blüte.", "en": "🌸 A flower."},
    PlantEventType.FRUIT: {"de": "🍅 Eine Frucht.", "en": "🍅 A fruit."},
    PlantEventType.RECOVERED: {"de": "💚 Wieder erholt.", "en": "💚 Recovered."},
    PlantEventType.MILESTONE: {"de": "⭐ Ein Meilenstein.", "en": "⭐ A milestone."},
    PlantEventType.MEASUREMENT: {"de": "📏 Gemessen.", "en": "📏 Measured."},
    PlantEventType.PHOTO_ADDED: {"de": "📷 Ein neues Foto.", "en": "📷 A new photo."},
    PlantEventType.JOURNAL_ENTRY: {"de": "📝 Ein Tagebucheintrag.", "en": "📝 A diary entry."},
    PlantEventType.PROBLEM_NOTED: {"de": "⚠️ Ein Problem.", "en": "⚠️ A problem."},
    PlantEventType.PEST_DETECTED: {"de": "🐛 Schädlinge entdeckt.", "en": "🐛 Pests found."},
    PlantEventType.DISEASE_DETECTED: {"de": "🔍 Eine Krankheit entdeckt.", "en": "🔍 A disease found."},
    PlantEventType.TREATMENT_APPLIED: {"de": "🩹 Behandelt.", "en": "🩹 Treated."},
    PlantEventType.HARVESTED: {"de": "🧺 Geerntet.", "en": "🧺 Harvested."},
    PlantEventType.PROPAGATED: {"de": "🌱 Vermehrt.", "en": "🌱 Propagated."},
    PlantEventType.REMOVED: {"de": "🍂 Nicht mehr im Garten.", "en": "🍂 No longer in the garden."},
}


#: PS-SOC-031: what every picture of an event is described with. A caption may name people and is never used.
_ALT_TEXTS: Mapping[str, str] = {"de": "Foto von {plant}", "en": "Photo of {plant}"}


class PublicProjectionEngine:
    """What decides for the whole installation is set once; what an answer shows comes with each call."""

    def __init__(
        self, *, public_profiles_enabled: bool, image_addresses: PublicMediaAddressEngine | None = None
    ) -> None:
        """Without ``image_addresses`` no profile has pictures."""
        self._public_profiles_enabled = public_profiles_enabled
        self._image_addresses = image_addresses

    # ── For everybody ─────────────────────────────────────────────────

    def profile(self, source: ProjectionSource) -> PublicProfile | None:
        """The public view of the profile, or ``None``.

        The caller says which level applies; a profile of a regulated species, a blocked one and one of an installation
        without public profiles are not shown at any level.
        """
        return self._profile(source) if self.is_open(source) else None

    def is_open(self, source: ProjectionSource) -> bool:
        """Whether the profile is shown to anybody outside its garden. It needs no name and no photo."""
        restriction = None if self._public_profiles_enabled else VisibilityRestriction.PUBLIC_PROFILES_DISABLED
        if source.is_regulated:
            restriction = VisibilityRestriction.REGULATED_SPECIES
        return restriction is None and source.visibility in _SHOWN_LEVELS and source.identity.status in _SHOWN_STATUSES

    @staticmethod
    def has_extras(identity: PlantIdentity) -> bool:
        """Whether looks at the profile are counted, and whether it has a year in numbers and a pair of photos.

        A profile that is paused or in the archive is still shown, and nothing more (F-45).
        """
        return identity.status == IdentityStatus.ACTIVE

    @staticmethod
    def public_year(today: date) -> int:
        """The last whole year. The numbers of a running one go up with each watering: whoever asks every hour would
        know the days, and when nobody is at home (PS-UX-017)."""
        return today.year - 1

    @classmethod
    def year_review(cls, year: int, found: YearMoments) -> PublicYearReview | None:
        """``None`` for a year in which nothing of it happened. The garden's own switch is asked by the caller."""
        count = Counter(kind for kind, moment in found.moments if cls._day(moment, found.timezone).year == year)
        if not any(count[kind] for kind in YEAR_REVIEW_TYPES):
            return None
        return PublicYearReview(
            year=year,
            watering_count=count[PlantEventType.WATERED],
            new_leaf_count=count[PlantEventType.NEW_LEAF],
            photo_count=count[PlantEventType.PHOTO_ADDED],
        )

    @staticmethod
    def before_after(first: PublicEvent, last: PublicEvent) -> PublicBeforeAfter | None:
        """Two events the profile shows, each with one photo, side by side.

        ``None`` for two of one day: which came first is told nowhere else either (PS-PRI-003).
        """
        if not (first.photos and last.photos) or first.occurred_on == last.occurred_on:
            return None
        return PublicBeforeAfter(before=_compared_photo(first), after=_compared_photo(last))

    def image_at(self, address: str) -> PublicImage | None:
        """What a public address was made for. Whether it is shown, and whether it exists, is not known yet."""
        return self._image_addresses.image_at(address) if self._image_addresses else None

    def shows_image(self, source: ProjectionSource, image: PublicImage) -> bool:
        """Whether ``profile`` would show exactly this picture now: same profile, epoch, photo, place and size."""
        return self.is_open(source) and image in (self._avatar(source), self._header(source))

    def event(
        self,
        event: PlantEvent,
        source: ProjectionSource,
        *,
        texts: EventTexts,
        released: Collection[str],
        timezone: str,
        photos: Collection[str] = (),
        language: str | None = None,
    ) -> PublicEvent | None:
        """The public view of an event of the profile, or ``None``.

        ``event.visibility`` is the level that applies to the event itself (``EventVisibilityEngine``). Never more
        visible than the profile (PS-PRI-001); ``followers`` is a level of a provider, not of the page.
        ``released`` names the ``optional`` fields the garden opened for this kind of event. ``timezone`` is the
        garden's: it decides the day. Whoever sorts, pages or counts events must do so by ``occurred_on``: the exact
        day behind it must not come back through an order or a cursor. ``photos`` are those of the event's pictures that
        are photos of this plant and can be shown.
        """
        if not self.is_open(source):
            return None
        return self._event(
            event, source, texts=texts, released=released, timezone=timezone, photos=photos, language=language
        )

    def shows_event_image(self, event: PlantEvent, source: ProjectionSource, image: PublicImage) -> bool:
        """Whether ``event`` would show exactly this picture now: same profile and epoch, a photo of the event."""
        is_of_event = image.attachment_id in event.attachment_ids
        is_current = image == self._photo(source.identity, image.attachment_id, image.size)
        if not (is_of_event and is_current and image.size in (EVENT_THUMBNAIL_SIZE, EVENT_PHOTO_SIZE)):
            return False
        return self.event(event, source, texts=EventTexts(), released=(), timezone="UTC") is not None

    def _event(
        self,
        event: PlantEvent,
        source: ProjectionSource,
        *,
        texts: EventTexts,
        released: Collection[str],
        timezone: str,
        photos: Collection[str] = (),
        language: str | None = None,
    ) -> PublicEvent | None:
        if event.visibility != EventVisibility.PUBLIC:
            return None
        if event.source_deleted_at is not None or event.aggregated_into is not None:
            return None
        occurred_on = self._shown_day(event, source.identity, timezone)
        if occurred_on is None:
            return None
        details = self._details(event, released)
        spoken = normalize_locale(language or source.identity.language) or DEFAULT_LOCALE
        label = details.label if details and event.event_type == PlantEventType.PHASE_CHANGED else None
        text = _TEXTS[PhaseEventLabel(label) if label else event.event_type][spoken]
        return PublicEvent(
            id=self._id(event, source.identity),
            event_type=event.event_type,
            occurred_on=occurred_on,
            is_automatic=event.origin in _AUTOMATIC,
            text=text,
            title=texts.title if self._may_show("title", SOURCE_TEXT_CLASSES, released) else None,
            caption=texts.caption if self._may_show("caption", SOURCE_TEXT_CLASSES, released) else None,
            details=details,
            photos=self._event_photos(event, source, photos, text, spoken),
        )

    @staticmethod
    def _id(event: PlantEvent, identity: PlantIdentity) -> str:
        """Tells events apart and breaks ties. The key of an event begins with the moment it was recorded."""
        return hashlib.sha256(f"{identity.key}/{event.key}".encode()).hexdigest()[:24]

    def _event_photos(
        self, event: PlantEvent, source: ProjectionSource, photos: Collection[str], text: str, spoken: str
    ) -> list[PublicEventPhoto]:
        alt_text = self._photo_alt_text(source, spoken)
        if event.event_type != PlantEventType.PHOTO_ADDED:
            alt_text = f"{alt_text}: {text.partition(' ')[2].rstrip('.')}"
        shown = []
        for attachment_id in filter(photos.__contains__, event.attachment_ids):
            url = self._address(self._photo(source.identity, attachment_id, EVENT_PHOTO_SIZE))
            small = self._address(self._photo(source.identity, attachment_id, EVENT_THUMBNAIL_SIZE))
            if url is not None and small is not None:
                shown.append(PublicEventPhoto(url=url, thumbnail_url=small, alt_text=alt_text))
        return shown

    @staticmethod
    def _photo_alt_text(source: ProjectionSource, spoken: str) -> str:
        plant = ", ".join(filter(None, (source.identity.display_name, source.common_name)))
        return _ALT_TEXTS[spoken].format(plant=plant)

    # ── For the garden itself ─────────────────────────────────────────

    def profile_at_chosen_level(self, source: ProjectionSource, level: IdentityVisibility) -> ProfilePreview:
        """What ``profile`` would show at ``level``. Only for a preview: no public answer may choose its level.

        That the installation has public profiles turned off does not empty it; what keeps this profile itself from
        being shown does.
        """
        hidden_because = self._hidden_because(source, level)
        if hidden_because is not None:
            return ProfilePreview(visibility=level, profile=None, hidden_because=hidden_because)
        avatar, header = self._avatar(source), self._header(source)
        return ProfilePreview(
            visibility=level,
            profile=self._profile(source),
            hidden_because=None,
            avatar_attachment_id=avatar.attachment_id if avatar else None,
            header_attachment_id=header.attachment_id if header else None,
            photo_alt_text=self._photo_alt_text(source, normalize_locale(source.identity.language) or DEFAULT_LOCALE),
        )

    def event_at_chosen_level(
        self,
        event: PlantEvent,
        source: ProjectionSource,
        level: IdentityVisibility,
        *,
        texts: EventTexts,
        released: Collection[str],
        timezone: str,
        photos: Collection[str] = (),
        language: str | None = None,
    ) -> PublicEvent | None:
        """What ``event`` would show at ``level``. Only for a preview, like :meth:`profile_at_chosen_level`."""
        if self._hidden_because(source, level) is not None:
            return None
        return self._event(
            event, source, texts=texts, released=released, timezone=timezone, photos=photos, language=language
        )

    @staticmethod
    def _hidden_because(source: ProjectionSource, level: IdentityVisibility) -> PreviewHiddenReason | None:
        if source.is_regulated:
            return PreviewHiddenReason.REGULATED_SPECIES
        if source.identity.status not in _SHOWN_STATUSES:
            return PreviewHiddenReason.SUSPENDED
        return None if level in _SHOWN_LEVELS else PreviewHiddenReason.INTERNAL

    # ── What is shown ─────────────────────────────────────────────────

    def _profile(self, source: ProjectionSource) -> PublicProfile:
        identity = source.identity
        since = self._since(identity)
        shows_place = identity.location_disclosure != LocationDisclosure.NONE
        return PublicProfile(
            display_name=identity.display_name or "",
            scientific_name=source.scientific_name,
            common_name=source.common_name,
            cultivar=source.cultivar_name if identity.show_cultivar else None,
            bio=identity.bio,
            ambience_text=identity.ambience_text,
            origin_text=identity.origin_text,
            since=since,
            location_label=identity.location_label if shows_place else None,
            links=[PublicLink(label=link.label, url=link.url) for link in identity.links],
            avatar_url=self._address(self._avatar(source)),
            header_url=self._address(self._header(source)),
            lifespan=self._lifespan(source, since),
        )

    @classmethod
    def _avatar(cls, source: ProjectionSource) -> PublicImage | None:
        return cls._image(source, source.identity.avatar_attachment_id, AVATAR_SIZE)

    @classmethod
    def _header(cls, source: ProjectionSource) -> PublicImage | None:
        return cls._image(source, source.identity.header_attachment_id, HEADER_SIZE)

    @classmethod
    def _image(cls, source: ProjectionSource, attachment_id: str | None, size: int) -> PublicImage | None:
        is_shown = attachment_id is not None and attachment_id in source.photos
        return cls._photo(source.identity, attachment_id, size) if is_shown and attachment_id else None

    @staticmethod
    def _photo(identity: PlantIdentity, attachment_id: str, size: int) -> PublicImage | None:
        if identity.key is None:
            return None
        return PublicImage(identity.key, identity.publication_epoch, attachment_id, size)

    def _address(self, image: PublicImage | None) -> str | None:
        if image is None or self._image_addresses is None:
            return None
        return f"/api/v1/public/media/{self._image_addresses.address_of(image)}"

    @staticmethod
    def _may_show(name: str, classes: Mapping[str, FieldClass], released: Collection[str]) -> bool:
        match classes.get(name):
            case FieldClass.PUBLIC_SAFE:
                return True
            case FieldClass.OPTIONAL:
                return name in released
        return False

    @classmethod
    def _details(cls, event: PlantEvent, released: Collection[str]) -> PublicEventDetails | None:
        classes = PAYLOAD_MODELS[event.event_type].FIELD_CLASSES
        shown = {
            name: event.payload[name]
            for name in PublicEventDetails.model_fields
            if cls._may_show(name, classes, released) and event.payload.get(name) is not None
        }
        if shown.get("to_phase_label") not in SYSTEM_PHASE_NAMES:
            shown.pop("to_phase_label", None)  # a phase of the garden's own: free text, also from an archive
        return PublicEventDetails.model_validate(shown) if shown else None

    @staticmethod
    def _day(occurred_at: datetime, timezone: str) -> date:
        """The garden's day. Midnight UTC stands for "only the day is known" (PS-EVT-001) and is that day anywhere."""
        moment = occurred_at.astimezone(UTC)
        return moment.date() if moment.time() == time.min else local_date(timezone, now=moment)

    @classmethod
    def _shown_day(cls, event: PlantEvent, identity: PlantIdentity, timezone: str) -> str | None:
        """The day of the event, or ``None`` when the profile keeps it to itself (PS-PRI-003).

        The beginning and the end of a plant are what ``since`` and ``lifespan`` say: no exacter here, and not at
        all where the profile is silent. An event without its day would still tell it by its place in the list.
        """
        day = cls._day(event.occurred_at, timezone)
        begins = event.event_type == PlantEventType.PROPAGATED and event.payload["role"] == PropagationRole.CHILD
        if event.event_type == PlantEventType.PLANTED or begins:
            return cls._rounded(day, identity.since_precision) if cls._since(identity) else None
        if event.event_type == PlantEventType.REMOVED:
            return cls._rounded(day, identity.since_precision) if identity.show_lifespan else None
        return day.isoformat()

    @classmethod
    def _since(cls, identity: PlantIdentity) -> str | None:
        return cls._rounded(identity.since_date, identity.since_precision) if identity.age_display else None

    @staticmethod
    def _rounded(day: date | None, precision: DatePrecision) -> str | None:
        return day.isoformat()[: _PRECISION_LENGTH[precision]] if day is not None else None

    @classmethod
    def _lifespan(cls, source: ProjectionSource, since: str | None) -> PublicLifespan | None:
        """§9.3. A hidden "since" stays hidden here too."""
        identity = source.identity
        until = cls._rounded(source.removed_on, identity.since_precision)
        if until is None or identity.status != IdentityStatus.ARCHIVED or not identity.show_lifespan:
            return None
        return PublicLifespan(since=since, until=until)


def _compared_photo(event: PublicEvent) -> PublicComparedPhoto:
    photo = event.photos[0]
    return PublicComparedPhoto(
        occurred_on=event.occurred_on, url=photo.url, thumbnail_url=photo.thumbnail_url, alt_text=photo.alt_text
    )
