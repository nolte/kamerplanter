"""Of several profiles of a phase the one with the lowest key is read, the choice of the garden planner (#3477)."""

from __future__ import annotations

from typing import Any

import pytest

from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository


class _Db:
    """Answers every edge read with ``vertices``, in this order."""

    def __init__(self, vertices: list[dict[str, Any] | None]) -> None:
        self.aql = self
        self._vertices = vertices

    def collection(self, _name: str) -> None:
        return None

    def execute(self, _query: str, **_kwargs: Any) -> Any:
        return iter([{"vertex": vertex, "edge": {}} for vertex in self._vertices])


def _repo(*keys: str | None) -> ArangoLifecycleRepository:
    vertices = [None if key is None else {"_key": key, "phase_key": "gp"} for key in keys]
    return ArangoLifecycleRepository(_Db(vertices))  # type: ignore[arg-type]


@pytest.mark.parametrize("reader", ["get_requirement_profile", "get_nutrient_profile"])
@pytest.mark.parametrize(("stored", "chosen"), [(("20", "10"), "10"), ((None, "20"), "20")])
def test_the_lowest_key_is_read(reader: str, stored: tuple[str | None, ...], chosen: str) -> None:
    assert getattr(_repo(*stored), reader)("gp").key == chosen


@pytest.mark.parametrize("reader", ["get_requirement_profile", "get_nutrient_profile"])
def test_an_edge_to_a_deleted_profile_is_no_profile(reader: str) -> None:
    assert getattr(_repo(None), reader)("gp") is None
