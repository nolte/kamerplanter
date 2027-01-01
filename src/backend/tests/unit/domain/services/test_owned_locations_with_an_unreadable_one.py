"""#3496 - reading many locations at once: one that cannot be read fails nobody but its own garden."""

from __future__ import annotations

import pytest

from app.common.exceptions import StoredDocumentInvalidError
from app.domain.models.site import Location, Site
from app.domain.services.location_ownership import find_owned_locations

_SITE_OF = {"mine": "s-own", "mine-broken": "s-own", "theirs": "s-foreign", "theirs-broken": "s-foreign"}


class _Sites:
    """Site and location reads as the repository answers them: building a broken location raises."""

    def get_site_by_key(self, key: str) -> Site | None:
        owner = self.stored_owner(key)
        return Site(_key=key, name=key, tenant_key=owner) if owner else None

    def stored_owner(self, key: str) -> str | None:
        return {"s-own": "t-own", "s-foreign": "t-foreign"}.get(key)

    def stored_location_site(self, key: str) -> str | None:
        return _SITE_OF.get(key)

    def get_location_by_key(self, key: str) -> Location | None:
        if key not in _SITE_OF:
            return None
        name = ["not a name"] if key.endswith("-broken") else key
        return Location(_key=key, name=name, site_key=_SITE_OF[key], location_type_key="bed", area_m2=1.0)

    def get_locations_by_keys(self, keys: list[str]) -> list[Location]:
        return [location for key in keys if (location := self.get_location_by_key(key)) is not None]


def test_an_unreadable_location_of_another_garden_is_simply_not_in_the_answer() -> None:
    found = find_owned_locations(_Sites(), ["mine", "theirs", "theirs-broken", "missing"], "t-own")
    assert list(found) == ["mine"]


def test_the_own_unreadable_one_is_named() -> None:
    with pytest.raises(StoredDocumentInvalidError) as refused:
        find_owned_locations(_Sites(), ["mine", "mine-broken"], "t-own")
    assert refused.value.status_code == 409
    assert "mine-broken" in refused.value.message
