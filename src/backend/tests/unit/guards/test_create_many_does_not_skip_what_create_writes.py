"""A repository whose ``create`` writes more than the document must not store many without the rest (#3493).

``BaseArangoRepository.create_many`` inserts documents and nothing else. Inherited by a repository whose own ``create``
also writes an edge, it would store rows without their edges, and nobody would notice. The base refuses that call; this
asks every repository there is, so one added later is covered without being named here.
"""

from __future__ import annotations

import importlib
import pkgutil

import pytest

from app.data_access import arango
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.feeding_repository import ArangoFeedingRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository


def _repositories() -> list[type[BaseArangoRepository]]:
    for module in pkgutil.walk_packages(arango.__path__, f"{arango.__name__}."):
        importlib.import_module(module.name)
    found: set[type[BaseArangoRepository]] = set()
    waiting = [BaseArangoRepository]
    while waiting:
        for cls in waiting.pop().__subclasses__():
            if cls not in found and cls.__module__.startswith("app."):
                found.add(cls)
                waiting.append(cls)
    return sorted(found, key=lambda cls: cls.__qualname__)


REPOSITORIES = _repositories()


def _nearest(cls: type, method: str) -> type:
    return next(each for each in cls.__mro__ if method in vars(each))


def _own_create_only(cls: type) -> bool:
    return not issubclass(_nearest(cls, "create_many"), _nearest(cls, "create"))


def test_the_sweep_finds_both_kinds() -> None:
    assert len(REPOSITORIES) > 40
    assert _own_create_only(ArangoPlantInstanceRepository)  # writes the ``placed_in`` edge
    assert not _own_create_only(ArangoFeedingRepository)  # has a ``create_many`` that writes its edges


@pytest.mark.parametrize("cls", REPOSITORIES, ids=lambda cls: cls.__name__)
def test_create_many_is_refused_where_only_create_is_overridden(cls: type[BaseArangoRepository]) -> None:
    repo = cls.__new__(cls)
    if _own_create_only(cls):
        with pytest.raises(TypeError, match="create_many"):
            repo.create_many([])
    else:
        assert repo.create_many([]) == []
