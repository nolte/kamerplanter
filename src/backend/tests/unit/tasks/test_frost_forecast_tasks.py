"""Unit tests for the Issue #392 ``evaluate_forecast_frost_warnings`` task.

Mocks ``app.common.dependencies`` (imported lazily inside the task body) and
uses the real pure engine (``evaluate_forecast_frost_warning``) plus a real
``NotificationService`` whose channel engine is stubbed — so the R9 dedup logic
(``group_key`` + ``find_notified_user_keys`` top-up) is exercised end-to-end without touching
Redis, channels or the database. Mirrors ``test_weather_tasks.py``.
"""

import asyncio
import sys
from datetime import UTC, datetime, timedelta
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.domain.models.weather import WeatherForecast
from app.domain.services.notification_service import NotificationService


def _sync_run(coro):
    """Drive a coroutine to completion on a throwaway loop.

    Replaces ``asyncio.run`` inside the task so the real async service method is
    exercised without ``asyncio.run`` nulling the thread's current event loop
    (which pollutes later tests in the same session — the reason
    ``test_notification_tasks`` mocks ``asyncio.run`` outright).
    """
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@pytest.fixture
def task_module(monkeypatch):
    mock_deps = ModuleType("app.common.dependencies")
    mock_deps.get_weather_source_config_repo = MagicMock()  # type: ignore[attr-defined]
    mock_deps.get_weather_forecast_repo = MagicMock()  # type: ignore[attr-defined]
    mock_deps.get_site_repo = MagicMock()  # type: ignore[attr-defined]
    mock_deps.get_membership_repo = MagicMock()  # type: ignore[attr-defined]
    mock_deps.get_notification_service = MagicMock()  # type: ignore[attr-defined]
    # #2166 — every tenant here is active (a MagicMock tenant is truthy); the gate has its own test.
    mock_deps.get_tenant_repo = MagicMock()  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "app.common.dependencies", mock_deps)
    monkeypatch.setattr("asyncio.run", _sync_run)

    import app.tasks.frost_forecast_tasks as module

    yield module, mock_deps


def _make_service(notification_repo: MagicMock) -> NotificationService:
    """Real service with a stubbed channel engine (no Redis/channels/DB)."""
    engine = MagicMock()
    engine.notify = AsyncMock(return_value={"status": "delivered"})
    service = NotificationService(
        engine=engine,
        notification_repo=notification_repo,
        preference_repo=MagicMock(),
    )
    return service


def _wire_config_cursor(deps, *, site_key: str = "site1", tenant_key: str = "t1") -> MagicMock:
    config_repo = MagicMock()
    db = MagicMock()
    db.aql.execute.return_value = iter([{"site_key": site_key, "tenant_key": tenant_key}])
    config_repo._db = db
    config_repo._from_doc.side_effect = lambda doc: doc
    deps.get_weather_source_config_repo.return_value = config_repo
    return config_repo


def _site(*, tenant_key: str = "t1", name: str = "Balcony", gps=(52.5, 13.4)) -> SimpleNamespace:
    return SimpleNamespace(tenant_key=tenant_key, name=name, gps_coordinates=gps)


def _forecast(days_ahead: int, temp_min: float | None, *, source: str = "open-meteo") -> WeatherForecast:
    return WeatherForecast(
        site_key="site1",
        tenant_key="t1",
        forecast_date=datetime.now(UTC).date() + timedelta(days=days_ahead),
        temp_min_c=temp_min,
        source=source,
        fetched_at=datetime.now(UTC),
        data_kind="forecast",
    )


class TestEvaluateForecastFrostWarnings:
    def test_noop_when_disabled(self, task_module, monkeypatch):
        module, _deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", False, raising=False)

        result = module.evaluate_forecast_frost_warnings()

        assert result == {"status": "skipped", "reason": "weather_disabled"}

    def test_emits_one_notification_on_in_horizon_frost(self, task_module, monkeypatch):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)

        _wire_config_cursor(deps)
        deps.get_site_repo.return_value.get_site_by_key.return_value = _site()
        deps.get_weather_forecast_repo.return_value.find_by_site.return_value = [_forecast(0, -2.0)]
        deps.get_membership_repo.return_value.list_by_tenant.return_value = [
            SimpleNamespace(user_key="u1", is_active=True),
        ]

        notification_repo = MagicMock()
        notification_repo.find_notified_user_keys.return_value = set()  # nothing sent yet
        service = _make_service(notification_repo)
        deps.get_notification_service.return_value = service

        result = module.evaluate_forecast_frost_warnings()

        assert result["status"] == "ok"
        assert result["notified"] == 1
        service._engine.notify.assert_awaited_once()
        _user, _tenant, notification = service._engine.notify.await_args.args
        assert _tenant == "t1"
        today = datetime.now(UTC).date()
        assert notification.group_key == f"frost-forecast:site1:{today.isoformat()}"
        assert notification.notification_type == "frost_forecast_warning"

    def test_second_run_same_frost_does_not_renotify(self, task_module, monkeypatch):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)

        deps.get_site_repo.return_value.get_site_by_key.return_value = _site()
        deps.get_weather_forecast_repo.return_value.find_by_site.return_value = [_forecast(0, -2.0)]
        deps.get_membership_repo.return_value.list_by_tenant.return_value = [
            SimpleNamespace(user_key="u1", is_active=True),
        ]

        notification_repo = MagicMock()
        # First run: nobody notified yet; second run: u1 already in the set.
        notification_repo.find_notified_user_keys.side_effect = [set(), {"u1"}]
        service = _make_service(notification_repo)
        deps.get_notification_service.return_value = service

        _wire_config_cursor(deps)
        first = module.evaluate_forecast_frost_warnings()
        _wire_config_cursor(deps)  # fresh cursor iterator for the second run
        second = module.evaluate_forecast_frost_warnings()

        assert first["notified"] == 1
        assert second["notified"] == 0
        # Only the first run reached the channel engine.
        assert service._engine.notify.await_count == 1

    def test_new_earlier_frost_date_emits_new_notification(self, task_module, monkeypatch):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)

        deps.get_site_repo.return_value.get_site_by_key.return_value = _site()
        deps.get_membership_repo.return_value.list_by_tenant.return_value = [
            SimpleNamespace(user_key="u1", is_active=True),
        ]

        notification_repo = MagicMock()
        notification_repo.find_notified_user_keys.return_value = set()  # distinct keys, never seen before
        service = _make_service(notification_repo)
        deps.get_notification_service.return_value = service

        # First run: frost tomorrow (today + 1).
        deps.get_weather_forecast_repo.return_value.find_by_site.return_value = [_forecast(1, -1.0)]
        _wire_config_cursor(deps)
        module.evaluate_forecast_frost_warnings()

        # Second run: an earlier frost appears (today) -> new group_key.
        deps.get_weather_forecast_repo.return_value.find_by_site.return_value = [_forecast(0, -3.0)]
        _wire_config_cursor(deps)
        module.evaluate_forecast_frost_warnings()

        assert service._engine.notify.await_count == 2
        today = datetime.now(UTC).date()
        group_keys = {call.args[2].group_key for call in service._engine.notify.await_args_list}
        assert f"frost-forecast:site1:{(today + timedelta(days=1)).isoformat()}" in group_keys
        assert f"frost-forecast:site1:{today.isoformat()}" in group_keys

    def test_no_frost_emits_nothing(self, task_module, monkeypatch):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)

        _wire_config_cursor(deps)
        deps.get_site_repo.return_value.get_site_by_key.return_value = _site()
        deps.get_weather_forecast_repo.return_value.find_by_site.return_value = [_forecast(0, 8.0)]
        deps.get_membership_repo.return_value.list_by_tenant.return_value = [
            SimpleNamespace(user_key="u1", is_active=True),
        ]

        notification_repo = MagicMock()
        notification_repo.find_notified_user_keys.return_value = set()
        service = _make_service(notification_repo)
        deps.get_notification_service.return_value = service

        result = module.evaluate_forecast_frost_warnings()

        assert result["notified"] == 0
        service._engine.notify.assert_not_awaited()
        notification_repo.find_notified_user_keys.assert_not_called()

    def test_empty_forecast_emits_nothing(self, task_module, monkeypatch):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)

        _wire_config_cursor(deps)
        deps.get_site_repo.return_value.get_site_by_key.return_value = _site()
        deps.get_weather_forecast_repo.return_value.find_by_site.return_value = []
        deps.get_membership_repo.return_value.list_by_tenant.return_value = [
            SimpleNamespace(user_key="u1", is_active=True),
        ]

        notification_repo = MagicMock()
        service = _make_service(notification_repo)
        deps.get_notification_service.return_value = service

        result = module.evaluate_forecast_frost_warnings()

        assert result["notified"] == 0
        service._engine.notify.assert_not_awaited()

    def test_skips_site_without_gps(self, task_module, monkeypatch):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)

        _wire_config_cursor(deps)
        deps.get_site_repo.return_value.get_site_by_key.return_value = _site(gps=None)
        forecast_repo = MagicMock()
        deps.get_weather_forecast_repo.return_value = forecast_repo
        service = _make_service(MagicMock())
        deps.get_notification_service.return_value = service

        result = module.evaluate_forecast_frost_warnings()

        assert result == {"status": "ok", "notified": 0, "skipped": 1, "errors": 0}
        forecast_repo.find_by_site.assert_not_called()
        service._engine.notify.assert_not_awaited()

    def test_skips_foreign_tenant_site(self, task_module, monkeypatch):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)

        # config.tenant_key == "t1" but the site belongs to "t2" -> skip, no read.
        _wire_config_cursor(deps, tenant_key="t1")
        deps.get_site_repo.return_value.get_site_by_key.return_value = _site(tenant_key="t2")
        forecast_repo = MagicMock()
        deps.get_weather_forecast_repo.return_value = forecast_repo
        service = _make_service(MagicMock())
        deps.get_notification_service.return_value = service

        result = module.evaluate_forecast_frost_warnings()

        assert result == {"status": "ok", "notified": 0, "skipped": 1, "errors": 0}
        forecast_repo.find_by_site.assert_not_called()
        service._engine.notify.assert_not_awaited()

    def test_tenant_scoped_forecast_read(self, task_module, monkeypatch):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)

        _wire_config_cursor(deps, site_key="site1", tenant_key="t1")
        deps.get_site_repo.return_value.get_site_by_key.return_value = _site(tenant_key="t1")
        forecast_repo = MagicMock()
        forecast_repo.find_by_site.return_value = [_forecast(0, 10.0)]
        deps.get_weather_forecast_repo.return_value = forecast_repo
        deps.get_membership_repo.return_value.list_by_tenant.return_value = []
        service = _make_service(MagicMock())
        deps.get_notification_service.return_value = service

        module.evaluate_forecast_frost_warnings()

        forecast_repo.find_by_site.assert_called_once_with("site1", "t1")

    def test_one_bad_site_does_not_abort_run(self, task_module, monkeypatch):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)

        _wire_config_cursor(deps)
        deps.get_site_repo.return_value.get_site_by_key.side_effect = RuntimeError("boom")
        deps.get_weather_forecast_repo.return_value = MagicMock()
        deps.get_membership_repo.return_value = MagicMock()
        deps.get_notification_service.return_value = _make_service(MagicMock())

        result = module.evaluate_forecast_frost_warnings()

        assert result["status"] == "ok"
        assert result["errors"] == 1
        assert result["notified"] == 0


class TestATenantThatIsNotActiveGetsNoFrostWarning:
    """#2166 — a suspended, pending-deletion or orphaned tenant resolves for nobody; its members get no warning."""

    @pytest.mark.parametrize("status", ["pending_deletion", "suspended", "orphaned"])
    def test_no_warning_for_a_site_of_a_tenant_that_is_not_active(self, task_module, monkeypatch, status):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)
        deps.get_tenant_repo.return_value.get_by_key.return_value = SimpleNamespace(is_active=status == "active")

        _wire_config_cursor(deps)
        deps.get_site_repo.return_value.get_site_by_key.return_value = _site()
        deps.get_weather_forecast_repo.return_value.find_by_site.return_value = [_forecast(0, -2.0)]
        deps.get_membership_repo.return_value.list_by_tenant.return_value = [
            SimpleNamespace(user_key="u1", is_active=True),
        ]
        notification_repo = MagicMock()
        notification_repo.find_notified_user_keys.return_value = set()
        service = _make_service(notification_repo)
        deps.get_notification_service.return_value = service

        result = module.evaluate_forecast_frost_warnings()

        assert result["notified"] == 0
        assert result["skipped"] == 1
        service._engine.notify.assert_not_awaited()


def _bed(key: str, name: str, risk) -> SimpleNamespace:
    from app.domain.models.site import Location, Microclimate, SiteConditions

    conditions = None if risk is None else SiteConditions(microclimate=Microclimate(frost_risk=risk))
    return Location(_key=key, name=name, site_key="site1", area_m2=1.0, site_conditions=conditions)


class TestBedsNamedInTheWarning:
    """WP 8.20 (GP-FR-162): ``high`` always named, ``low`` never, ``normal``/``unknown`` not (per-site warning)."""

    def _run(self, task_module, monkeypatch, beds, forecasts):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)
        _wire_config_cursor(deps)
        deps.get_site_repo.return_value.get_site_by_key.return_value = _site()
        deps.get_site_repo.return_value.get_locations_by_site.return_value = beds
        deps.get_weather_forecast_repo.return_value.find_by_site.return_value = forecasts
        deps.get_membership_repo.return_value.list_by_tenant.return_value = [
            SimpleNamespace(user_key="u1", is_active=True)
        ]
        notification_repo = MagicMock()
        notification_repo.find_notified_user_keys.return_value = set()
        service = _make_service(notification_repo)
        deps.get_notification_service.return_value = service
        result = module.evaluate_forecast_frost_warnings()
        return result, service

    def test_a_high_bed_is_named_and_a_low_bed_is_not(self, task_module, monkeypatch):
        from app.common.enums import FrostRisk

        beds = [
            _bed("b1", "Low bed", FrostRisk.LOW),
            _bed("b2", "High bed", FrostRisk.HIGH),
            _bed("b3", "Normal bed", FrostRisk.NORMAL),
            _bed("b4", "Unknown bed", FrostRisk.UNKNOWN),
            _bed("b5", "No conditions", None),
        ]
        result, service = self._run(task_module, monkeypatch, beds, [_forecast(0, -2.0)])

        assert result["notified"] == 1
        _user, _tenant, notification = service._engine.notify.await_args.args
        assert "High bed" in notification.body
        for absent in ("Low bed", "Normal bed", "Unknown bed", "No conditions"):
            assert absent not in notification.body
        assert notification.data["frost_bed_keys"] == ["b2"]

    def test_no_high_bed_means_the_warning_stays_per_site(self, task_module, monkeypatch):
        from app.common.enums import FrostRisk

        result, service = self._run(
            task_module, monkeypatch, [_bed("b1", "Low bed", FrostRisk.LOW)], [_forecast(0, -2.0)]
        )

        assert result["notified"] == 1
        _user, _tenant, notification = service._engine.notify.await_args.args
        assert "Beds at frost risk" not in notification.body
        assert notification.data["frost_bed_keys"] == []

    def test_a_high_bed_without_a_predicted_frost_triggers_nothing(self, task_module, monkeypatch):
        from app.common.enums import FrostRisk

        result, service = self._run(
            task_module, monkeypatch, [_bed("b1", "High bed", FrostRisk.HIGH)], [_forecast(0, 8.0)]
        )

        assert result["notified"] == 0
        service._engine.notify.assert_not_awaited()

    def test_the_task_and_the_plant_state_use_the_same_verdict_expression(self, task_module, monkeypatch):
        """The trigger runs through ``site_frost_verdict``, the verdict the plant state's reason reads too."""
        from app.domain.services import frost_forecast

        calls: list[int] = []
        real = frost_forecast.evaluate_forecast_frost_warning

        def spy(*args, **kwargs):
            calls.append(1)
            return real(*args, **kwargs)

        monkeypatch.setattr(frost_forecast, "evaluate_forecast_frost_warning", spy)
        self._run(task_module, monkeypatch, [], [_forecast(0, -2.0)])
        assert calls == [1]


def _stored_sensor_mapping_record(temp_min: float) -> WeatherForecast:
    """The record a Home Assistant sensor mapping (mode B) leaves in the store.

    Built by the adapter itself and stamped the way ``fetch_weather_forecasts`` stamps it, so
    this test cannot invent a record shape production never writes (Issue #3258).
    """
    from app.data_access.external.home_assistant_weather_adapter import HomeAssistantWeatherAdapter
    from app.domain.models.weather import HaSensorMapping, WeatherSourceHaConfig

    ha = MagicMock()
    ha.get_state.return_value = {"value": temp_min}
    config = WeatherSourceHaConfig(
        mode="sensor_mapping", sensor_mapping=HaSensorMapping(temp_min_entity="sensor.outdoor_min")
    )
    records = _sync_run(HomeAssistantWeatherAdapter(ha).fetch_daily(latitude=0.0, longitude=0.0, config=config))
    assert len(records) == 1
    record = records[0]
    # The shape the rule is about — if the adapter ever writes something else, this test says so.
    assert (record.temp_min_c, record.data_kind, record.is_current_conditions) == (temp_min, "observed", True)
    # The adapter stamps the site's local day; pinned to the task's UTC ``today`` here so the
    # record sits inside the horizon whatever the wall clock says when the test runs.
    return record.model_copy(
        update={"site_key": "site1", "tenant_key": "t1", "forecast_date": datetime.now(UTC).date()}
    )


class TestCurrentReadingNeverRaisesTheEarlyWarning:
    """Issue #3258 / REQ-046 AC-10 — a measured Home Assistant temperature is no forecast."""

    def _wire(self, deps, forecasts: list[WeatherForecast]) -> NotificationService:
        _wire_config_cursor(deps)
        deps.get_site_repo.return_value.get_site_by_key.return_value = _site()
        deps.get_weather_forecast_repo.return_value.find_by_site.return_value = forecasts
        deps.get_membership_repo.return_value.list_by_tenant.return_value = [
            SimpleNamespace(user_key="u1", is_active=True),
        ]
        notification_repo = MagicMock()
        notification_repo.find_notified_user_keys.return_value = set()
        service = _make_service(notification_repo)
        deps.get_notification_service.return_value = service
        return service

    def test_freezing_sensor_reading_sends_no_frost_forecast_notification(self, task_module, monkeypatch):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)
        service = self._wire(deps, [_stored_sensor_mapping_record(-4.0)])

        result = module.evaluate_forecast_frost_warnings()

        assert result["status"] == "ok"
        assert result["notified"] == 0
        assert result["skipped"] == 1
        service._engine.notify.assert_not_awaited()

    def test_forecast_frost_beside_a_sensor_reading_still_notifies(self, task_module, monkeypatch):
        module, deps = task_module
        monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)
        service = self._wire(deps, [_stored_sensor_mapping_record(8.0), _forecast(1, -2.0)])

        result = module.evaluate_forecast_frost_warnings()

        assert result["notified"] == 1
        _user, _tenant, notification = service._engine.notify.await_args.args
        tomorrow = datetime.now(UTC).date() + timedelta(days=1)
        assert notification.group_key == f"frost-forecast:site1:{tomorrow.isoformat()}"

    def test_site_verdict_of_a_sensor_only_site_is_unknown(self):
        # The plant state and the garden-plan export read the same verdict.
        from app.domain.services.frost_forecast import site_frost_verdict

        verdict = site_frost_verdict([_stored_sensor_mapping_record(-4.0)])

        assert verdict == {"predicted": None, "min_temp": None, "expected_date": None, "source": None}
