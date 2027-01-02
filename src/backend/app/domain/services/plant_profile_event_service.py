"""What of the events of a plant appears on its profile (REQ-055 §10.1, §17.1, §23.6; F-44).

Every view is made by ``PublicProjectionEngine``: the public one, the preview, and the answer to "who sees this?".
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date

import structlog
from pydantic import ValidationError

from app.common.datetimes import local_date, now_utc
from app.common.enums import EventHiddenReason, EventVisibility, IdentityVisibility
from app.common.exceptions import IdentityTextHintsError, NotFoundError, PlantEventMissingError, WriteConflictError
from app.common.tenant_guard import require_owned_document
from app.common.types import PlantInstanceKey, TenantKey
from app.domain.engines.event_visibility_engine import EventVisibilityEngine
from app.domain.engines.public_media_address_engine import PublicImage
from app.domain.engines.public_projection_engine import YEAR_REVIEW_TYPES, PublicProjectionEngine
from app.domain.engines.public_text_rules_engine import TextFinding
from app.domain.interfaces.plant_event_repository import IPlantEventRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.models.attachment import Attachment
from app.domain.models.plant_event import PlantEvent
from app.domain.models.plant_identity import PlantIdentity
from app.domain.models.plant_timeline import KEPT_INSIDE, EventRelease, EventStanding, TimelineRow
from app.domain.models.public_projection import (
    EventPreview,
    EventPreviewList,
    EventTexts,
    OpenProfile,
    PhotoComparison,
    ProfileExtras,
    ProjectionSource,
    PublicEvent,
    PublicEventList,
    PublicYearReview,
    YearReview,
)
from app.domain.services.plant_identity_service import PlantIdentityService

#: A page of a profile goes through the latest events of its plant, and never further back.
MAX_PROFILE_EVENTS = 1000
#: How many events are searched at once for the oldest or the newest photo.
_EVENTS_PER_PHOTO_READ = 25

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class _Shown:
    """What an event shows beside its kind and day."""

    texts: EventTexts = EventTexts()
    released: Collection[str] = ()
    photos: Collection[str] = ()


type _Project = Callable[[PlantEvent, _Shown, str], PublicEvent | None]


class PlantProfileEventService:
    def __init__(
        self, profiles: PlantIdentityService, event_repo: IPlantEventRepository, plant_repo: IPlantInstanceRepository
    ) -> None:
        self._profiles = profiles
        self._events = event_repo
        self._plants = plant_repo

    # ── For everybody ─────────────────────────────────────────────────

    def public_events(
        self, slug: str, token: str | None, *, limit: int, cursor: str | None = None, language: str | None = None
    ) -> tuple[OpenProfile, PublicEventList] | None:
        """The events at a public address; ``None`` exactly when there is no profile to see there (PS-SEC-010).

        Events are read only for a profile that is shown: their time would tell that there is one.
        """
        found = self._profiles.open_profile(slug, token)
        if found is None:
            return None
        source = found.source

        def project(event: PlantEvent, shown: _Shown, timezone: str) -> PublicEvent | None:
            projection: PublicProjectionEngine = self._profiles.projection
            return projection.event(
                event,
                source,
                texts=shown.texts,
                released=shown.released,
                photos=shown.photos,
                timezone=timezone,
                language=language,
            )

        listed, next_cursor = self._page(source.identity, project, limit=limit, cursor=cursor)
        return found, PublicEventList(items=[event for _, event in listed], next_cursor=next_cursor)

    def extras(self, found: OpenProfile) -> ProfileExtras:
        """What the garden has switched on beside the profile (PS-UX-017, PS-UX-018); nothing while it rests."""
        source = found.source
        identity = source.identity
        projection: PublicProjectionEngine = self._profiles.projection
        if not projection.has_extras(identity):
            return ProfileExtras()
        review: PublicYearReview | None = None
        if identity.show_year_review:
            review = self._review(identity, projection.public_year(self._today(identity)))
        compared = self._compared(source) if identity.show_before_after else None
        return ProfileExtras(year_review=review, before_after=compared.pair if compared else None)

    def public_picture(self, address: str) -> tuple[Attachment, int] | None:
        """:meth:`PlantIdentityService.public_picture`, also for the photos of the events the profile shows."""
        return self._profiles.public_picture(address, in_an_event=self._shows_in_an_event)

    def _shows_in_an_event(self, source: ProjectionSource, image: PublicImage) -> bool:
        identity, policy = source.identity, source.identity.event_policy
        found = self._events.list_for_profile(
            identity.plant_instance_key or "",
            tenant_key=identity.tenant_key,
            told_types=policy.told_types,
            tells_own_actions=policy.show_own_actions_immediately,
            limit=MAX_PROFILE_EVENTS,
            attachment_id=image.attachment_id,
        )
        return any(
            self._profiles.projection.shows_event_image(
                EventVisibilityEngine.at_its_level(event, identity), source, image
            )
            for event in found.events
        )

    # ── For the garden ────────────────────────────────────────────────

    def preview(
        self,
        plant_key: PlantInstanceKey,
        visibility: IdentityVisibility,
        *,
        limit: int,
        cursor: str | None = None,
        language: str | None = None,
        tenant_key: TenantKey,
    ) -> EventPreviewList:
        """What :meth:`public_events` would list at ``visibility``, whatever level the profile has now.

        Raises:
            NotFoundError: the plant does not exist or belongs to another garden.
            IdentityMissingError: the plant has no profile.
        """
        source, _ = self._profiles.preview_source(plant_key, visibility, tenant_key=tenant_key)

        def project(event: PlantEvent, shown: _Shown, timezone: str) -> PublicEvent | None:
            projection: PublicProjectionEngine = self._profiles.projection
            return projection.event_at_chosen_level(
                event,
                source,
                visibility,
                texts=shown.texts,
                released=shown.released,
                photos=shown.photos,
                timezone=timezone,
                language=language,
            )

        listed, next_cursor = self._page(source.identity, project, limit=limit, cursor=cursor)
        showable = self._showable(source.identity, [event for event, _ in listed])
        return EventPreviewList(
            items=[
                EventPreview(
                    event=shown,
                    event_key=event.key or "",
                    attachment_ids=[key for key in event.attachment_ids if key in showable],
                )
                for event, shown in listed
            ],
            next_cursor=next_cursor,
        )

    def year_review(self, plant_key: PlantInstanceKey, year: int | None = None, *, tenant_key: TenantKey) -> YearReview:
        """A year in numbers for the garden, the running one unless another is asked for; also a running one counts
        here, unlike on the public page.

        Raises:
            NotFoundError: the plant does not exist or belongs to another garden.
            IdentityMissingError: the plant has no profile.
        """
        identity = self._profiles.get(plant_key, tenant_key=tenant_key).identity
        projection: PublicProjectionEngine = self._profiles.projection
        today = self._today(identity)
        asked = year or today.year
        review = self._review(identity, asked) if projection.has_extras(identity) else None
        return YearReview(
            year=asked, is_running=asked == today.year, public_year=projection.public_year(today), review=review
        )

    def before_after(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> PhotoComparison | None:
        """The pair the public page shows, or would show were it switched on. Raises like :meth:`preview`."""
        source, _ = self._profiles.preview_source(plant_key, IdentityVisibility.PUBLIC, tenant_key=tenant_key)
        projection: PublicProjectionEngine = self._profiles.projection
        return self._compared(source) if projection.has_extras(source.identity) else None

    def standing_of_photo(
        self, plant_key: PlantInstanceKey, attachment_id: str, *, tenant_key: TenantKey
    ) -> tuple[str, EventStanding] | None:
        """The event of a photo that was just put into the gallery, and who sees it (PS-UX-031).

        The photo is stored: whatever goes wrong here is ``None``, like a photo that has no event yet.
        """
        try:
            row = self._events.get_event_of_photo(attachment_id, plant_key=plant_key, tenant_key=tenant_key)
            if row is None:
                return None
            (standing,) = self.standings(plant_key, [row], tenant_key=tenant_key)
        except Exception as exc:  # noqa: BLE001 - see above
            logger.warning("photo_standing_unreadable", error_type=type(exc).__name__)
            return None
        return row.key, standing

    def standings(
        self, plant_key: PlantInstanceKey, rows: Sequence[TimelineRow], *, tenant_key: TenantKey
    ) -> list[EventStanding]:
        """Who may see each of these events of the plant, and who does."""
        source = self._profiles.standing_source(plant_key, tenant_key=tenant_key)
        return [self._standing(row, source, plant_key, tenant_key) for row in rows]

    def _standing(
        self, row: TimelineRow, source: ProjectionSource | None, plant_key: str, tenant_key: str
    ) -> EventStanding:
        event = _event_of(row, plant_key, tenant_key)
        if event is None:
            return EventStanding(visibility=row.visibility, set_by_hand=row.visibility_set_by_hand)
        identity = source.identity if source is not None else None
        is_waiting = EventVisibilityEngine.is_waiting(event, identity)
        event = EventVisibilityEngine.at_its_level(event, identity)
        standing = EventStanding(
            visibility=event.visibility,
            set_by_hand=event.visibility_set_by_hand,
            hidden_because=EventHiddenReason.WAITING if is_waiting else None,
        )
        if event.visibility != EventVisibility.PUBLIC:
            return standing
        projection = self._profiles.projection
        if source is None or not projection.is_open(source):
            return replace(standing, hidden_because=EventHiddenReason.PROFILE)
        # The day is not shown here, only whether there is one.
        if projection.event(event, source, texts=EventTexts(), released=(), timezone="UTC") is None:
            return replace(standing, hidden_because=EventHiddenReason.DATE)
        return replace(standing, effective=EventVisibility.PUBLIC)

    def withheld_texts(self, plant_key: PlantInstanceKey, row: TimelineRow, *, tenant_key: TenantKey) -> list[str]:
        """The released texts of the event the profile leaves out, because of a hint nobody has answered for."""
        source = self._profiles.standing_source(plant_key, tenant_key=tenant_key)
        event = _event_of(row, plant_key, tenant_key)
        if source is None or event is None:
            return []
        texts = self._released_texts(source.identity, [event])[0]
        return sorted(self._withheld(source.identity, [(event, texts)])[0])

    def set_visibility(
        self,
        plant_key: PlantInstanceKey,
        event_key: str,
        visibility: EventVisibility | None,
        *,
        confirm_hints: Collection[TextFinding] = (),
        tenant_key: TenantKey,
    ) -> None:
        """Choose who may see one event, whatever the rule of its kind says; ``None`` leaves it to the rule again.

        With a profile every level is stored, also one above the profile's: what applies is decided when it is shown
        (PS-PRI-001). Also an event told after the fact can be released this way, and only this way.

        Raises:
            PlantEventMissingError: this plant of this garden has no such event.
            WriteConflictError: a level above ``internal``, and there is no profile, it is being changed, or the event
                got another photo meanwhile.
            IdentityTextHintsError: everybody may see it now, and one of its released texts has a hint that is not in
                ``confirm_hints``.
        """
        row = self.own_event(plant_key, event_key, tenant_key=tenant_key)
        release = (
            None if visibility in KEPT_INSIDE else self._release(row, visibility, plant_key, tenant_key, confirm_hints)
        )
        stored = self._events.set_level(
            event_key, visibility, release=release, plant_key=plant_key, tenant_key=tenant_key, now=now_utc()
        )
        if not stored:
            raise PlantEventMissingError

    def _release(
        self,
        row: TimelineRow,
        visibility: EventVisibility | None,
        plant_key: PlantInstanceKey,
        tenant_key: TenantKey,
        confirmed: Collection[TextFinding],
    ) -> EventRelease:
        """A release is meant for the profile there is: without one it would wait for a later one (PS-PI-019)."""
        source = self._profiles.standing_source(plant_key, tenant_key=tenant_key)
        if source is None or source.identity.key is None:
            raise WriteConflictError("plant_event", row.key)
        release = EventRelease(source.identity.key, photos=row.attachment_ids)
        event = _event_of(row, plant_key, tenant_key)
        if visibility != EventVisibility.PUBLIC or event is None:
            return release
        texts = self._released_texts(source.identity, [event])[0]
        findings = self._profiles.findings(
            source.identity, EventVisibilityEngine.texts(event, *texts), held=row.held_texts
        )
        asked = [found for found in findings if not found.answers.issubset(row.checked_texts)]
        if set(asked) - set(confirmed):
            raise IdentityTextHintsError((found.field, found.hint, found.digest) for found in asked)
        return replace(release, checked_texts=sorted({answer for found in findings for answer in found.answers}))

    def own_event(self, plant_key: PlantInstanceKey, event_key: str, *, tenant_key: TenantKey) -> TimelineRow:
        """The event of this plant of this garden. Everything else answers alike, also a plant of somebody else."""
        try:
            require_owned_document(self._plants.get_or_raise, self._plants, plant_key, tenant_key, "PlantInstance")
        except NotFoundError as exc:
            raise PlantEventMissingError from exc
        row = self._events.get_event(event_key, plant_key=plant_key, tenant_key=tenant_key)
        if row is None:
            raise PlantEventMissingError
        return row

    # ── A year, and then and now (F-45) ───────────────────────────────

    def _today(self, identity: PlantIdentity) -> date:
        """The day it is in the garden of the plant."""
        zone = self._events.timezone_of_plant(identity.plant_instance_key or "", tenant_key=identity.tenant_key)
        return local_date(zone)

    def _review(self, identity: PlantIdentity, year: int) -> PublicYearReview | None:
        found = self._events.moments_around(
            year, identity.plant_instance_key or "", tenant_key=identity.tenant_key, event_types=YEAR_REVIEW_TYPES
        )
        projection: PublicProjectionEngine = self._profiles.projection
        return projection.year_review(year, found)

    def _compared(self, source: ProjectionSource) -> PhotoComparison | None:
        """The oldest and the newest photo of the events :meth:`public_events` lists, by the same projection."""

        def project(event: PlantEvent, shown: _Shown, timezone: str) -> PublicEvent | None:
            projection: PublicProjectionEngine = self._profiles.projection
            return projection.event(
                event, source, texts=shown.texts, released=shown.released, photos=shown.photos, timezone=timezone
            )

        places, timezone = self._places(source.identity, project)
        events = [event for _, event in places if event.attachment_ids]
        oldest = self._outermost_photo(source.identity, events[::-1])
        if oldest is None:
            return None
        newest = self._outermost_photo(source.identity, events, is_last=True, other_than=oldest[1])
        if newest is None:
            return None
        before, after = (
            project(event, _Shown(photos=frozenset({photo})), timezone) for event, photo in (oldest, newest)
        )
        projection: PublicProjectionEngine = self._profiles.projection
        pair = projection.before_after(before, after) if before and after else None
        return PhotoComparison(pair, oldest[1], newest[1]) if pair else None

    def _outermost_photo(
        self,
        identity: PlantIdentity,
        events: Sequence[PlantEvent],
        *,
        is_last: bool = False,
        other_than: str | None = None,
    ) -> tuple[PlantEvent, str] | None:
        """The first photo that can be shown, or the last, of the first of ``events`` that has one.

        A few events are looked up at a time: mostly the first has it.
        """
        for start in range(0, len(events), _EVENTS_PER_PHOTO_READ):
            batch = events[start : start + _EVENTS_PER_PHOTO_READ]
            showable = self._showable(identity, batch)
            for event in batch:
                for photo in reversed(event.attachment_ids) if is_last else event.attachment_ids:
                    if photo in showable and photo != other_than:
                        return event, photo
        return None

    # ── One page ──────────────────────────────────────────────────────

    def _page(
        self, identity: PlantIdentity, project: _Project, *, limit: int, cursor: str | None
    ) -> tuple[list[tuple[PlantEvent, PublicEvent]], str | None]:
        """Ordered, cut and continued by what is shown: the day, then an id that says nothing about the time.

        So neither the place of an event in the list nor a cursor tells more than its day (PS-PRI-003).
        """
        places, timezone = self._places(identity, project)
        if cursor is not None:
            places = [place for place in places if _place(place[0]) < _place(cursor)]
        page = [event for _, event in places[:limit]]
        next_cursor = places[limit - 1][0] if len(places) > limit else None
        listed = [
            (event, shown)
            for event, what in zip(page, self._what_they_show(identity, page), strict=True)
            if (shown := project(event, what, timezone)) is not None
        ]
        return listed, next_cursor

    def _places(self, identity: PlantIdentity, project: _Project) -> tuple[list[tuple[str, PlantEvent]], str]:
        """Every event ``project`` shows, newest shown day first, and the time zone that decides the day."""
        policy = identity.event_policy
        found = self._events.list_for_profile(
            identity.plant_instance_key or "",
            tenant_key=identity.tenant_key,
            told_types=policy.told_types,
            tells_own_actions=policy.show_own_actions_immediately,
            limit=MAX_PROFILE_EVENTS,
        )
        leveled = [EventVisibilityEngine.at_its_level(event, identity) for event in found.events]
        places = [
            (f"{shown.occurred_on}.{shown.id}", event)
            for event in leveled
            if (shown := project(event, _Shown(), found.timezone)) is not None
        ]
        places.sort(key=lambda place: _place(place[0]), reverse=True)
        return places, found.timezone

    def _what_they_show(self, identity: PlantIdentity, events: Sequence[PlantEvent]) -> list[_Shown]:
        photos = frozenset(self._showable(identity, events))
        texts = self._released_texts(identity, events)
        withheld = self._withheld(identity, list(zip(events, texts, strict=True)))
        return [
            _Shown(texts=read, released=released - held, photos=photos)
            for (read, released), held in zip(texts, withheld, strict=True)
        ]

    def _showable(self, identity: PlantIdentity, events: Sequence[PlantEvent]) -> Mapping[str, Attachment]:
        named = {attachment_id for event in events for attachment_id in event.attachment_ids}
        return {photo.key: photo for photo in self._profiles.showable_photos(identity, sorted(named)) if photo.key}

    def _released_texts(
        self, identity: PlantIdentity, events: Sequence[PlantEvent]
    ) -> list[tuple[EventTexts, frozenset[str]]]:
        """Title and caption of each event as its source has them now, and the fields its kind releases.

        The caption is that of the first photo of the event that can be shown.
        """
        released = [EventVisibilityEngine.released(event, identity.event_policy) for event in events]
        entries = [
            event.source_ref.key
            for event, fields in zip(events, released, strict=True)
            if "title" in fields  # only of an event that comes from a diary entry
        ]
        titles = self._events.titles_of_entries(
            entries, plant_key=identity.plant_instance_key or "", tenant_key=identity.tenant_key
        )
        with_caption = [event for event, fields in zip(events, released, strict=True) if "caption" in fields]
        photos = self._showable(identity, with_caption) if with_caption else {}

        def caption(event: PlantEvent) -> str | None:
            return next((photos[key].caption for key in event.attachment_ids if key in photos), None)

        return [
            (EventTexts(title=titles.get(event.source_ref.key), caption=caption(event)), fields)
            for event, fields in zip(events, released, strict=True)
        ]

    def _withheld(
        self, identity: PlantIdentity, events: Sequence[tuple[PlantEvent, tuple[EventTexts, frozenset[str]]]]
    ) -> list[frozenset[str]]:
        """PS-SOC-072, judged when it would be shown: a title can be edited, and a person can join, at any time."""
        asked: dict[str, str] = {}
        answers: dict[str, list[str]] = {}
        left: set[str] = set()
        for number, (event, texts) in enumerate(events):
            left |= {f"{number}.{name}" for name in event.held_texts}
            for name, text in EventVisibilityEngine.texts(event, *texts).items():
                asked[f"{number}.{name}"] = text
                answers[f"{number}.{name}"] = event.checked_texts
        findings = self._profiles.findings(identity, asked, held=left)
        held = {finding.field for finding in findings if not finding.answers.issubset(answers[finding.field])}
        return [
            frozenset(name for name in fields if f"{number}.{name}" in held)
            for number, (_, (_, fields)) in enumerate(events)
        ]


def _place(cursor: str) -> tuple[str, str]:
    day, _, event_id = cursor.partition(".")
    return day, event_id


def _event_of(row: TimelineRow, plant_key: str, tenant_key: str) -> PlantEvent | None:
    """The stored event behind a line of the timeline; ``None`` when its payload is of an older model."""
    try:
        return PlantEvent(
            _key=row.key,
            tenant_key=tenant_key,
            plant_instance_key=plant_key,
            event_type=row.event_type,
            occurred_at=row.occurred_at,
            recorded_at=row.recorded_at,
            origin=row.origin,
            actor=row.actor,
            source_ref=row.source_ref,
            visibility=row.visibility,
            visibility_set_by_hand=row.visibility_set_by_hand,
            released_by_own_action=row.released_by_own_action,
            recovered_by_reconcile=row.recovered_by_reconcile,
            waits_for_release=row.waits_for_release,
            checked_texts=row.checked_texts,
            held_texts=row.held_texts,
            payload=row.payload,
            attachment_ids=row.attachment_ids,
        )
    except ValidationError:
        return None
