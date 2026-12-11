"""F-29 acceptance-8 — ``ArangoSiteRepository.update_site`` writes the capacity default as given, ``None`` included.

The site view is merge mode: a ``None`` is dropped and the stored value would stay, so the lead could never clear
the default. ``update_site`` hands the field to ``_update_doc`` as ``merged`` (written with ``keep_none``); the
service has already decided its final value. The merge itself is ``BaseArangoRepository``'s and pinned there.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from app.data_access.arango.site_repository import ArangoSiteRepository
from app.domain.models.site import Site


@pytest.mark.parametrize("value", [12.5, None], ids=["set", "clear"])
def test_the_default_is_written_as_given(monkeypatch: pytest.MonkeyPatch, value: float | None) -> None:
    repo = ArangoSiteRepository(MagicMock())
    calls: list[dict[str, Any]] = []

    def _update_doc(key: str, model: Site, **options: Any) -> dict[str, Any]:
        calls.append({"key": key, **options})
        return {"_key": key, "name": model.name, "type": model.type.value, "tenant_key": "t1"}

    monkeypatch.setattr(repo, "_update_doc", _update_doc)
    monkeypatch.setattr(repo, "_verify_changed_owned_references", lambda *_: None)

    site = Site(_key="s1", name="Garten", type="outdoor", tenant_key="t1", soil_water_capacity_default_mm_per_dm=value)
    repo.update_site("s1", site)

    assert calls == [{"key": "s1", "merged": {"soil_water_capacity_default_mm_per_dm": value}}]
