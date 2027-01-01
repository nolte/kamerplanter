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
from app.domain.engines.plant_identity_engine import PlantIdentityEngine
from app.domain.models.plant_event import PAYLOAD_MODELS, SOURCE_TEXT_CLASSES, FieldClass, PlantEvent
from app.domain.models.plant_identity import PlantIdentity
from app.domain.models.public_projection import (
    EventTexts,
    ProfilePreview,
    ProjectionSource,
    PublicEvent,
    PublicEventDetails,
    PublicLifespan,
    PublicLink,
    PublicProfile,
)

_SHOWN_LEVELS = frozenset({IdentityVisibility.UNLISTED, IdentityVisibility.PUBLIC})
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
    """What decides for the whole installation is set once; what an answer shows comes with each call."""

    def __init__(self, *, public_profiles_enabled: bool) -> None:
        self._public_profiles_enabled = public_profiles_enabled

    # ── For everybody ─────────────────────────────────────────────────

    def profile(self, source: ProjectionSource) -> PublicProfile | None:
        """The public view of the profile, or ``None``. The level that applies is decided here, not by the caller."""
        return self._profile(source) if self._is_open(source) else None

    def event(
        self,
        event: PlantEvent,
        source: ProjectionSource,
        *,
        texts: EventTexts,
        released: Collection[str],
        timezone: str,
        language: str | None = None,
    ) -> PublicEvent | None:
        """The public view of an event of the profile, or ``None``.

        Never more visible than the profile (PS-PRI-001); ``followers`` is a level of a provider, not of the page.
        ``released`` names the ``optional`` fields the garden opened for this kind of event. ``timezone`` is the
        garden's: it decides the day. Whoever sorts, pages or counts events must do so by ``occurred_on``: the exact
        day behind it must not come back through an order or a cursor.
        """
        if not self._is_open(source) or event.visibility != EventVisibility.PUBLIC:
            return None
        if event.source_deleted_at is not None or event.aggregated_into is not None:
            return None
        occurred_on = self._shown_day(event, source.identity, timezone)
        if occurred_on is None:
            return None
        details = self._details(event, released)
        spoken = normalize_locale(language or source.identity.language) or DEFAULT_LOCALE
        label = details.label if details and event.event_type == PlantEventType.PHASE_CHANGED else None
        return PublicEvent(
            event_type=event.event_type,
            occurred_on=occurred_on,
            is_automatic=event.origin in _AUTOMATIC,
            text=_TEXTS[PhaseEventLabel(label) if label else event.event_type][spoken],
            title=texts.title if self._may_show("title", SOURCE_TEXT_CLASSES, released) else None,
            caption=texts.caption if self._may_show("caption", SOURCE_TEXT_CLASSES, released) else None,
            details=details,
        )

    def _is_open(self, source: ProjectionSource) -> bool:
        restriction = None if self._public_profiles_enabled else VisibilityRestriction.PUBLIC_PROFILES_DISABLED
        if source.is_regulated:
            restriction = VisibilityRestriction.REGULATED_SPECIES
        level = PlantIdentityEngine.effective_visibility(source.identity, restriction)
        return level in _SHOWN_LEVELS and source.identity.status in _SHOWN_STATUSES

    # ── For the garden itself ─────────────────────────────────────────

    def profile_at_chosen_level(self, source: ProjectionSource, level: IdentityVisibility) -> ProfilePreview:
        """What ``profile`` would show at ``level``. Only for a preview: no public answer may choose its level.

        That the installation has public profiles turned off does not empty it; what keeps this profile itself from
        being shown does.
        """
        hidden_because = self._hidden_because(source, level)
        return ProfilePreview(
            visibility=level,
            profile=self._profile(source) if hidden_because is None else None,
            hidden_because=hidden_because,
        )

    @staticmethod
    def _hidden_because(source: ProjectionSource, level: IdentityVisibility) -> PreviewHiddenReason | None:
        if source.is_regulated:
            return PreviewHiddenReason.REGULATED_SPECIES
        if source.identity.status not in _SHOWN_STATUSES:
            return PreviewHiddenReason.SUSPENDED
        return None if level in _SHOWN_LEVELS else PreviewHiddenReason.INTERNAL

    # ── What is shown ─────────────────────────────────────────────────

    @classmethod
    def _profile(cls, source: ProjectionSource) -> PublicProfile:
        identity = source.identity
        since = cls._since(identity)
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
