"""The one hint that a plant can have a profile (REQ-055 PS-UX-014, F-43)."""

from __future__ import annotations

from app.common.enums import PlantEventType
from app.common.tenant_guard import require_owned_document
from app.common.types import PlantInstanceKey, TenantKey, UserKey
from app.domain.interfaces.plant_event_repository import IPlantEventRepository
from app.domain.interfaces.plant_identity_repository import IPlantIdentityRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.plant_timeline import TimelineFilter
from app.domain.services.user_preference_service import UserPreferenceService

#: There is something to show once one of these has happened.
_WORTH_SHOWING = (PlantEventType.PHOTO_ADDED, PlantEventType.WATERED)


class PlantProfileNudgeService:
    def __init__(
        self,
        identity_repo: IPlantIdentityRepository,
        plant_repo: IPlantInstanceRepository,
        event_repo: IPlantEventRepository,
        preferences: UserPreferenceService,
    ) -> None:
        self._identities = identity_repo
        self._plants = plant_repo
        self._events = event_repo
        self._preferences = preferences

    def is_due(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey, user_key: UserKey) -> bool:
        """Whether this person is to be pointed to the profile of this plant.

        The plant is in the garden and has a photo or was watered, it has no profile, and the person has not said
        "not now" about it. Whether the operator wants such hints is known to the web app (``runtime-config.js``).

        Raises:
            NotFoundError: the plant does not exist or belongs to another garden.
        """
        plant = self._own_plant(plant_key, tenant_key)
        if plant.removed_on is not None:
            return False
        if plant_key in self._preferences.get_preferences(user_key).profile_nudges_dismissed:
            return False
        if self._identities.get_for_plant(plant_key, tenant_key=tenant_key) is not None:
            return False
        return bool(plant.photo_refs) or self._has_something_to_show(plant_key, tenant_key)

    def dismiss(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey, user_key: UserKey) -> None:
        """Never again for this person and this plant, on any device.

        Raises:
            NotFoundError: the plant does not exist or belongs to another garden.
        """
        self._own_plant(plant_key, tenant_key)
        self._preferences.dismiss_profile_nudge(user_key, plant_key)

    def _has_something_to_show(self, plant_key: PlantInstanceKey, tenant_key: TenantKey) -> bool:
        criteria = TimelineFilter(event_types=list(_WORTH_SHOWING))
        return bool(self._events.list_timeline(plant_key, criteria, tenant_key=tenant_key, limit=1, after=None))

    def _own_plant(self, plant_key: PlantInstanceKey, tenant_key: TenantKey) -> PlantInstance:
        return require_owned_document(self._plants.get_or_raise, self._plants, plant_key, tenant_key, "PlantInstance")
