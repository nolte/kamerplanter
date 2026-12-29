"""An installation whose first boot aborted at *Dahlia x cultorum* is completed by the next boot (#3417).

The broken state is made by the real abort: the seed file is loaded once without the key the loader indexes, which is
the file as it shipped.
"""

from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
from typing import Any
from unittest.mock import MagicMock

import pytest
from arango.database import StandardDatabase

from app.common.dependencies import get_lifecycle_repo
from app.data_access.arango import collections as col
from app.domain.models.lifecycle import GrowthPhase
from app.domain.services.phase_service import PhaseService
from app.migrations import seed_plant_info_extended as loader
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the heal reads edges and stored documents an earlier boot left"),
]

_DB_NAME = run_database_name("seed_heal")
_FILE = "plant_info_supplement_1.yaml"
_SPECIES = "Dahlia x cultorum"
_ALL = ["dormancy", "sprouting", "vegetative", "flowering", "senescence"]


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Iterator[StandardDatabase]:
    system, database = create_database(_DB_NAME)
    bind_database(monkeypatch, database)
    yield database
    system.delete_database(_DB_NAME)


def _boot() -> None:
    loader._seed_yaml_file(_FILE)


def _aborted_boot() -> None:
    shipped = deepcopy(loader.load_yaml(_FILE))
    del shipped["growth_phases"][_SPECIES][0]["requirement_profile"]["vpd_target_kpa"]
    with pytest.MonkeyPatch.context() as patch, pytest.raises(KeyError, match="vpd_target_kpa"):
        patch.setattr(loader, "load_yaml", lambda _name: shipped)
        _boot()


def _phases(db: StandardDatabase) -> list[GrowthPhase]:
    keys = db.aql.execute(
        "FOR s IN @@species FILTER s.scientific_name == @name "
        "FOR l IN @@lc FILTER l.species_key == s._key RETURN l._key",
        bind_vars={"@species": col.SPECIES, "@lc": col.LIFECYCLE_CONFIGS, "name": _SPECIES},
    )
    return get_lifecycle_repo().get_phases_by_lifecycle(next(keys))


def _snapshot(db: StandardDatabase) -> dict[str, Any]:
    names = (col.GROWTH_PHASES, col.REQUIREMENT_PROFILES, col.NUTRIENT_PROFILES, col.CONSISTS_OF, col.REQUIRES_PROFILE)
    return {name: sorted(db.collection(name).all(), key=lambda doc: doc["_key"]) for name in names}


def test_a_broken_installation_is_completed(db: StandardDatabase) -> None:
    _aborted_boot()
    broken = _phases(db)
    assert [p.name for p in broken] == ["dormancy"]
    assert get_lifecycle_repo().get_requirement_profile(broken[0].key or "") is None

    _boot()

    healed = _phases(db)
    assert [p.name for p in healed] == _ALL
    assert healed[0].key == broken[0].key
    for phase in healed:
        assert get_lifecycle_repo().get_requirement_profile(phase.key or "") is not None
        assert get_lifecycle_repo().get_nutrient_profile(phase.key or "") is not None


def test_a_healthy_installation_is_untouched(db: StandardDatabase) -> None:
    _boot()
    before = _snapshot(db)

    _boot()

    assert _snapshot(db) == before


def test_generated_defaults_hide_the_abort_until_the_phase_is_deleted(db: StandardDatabase) -> None:
    """The way out the changelog documents.

    ``photoperiod_source`` cannot serve as the trace: it says ``generated`` only until the next boot, whose patch
    stamps the profile ``sourced`` like that of a complete species.
    """
    _aborted_boot()
    phase = _phases(db)[0]
    PhaseService(get_lifecycle_repo(), MagicMock()).generate_default_profiles(phase.key or "")

    _boot()
    assert [p.name for p in _phases(db)] == ["dormancy"]

    PhaseService(get_lifecycle_repo(), MagicMock()).delete_phase(phase.key or "")
    _boot()
    assert [p.name for p in _phases(db)] == _ALL
