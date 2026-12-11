"""F-36 acceptance-2 — clearing ``kc_plant_type`` against a real ArangoDB.

``BaseArangoRepository.update`` dumps the model with ``exclude_none`` and merges, so a ``None`` never reaches
the document. ``ArangoSpeciesRepository.update(..., cleared=...)`` writes the named fields as explicit nulls in
the same write. A double cannot show that the stored document loses the value; this module reads it back.
Needs a real ArangoDB (see ``tests/integration/conftest.py``).
"""

from __future__ import annotations

import pytest
from arango import ArangoClient

from app.common.enums import KcPlantType
from app.data_access.arango import collections as col
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.domain.models.species import Species
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

TEST_DATABASE = run_database_name("species_kc_plant_type")
pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture(scope="module")
def repo(arango_db):
    client = ArangoClient(hosts=ARANGO_URL)
    if arango_db.has_database(TEST_DATABASE):
        arango_db.delete_database(TEST_DATABASE)
    arango_db.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    for name in (col.SPECIES, col.CULTIVARS):
        db.create_collection(name)
    yield ArangoSpeciesRepository(db)
    arango_db.delete_database(TEST_DATABASE)
    client.close()


def _stored(repo: ArangoSpeciesRepository, key: str) -> dict:
    return repo._db.collection(col.SPECIES).get(key)


def _create(repo: ArangoSpeciesRepository, name: str, plant_type: KcPlantType | None) -> str:
    created = repo.create(Species(scientific_name=name, kc_plant_type=plant_type, default_crop_coefficient_kc=0.7))
    assert created.key
    return created.key


def test_the_type_round_trips(repo) -> None:
    key = _create(repo, "Ribes rubrum", KcPlantType.BERRY)
    assert _stored(repo, key)["kc_plant_type"] == "berry"
    assert repo.get_or_raise(key).kc_plant_type is KcPlantType.BERRY


def test_a_plain_update_with_none_keeps_the_stored_type(repo) -> None:
    key = _create(repo, "Ribes nigrum", KcPlantType.BERRY)
    edited = repo.get_or_raise(key)
    edited.kc_plant_type = None
    repo.update(key, edited)
    assert repo.get_or_raise(key).kc_plant_type is KcPlantType.BERRY


def test_cleared_removes_the_type_and_nothing_else(repo) -> None:
    key = _create(repo, "Ribes uva-crispa", KcPlantType.BERRY)
    edited = repo.get_or_raise(key)
    edited.kc_plant_type = None
    edited.default_crop_coefficient_kc = None  # not named in ``cleared``: stays as stored
    returned = repo.update(key, edited, cleared=("kc_plant_type",))
    assert returned.kc_plant_type is None
    assert repo.get_or_raise(key).kc_plant_type is None
    assert _stored(repo, key).get("kc_plant_type") is None
    assert repo.get_or_raise(key).default_crop_coefficient_kc == 0.7


def test_a_cleared_type_can_be_set_again(repo) -> None:
    key = _create(repo, "Rubus idaeus", KcPlantType.BERRY)
    edited = repo.get_or_raise(key)
    edited.kc_plant_type = None
    repo.update(key, edited, cleared=("kc_plant_type",))
    again = repo.get_or_raise(key)
    again.kc_plant_type = KcPlantType.SHRUB
    repo.update(key, again)
    assert repo.get_or_raise(key).kc_plant_type is KcPlantType.SHRUB


def test_clearing_a_field_that_holds_a_value_is_refused(repo) -> None:
    key = _create(repo, "Rubus fruticosus", KcPlantType.BERRY)
    with pytest.raises(ValueError, match="kc_plant_type"):
        repo.update(key, repo.get_or_raise(key), cleared=("kc_plant_type",))


def test_clearing_an_unknown_field_is_refused(repo) -> None:
    key = _create(repo, "Sambucus nigra", None)
    with pytest.raises(AttributeError):
        repo.update(key, repo.get_or_raise(key), cleared=("no_such_field",))
