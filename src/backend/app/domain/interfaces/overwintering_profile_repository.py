from abc import abstractmethod

from app.common.types import OverwinteringProfileKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.overwintering_profile import OverwinteringProfile


class IOverwinteringProfileRepository(IStoredOwner):
    """REQ-022 §OverwinteringProfile — persistence contract (G-002)."""

    @abstractmethod
    def get_profile_by_key(self, key: OverwinteringProfileKey) -> OverwinteringProfile | None: ...

    @abstractmethod
    def get_profile_by_plant_key(self, plant_key: str) -> OverwinteringProfile | None: ...

    @abstractmethod
    def get_profile_by_run_key(self, run_key: str) -> OverwinteringProfile | None: ...

    @abstractmethod
    def create_profile(self, profile: OverwinteringProfile) -> OverwinteringProfile: ...

    @abstractmethod
    def update_profile(self, key: OverwinteringProfileKey, profile: OverwinteringProfile) -> OverwinteringProfile: ...

    @abstractmethod
    def delete_profile(self, key: OverwinteringProfileKey) -> bool: ...

    @abstractmethod
    def list_by_tenant(
        self, tenant_key: str, offset: int = 0, limit: int = 50
    ) -> tuple[list[OverwinteringProfile], int]: ...

    @abstractmethod
    def list_by_tenant_window(self, offset: int = 0, limit: int = 50, *, tenant_key: str) -> list[OverwinteringProfile]:
        """The page of :meth:`list_by_tenant` without its count query (MT-035, #2131)."""
        ...

    @abstractmethod
    def create_subject_edge(
        self,
        profile_key: str,
        *,
        plant_key: str | None = None,
        planting_run_key: str | None = None,
    ) -> None: ...

    @abstractmethod
    def create_winter_quarter_edge(self, profile_key: str, location_key: str) -> None: ...
