"""F-42 — the operator's switch: no profile comes back by itself after it was off (REQ-055 §9.5, PS-NFR-010)."""

from __future__ import annotations

import time
from threading import Barrier, Thread

import pytest
from structlog.testing import capture_logs

from app.common import dependencies
from app.common.exceptions import WriteConflictError
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango.public_profile_switch_repository import (
    SWITCH_KEY,
    ArangoPublicProfileSwitchRepository,
)
from app.domain.interfaces.public_profile_switch_repository import IPublicProfileSwitchRepository
from app.domain.services import public_profile_switch
from app.domain.services.public_profile_switch import PublicProfileSwitch
from tests.integration.test_plant_identity_api import database, db  # noqa: F401 - both are fixtures
from tests.support.plant_identity_http import Garden
from tests.support.plant_identity_world import ME, A

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture(autouse=True)
def _never_started(db):  # noqa: F811
    db.collection(col.SYSTEM_META).truncate()


def _switch(db, *, enabled: bool) -> PublicProfileSwitch:  # noqa: F811
    return PublicProfileSwitch(ArangoPublicProfileSwitchRepository(db), enabled=enabled)


def _start(db, *, enabled: bool) -> str | None:  # noqa: F811
    switch = _switch(db, enabled=enabled)
    switch.record_start()
    return switch.period()


def test_before_any_start_recorded_it_nothing_is_shown(db) -> None:  # noqa: F811
    assert _switch(db, enabled=True).period() is None


def test_a_period_lasts_over_restarts_and_ends_with_the_switch(db) -> None:  # noqa: F811
    first = _start(db, enabled=True)
    assert first is not None
    assert _start(db, enabled=True) == first
    assert _start(db, enabled=False) is None
    assert _switch(db, enabled=True).period() is None, "a process from before shows nothing either"
    assert _start(db, enabled=False) is None
    second = _start(db, enabled=True)
    assert second not in (None, first)


def test_processes_that_start_at_once_agree_on_one_period(db) -> None:  # noqa: F811
    together, failed = Barrier(4), []

    def start() -> None:
        together.wait()
        try:
            _switch(db, enabled=True).record_start()
        except Exception as exc:  # noqa: BLE001 - reported below
            failed.append(exc)

    threads = [Thread(target=start) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert failed == []
    period = db.collection(col.SYSTEM_META).get(SWITCH_KEY)["period"]
    assert _start(db, enabled=True) == period


def test_an_instance_that_another_one_switched_off_says_so_once(db) -> None:  # noqa: F811
    public_profile_switch.tell_that_nothing_is_shown.cache_clear()
    _start(db, enabled=True)
    running = _switch(db, enabled=True)

    def warnings() -> list[str]:
        return [line["event"] for line in logs if line["log_level"] == "warning"]

    with capture_logs() as logs:
        running.period()
        _start(db, enabled=False)
        assert not warnings(), "neither a running period nor a switch that is off is worth a warning"
        assert [running.period(), _switch(db, enabled=True).period()] == [None, None]
    assert warnings() == ["public_profiles_on_without_a_period"]


class _Busy(IPublicProfileSwitchRepository):
    """Another instance holds the lock the first ``times`` times."""

    def __init__(self, times: int) -> None:
        self.left, self.recorded = times, []

    def current_period(self) -> str | None:
        return None

    def record(self, *, enabled: bool, new_period: str) -> None:
        if self.left:
            self.left -= 1
            raise WriteConflictError("public_plant_profiles")
        self.recorded.append(enabled)


@pytest.mark.parametrize(("times", "starts"), [(1, True), (2, True), (99, False)])
def test_a_start_waits_for_another_one_but_not_for_ever(monkeypatch, times, starts) -> None:
    waited: list[float] = []
    monkeypatch.setattr(time, "sleep", waited.append)
    repo = _Busy(times)
    switch = PublicProfileSwitch(repo, enabled=True)
    if starts:
        switch.record_start()
        assert (repo.recorded, len(waited)) == ([True], times)
    else:
        with pytest.raises(WriteConflictError):
            switch.record_start()
        assert sum(waited) < 5


@pytest.mark.parametrize(
    ("mode", "setting", "is_on"),
    [
        ("full", None, True),
        ("light", None, False),
        ("light", True, True),
        ("full", False, False),
        ("light", False, False),
    ],
)
def test_light_mode_shows_nothing_until_somebody_turned_it_on(monkeypatch, mode, setting, is_on) -> None:
    monkeypatch.setattr(settings, "kamerplanter_mode", mode)
    monkeypatch.setattr(settings, "social_public_profiles_enabled", setting)
    assert settings.public_profiles_enabled() is is_on


@pytest.mark.parametrize("level", ["unlisted", "public"])
def test_off_and_on_again_shows_no_profile_until_its_garden_chooses(db, monkeypatch, level) -> None:  # noqa: F811
    """Over the service as the application builds it."""
    monkeypatch.setattr(dependencies, "get_db", lambda: db)
    monkeypatch.setattr(settings, "kamerplanter_mode", "full")

    def restarted(enabled: bool) -> Garden:
        monkeypatch.setattr(settings, "social_public_profiles_enabled", enabled)
        dependencies.get_public_profile_switch().record_start()
        return Garden(db, built=dependencies.get_plant_identity_service())

    garden = restarted(True)
    garden.call("POST", "p1")
    assert garden.call("PUT", "p1", "/visibility", visibility=level).json()["effective_visibility"] == level
    assert restarted(True).call("GET", "p1").json()["effective_visibility"] == level
    off = restarted(False).call("GET", "p1").json()
    assert (off["effective_visibility"], off["visibility_restriction"]) == ("internal", "public_profiles_disabled")
    again = restarted(True)
    on = again.call("GET", "p1").json()
    assert (on["effective_visibility"], on["visibility_restriction"]) == ("internal", "not_confirmed")
    assert again.call("PUT", "p1", "/visibility", visibility=level).json()["effective_visibility"] == level


def test_a_profile_from_before_the_update_is_not_shown_by_it(db, monkeypatch) -> None:  # noqa: F811
    """A stored level without a period: written by a version that had no page."""
    monkeypatch.setattr(dependencies, "get_db", lambda: db)
    service = dependencies.get_plant_identity_service()
    created = service.create("p1", {}, tenant_key=A, actor=ME)
    db.collection(col.PLANT_IDENTITIES).update({"_key": created.identity.key, "visibility": "public"})
    monkeypatch.setattr(settings, "social_public_profiles_enabled", True)
    dependencies.get_public_profile_switch().record_start()
    view = dependencies.get_plant_identity_service().get("p1", tenant_key=A)
    assert view.effective_visibility == "internal"
