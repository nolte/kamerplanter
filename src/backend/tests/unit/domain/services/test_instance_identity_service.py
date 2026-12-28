"""The installation's id: stored once, overridden by ``INSTANCE_ID`` (#3400)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from arango.exceptions import DocumentInsertError

from app.common.exceptions import WriteConflictError
from app.data_access.arango import instance_identity_repository as repository_module
from app.data_access.arango.instance_identity_repository import ArangoInstanceIdentityRepository
from app.domain.interfaces.instance_identity_repository import IInstanceIdentityRepository
from app.domain.services.instance_identity_service import InstanceIdentityService


class _MemoryRepository(IInstanceIdentityRepository):
    def __init__(self) -> None:
        self.stored: str | None = None

    def get_or_create(self, candidate: str) -> str:
        self.stored = self.stored or candidate
        return self.stored


def test_the_generated_id_survives_a_restart() -> None:
    repo = _MemoryRepository()

    first = InstanceIdentityService(repo).get_instance_id()

    assert first.startswith("kp-")
    assert InstanceIdentityService(repo).get_instance_id() == first


def test_a_configured_id_wins_and_leaves_the_stored_one_alone() -> None:
    repo = _MemoryRepository()
    own = InstanceIdentityService(repo).get_instance_id()

    assert InstanceIdentityService(repo, configured_id="kp-homelab").get_instance_id() == "kp-homelab"
    assert repo.stored == own


def test_a_configured_id_stores_nothing() -> None:
    repo = _MemoryRepository()

    InstanceIdentityService(repo, configured_id="kp-homelab").get_instance_id()

    assert repo.stored is None


def _insert_error(code: int) -> DocumentInsertError:
    response = MagicMock(error_code=code, error_message="refused", status_code=409, status_text="Conflict")
    return DocumentInsertError(response, MagicMock())


def _repository(monkeypatch: pytest.MonkeyPatch) -> tuple[ArangoInstanceIdentityRepository, MagicMock]:
    monkeypatch.setattr(repository_module, "_RETRY_DELAY_SECONDS", 0)
    db = MagicMock()
    return ArangoInstanceIdentityRepository(db), db.collection.return_value


@pytest.mark.parametrize("code", [1200, 1210])
def test_a_lost_race_returns_the_winners_id(monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    """After a 1200 the winner may still be uncommitted: the first read back finds nothing."""
    repo, collection = _repository(monkeypatch)
    collection.get.side_effect = [None, None, {"_key": "instance_id", "instance_id": "kp-winner"}]
    collection.insert.side_effect = _insert_error(code)

    assert repo.get_or_create("kp-loser") == "kp-winner"


def test_a_conflict_whose_winner_rolled_back_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    repo, collection = _repository(monkeypatch)
    collection.get.return_value = None
    collection.insert.side_effect = [_insert_error(1200), {}]

    assert repo.get_or_create("kp-mine") == "kp-mine"


def test_an_endless_conflict_and_any_other_error_surface(monkeypatch: pytest.MonkeyPatch) -> None:
    repo, collection = _repository(monkeypatch)
    collection.get.return_value = None

    collection.insert.side_effect = _insert_error(1200)
    with pytest.raises(WriteConflictError):
        repo.get_or_create("kp-mine")

    collection.insert.side_effect = _insert_error(11)
    with pytest.raises(DocumentInsertError):
        repo.get_or_create("kp-mine")
