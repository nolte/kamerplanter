"""Whoever skips one unreadable record in a loop also skips it where the read answers it with the 409 (#3496).

The derivation and what it cannot see: :mod:`tests.support.unreadable_record_handlers`. On the code that had just moved
its reads to ``require_owned_document`` it named one place, the nightly watering deferral: one damaged nutrient plan
ended the deferral of every run after it.
"""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from tests.support.keyed_tenant_reads import KeyedReads
from tests.support.unreadable_record_handlers import handlers_the_conflict_passes

_APP = Path(__file__).resolve().parents[3] / "app"


def test_no_handler_of_the_models_error_lets_the_conflict_pass() -> None:
    passed = handlers_the_conflict_passes(KeyedReads(_APP, set()))
    assert not passed, (
        "The call answers an unreadable own record with StoredDocumentInvalidError, the handler around it waits for "
        "pydantic's error: catch both.\n" + "\n".join(passed)
    )


_TREE = {
    "common/stored_documents.py": """
        def owned_or_conflict(read, is_owned, *, entity: str, key: str): ...
    """,
    "domain/interfaces/plan_repository.py": """
        from typing import Protocol

        class IPlanRepository(Protocol):
            def readable(self, key: str) -> str: ...
    """,
    "data_access/arango/plan_repository.py": """
        from app.common.stored_documents import owned_or_conflict

        class ArangoPlanRepository:
            def readable(self, key: str) -> str:
                return owned_or_conflict(lambda: self._docs[key], lambda: True, entity="Plan", key=key)
    """,
}
_SERVICE = """
from pydantic import ValidationError as ModelError

from app.common.exceptions import KamerplanterError, StoredDocumentInvalidError
from app.domain.interfaces.plan_repository import IPlanRepository


class PlanService:
    def __init__(self, plans: IPlanRepository) -> None:
        self._plans = plans

    def _name(self, key: str) -> str:
        return self._plans.readable(key)

    def run(self, keys: list[str]) -> None:
        for key in keys:
            try:
                self._name(key)
            except {caught}:
                continue
"""


@pytest.mark.parametrize(
    ("caught", "is_found"),
    [
        ("ModelError", True),
        ("ValueError", True),
        ("(ModelError, KeyError)", True),
        ("KeyError", False),
        ("(ModelError, StoredDocumentInvalidError)", False),
        ("KamerplanterError", False),
        ("Exception", False),
    ],
)
def test_planted_handlers(tmp_path: Path, caught: str, is_found: bool) -> None:
    for name, source in {**_TREE, "domain/services/plan_service.py": _SERVICE.replace("{caught}", caught)}.items():
        target = tmp_path / "app" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(dedent(source), encoding="utf-8")
    found = handlers_the_conflict_passes(KeyedReads(tmp_path / "app", set()))
    assert found == (["domain.services.plan_service::PlanService.run: self._name"] if is_found else [])
