"""The one place where a public view of a plant profile or of its events is made (REQ-055 §17, §23.6; F-40).

It names what goes out; everything else stays, also a field added later. Which payload fields of an event may go out
is decided by their class in ``plant_event.py`` and nowhere else. This module must not reach the models of places,
readings and people, not even through another module (PS-ACC-034): what it cannot see it cannot show.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from datetime import UTC, date, datetime, time

from app.common.datetimes import local_date
from app.common.enums import (
    DatePrecision,
    EventOrigin,
    EventVisibility,
    IdentityStatus,
    IdentityVisibility,
    LocationDisclosure,
    PhaseEventLabel,
    PlantEventType,
    PreviewHiddenReason,
)
from app.common.locale import DEFAULT_LOCALE, normalize_locale
from app.domain.models.plant_event import PAYLOAD_MODELS, SOURCE_TEXT_CLASSES, FieldClass, PlantEvent
from app.domain.models.public_projection import (
    EventTexts,
    ProjectionSource,
    PublicEvent,
    PublicEventDetails,
    PublicLifespan,
    PublicLink,
    PublicProfile,
)

#: PS-SEC-010. A paused profile stays visible: pausing stops posts, not the page (§9.5).
_SHOWN_STATUSES = frozenset({IdentityStatus.ACTIVE, IdentityStatus.PAUSED, IdentityStatus.ARCHIVED})
#: PS-PRI-031.
_AUTOMATIC = frozenset({EventOrigin.SENSOR, EventOrigin.HOME_ASSISTANT, EventOrigin.AUTOMATION, EventOrigin.AI})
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


class PublicProjectionEngine:
    @staticmethod
    def hidden_because(source: ProjectionSource, level: IdentityVisibility) -> PreviewHiddenReason | None:
        """Why nobody outside the garden sees the profile at ``level``; ``None`` when they do."""
        if source.is_regulated:
            return PreviewHiddenReason.REGULATED_SPECIES
        if source.identity.status not in _SHOWN_STATUSES:
            return PreviewHiddenReason.SUSPENDED
        return PreviewHiddenReason.INTERNAL if level == IdentityVisibility.INTERNAL else None

    @classmethod
    def profile(cls, source: ProjectionSource, level: IdentityVisibility) -> PublicProfile | None:
        """The public view of the profile at ``level``, or ``None``.

        A public answer passes the level that applies (``PlantIdentityEngine.effective_visibility``), a preview the
        one it asks about.
        """
        if cls.hidden_because(source, level) is not None:
            return None
        identity = source.identity
        since = cls._rounded(identity.since_date, identity.since_precision) if identity.age_display else None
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
            lifespan=cls._lifespan(source, since),
        )

    @classmethod
    def event(
        cls,
        event: PlantEvent,
        source: ProjectionSource,
        level: IdentityVisibility,
        *,
        texts: EventTexts,
        released: Collection[str],
        timezone: str,
        language: str | None = None,
    ) -> PublicEvent | None:
        """The public view of an event on a profile seen at ``level``, or ``None``.

        Never more visible than the profile (PS-PRI-001); ``followers`` is a level of a provider, not of the page.
        ``released`` names the ``optional`` fields the garden opened for this kind of event. ``timezone`` is the
        garden's: it decides the day.
        """
        if cls.hidden_because(source, level) is not None or event.visibility != EventVisibility.PUBLIC:
            return None
        if event.source_deleted_at is not None or event.aggregated_into is not None:
            return None
        details = cls._details(event, released)
        spoken = normalize_locale(language or source.identity.language) or DEFAULT_LOCALE
        label = details.label if details and event.event_type == PlantEventType.PHASE_CHANGED else None
        return PublicEvent(
            event_type=event.event_type,
            occurred_on=cls._day(event.occurred_at, timezone),
            is_automatic=event.origin in _AUTOMATIC,
            text=_TEXTS[PhaseEventLabel(label) if label else event.event_type][spoken],
            title=texts.title if cls._may_show("title", SOURCE_TEXT_CLASSES, released) else None,
            caption=texts.caption if cls._may_show("caption", SOURCE_TEXT_CLASSES, released) else None,
            details=details,
        )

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
        return PublicEventDetails.model_validate(shown) if shown else None

    @staticmethod
    def _day(occurred_at: datetime, timezone: str) -> date:
        """The garden's day. Midnight UTC stands for "only the day is known" (PS-EVT-001) and is that day anywhere."""
        moment = occurred_at.astimezone(UTC)
        return moment.date() if moment.time() == time.min else local_date(timezone, now=moment)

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
