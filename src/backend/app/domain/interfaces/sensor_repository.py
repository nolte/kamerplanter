from abc import abstractmethod

from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.sensor import Sensor


class ISensorRepository(IStoredOwner):
    def stored_parent(self, key: str, parent_field: str) -> str | None:
        """The ``parent_field`` stored on a sensor, which names no tenant itself."""
        return None

    @abstractmethod
    def create(self, sensor: Sensor) -> Sensor: ...

    @abstractmethod
    def get(self, key: str) -> Sensor | None: ...

    @abstractmethod
    def get_or_raise(self, key: str) -> Sensor: ...

    @abstractmethod
    def find_by_tank(self, tank_key: str) -> list[Sensor]: ...

    @abstractmethod
    def find_by_site(self, site_key: str) -> list[Sensor]: ...

    @abstractmethod
    def find_by_location(self, location_key: str) -> list[Sensor]: ...

    @abstractmethod
    def update(self, key: str, sensor: Sensor) -> Sensor: ...

    @abstractmethod
    def delete(self, key: str) -> bool: ...
