"""The timeline of a plant (REQ-055 §10, F-27). Events come from their sources: only who may see one is chosen here."""

from __future__ import annotations

from app.common.exceptions import PlantEventMissingError
from app.common.tenant_guard import require_owned_document
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.interfaces.plant_event_repository import IPlantEventRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.interfaces.tenant_repository import ITenantRepository
from app.domain.models.plant_timeline import (
    EventStanding,
    TimelineActor,
    TimelineCursor,
    TimelineEntry,
    TimelineFilter,
    TimelinePage,
    TimelineRow,
    shown_payload,
)
from app.domain.models.tenant_context import TenantContext
from app.domain.services.plant_profile_event_service import PlantProfileEventService


class PlantTimelineService:
    def __init__(
        self,
        event_repo: IPlantEventRepository,
        plant_repo: IPlantInstanceRepository,
        tenant_repo: ITenantRepository,
        profile_events: PlantProfileEventService | None = None,
    ) -> None:
        """Without ``profile_events`` no event is shown outside the garden, and none can be released."""
        self._event_repo = event_repo
        self._plant_repo = plant_repo
        self._tenant_repo = tenant_repo
        self._profile_events = profile_events

    def list_events(
        self,
        plant_key: str,
        criteria: TimelineFilter,
        *,
        viewer: TenantContext,
        viewer_is_service_account: bool,
        limit: int,
        cursor: TimelineCursor | None = None,
    ) -> TimelinePage:
        """One page of a plant's events, newest first (PS-EVT-001).

        Raises:
            NotFoundError: the plant does not exist or belongs to another garden.
        """
        require_owned_document(
            self._plant_repo.get_or_raise, self._plant_repo, plant_key, viewer.tenant_key, "PlantInstance"
        )
        rows = self._event_repo.list_timeline(
            plant_key, criteria, tenant_key=viewer.tenant_key, limit=limit + 1, after=cursor
        )
        shown = rows[:limit]
        names_allowed = not viewer_is_service_account and self._names_allowed(viewer)
        last = shown[-1] if len(rows) > limit else None
        standings = self._standings(plant_key, shown, tenant_key=viewer.tenant_key)
        return TimelinePage(
            items=[
                self._entry(row, standing, viewer.user_key, names_allowed)
                for row, standing in zip(shown, standings, strict=True)
            ],
            next_cursor=TimelineCursor.of(last.occurred_at, last.key).encode() if last is not None else None,
        )

    def get_event(
        self, plant_key: str, event_key: str, *, viewer: TenantContext, viewer_is_service_account: bool
    ) -> TimelineEntry:
        """One event of the plant.

        Raises:
            PlantEventMissingError: this plant of this garden has no such event, whoever else may have it.
        """
        if self._profile_events is None:
            raise PlantEventMissingError
        row = self._profile_events.own_event(plant_key, event_key, tenant_key=viewer.tenant_key)
        (standing,) = self._standings(plant_key, [row], tenant_key=viewer.tenant_key)
        names_allowed = not viewer_is_service_account and self._names_allowed(viewer)
        entry = self._entry(row, standing, viewer.user_key, names_allowed)
        withheld = self._profile_events.withheld_texts(plant_key, row, tenant_key=viewer.tenant_key)
        return entry.model_copy(update={"withheld_texts": withheld})

    def _standings(self, plant_key: str, rows: list[TimelineRow], *, tenant_key: str) -> list[EventStanding]:
        if self._profile_events is None:
            return [EventStanding(visibility=row.visibility) for row in rows]
        return self._profile_events.standings(plant_key, rows, tenant_key=tenant_key)

    def _names_allowed(self, viewer: TenantContext) -> bool:
        if MembershipEngine.always_sees_who_acted(viewer.role, viewer.admin_scopes):
            return True
        tenant = self._tenant_repo.get_by_key(viewer.tenant_key)
        return tenant is not None and MembershipEngine.members_see_who_acted(
            tenant.tenant_type, tenant.settings.organization_kind
        )

    @staticmethod
    def _entry(row: TimelineRow, standing: EventStanding, viewer_user_key: str, names_allowed: bool) -> TimelineEntry:
        is_me = row.actor.user_key is not None and row.actor.user_key == viewer_user_key
        name = row.actor.label
        if row.actor.user_key is not None:
            name = row.member_name if names_allowed and not is_me else None
        return TimelineEntry(
            key=row.key,
            event_type=row.event_type,
            occurred_at=row.occurred_at,
            origin=row.origin,
            actor=TimelineActor(kind=row.actor.kind, is_me=is_me, name=name),
            standing=standing,
            source_ref=row.source_ref if row.source_exists else None,
            title=row.source_title,
            payload=shown_payload(row.event_type, row.payload),
        )
