"""F-29 acceptance-8 — what ``ArangoSiteRepository.update_site`` writes of the soil-water capacity default.

The site view is merge mode: a ``None`` is dropped and the stored value would stay, so the lead could never clear
the default. With ``write_soil_water_capacity_default`` the field goes to ``_update_doc`` as ``merged`` (written with
``keep_none``), ``None`` included: the service has decided its value. Without it the field is **not in the written
document at all** (review L3): a body without the key, the weather-source save and the hardiness resolution must not
write back the value they read over a lead's change made in between. The payload handed to ArangoDB is the contract;
ArangoDB's update leaves an attribute the document does not name alone.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from app.data_access.arango.site_repository import ArangoSiteRepository
from app.domain.models.site import Site

_FIELD = "soil_water_capacity_default_mm_per_dm"


@pytest.fixture
def db() -> MagicMock:
    database = MagicMock()
    database.collection.return_value.update.return_value = {
        "new": {"_key": "s1", "name": "Garten", "type": "outdoor", "tenant_key": "t1", _FIELD: 8.0}
    }
    return database


def _repo(db: MagicMock, monkeypatch: pytest.MonkeyPatch) -> ArangoSiteRepository:
    repo = ArangoSiteRepository(db)
    monkeypatch.setattr(repo, "_verify_changed_owned_references", lambda *_: None)
    return repo


def _payload(db: MagicMock) -> dict[str, Any]:
    return db.collection.return_value.update.call_args.args[0]


def _site(value: float | None) -> Site:
    return Site(_key="s1", name="Garten", type="outdoor", tenant_key="t1", **{_FIELD: value})


@pytest.mark.parametrize("value", [12.5, None], ids=["set", "clear"])
def test_with_the_flag_the_default_is_written_as_given(
    db: MagicMock, monkeypatch: pytest.MonkeyPatch, value: float | None
) -> None:
    _repo(db, monkeypatch).update_site("s1", _site(value), write_soil_water_capacity_default=True)

    payload = _payload(db)
    assert _FIELD in payload and payload[_FIELD] == value


@pytest.mark.parametrize("value", [12.5, None], ids=["value-read", "none-read"])
def test_without_the_flag_the_default_is_not_in_the_written_document(
    db: MagicMock, monkeypatch: pytest.MonkeyPatch, value: float | None
) -> None:
    returned = _repo(db, monkeypatch).update_site("s1", _site(value))

    payload = _payload(db)
    assert _FIELD not in payload
    assert payload["name"] == "Garten" and payload["_key"] == "s1"
    # The answer is the stored document: the value a parallel write left, not the one the caller read.
    assert returned.soil_water_capacity_default_mm_per_dm == 8.0
