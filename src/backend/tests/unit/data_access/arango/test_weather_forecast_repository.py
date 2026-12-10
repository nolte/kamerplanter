"""Unit tests for ``ArangoWeatherForecastRepository`` (REQ-046).

Solitary unit tests: the injected ``StandardDatabase`` is doubled with
MagicMock. No real ArangoDB connection.
"""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock

import pytest

from app.data_access.arango.weather_forecast_repository import ArangoWeatherForecastRepository
from app.domain.models.weather import WeatherForecast


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def repo(mock_db):
    return ArangoWeatherForecastRepository(mock_db)


def _model(**kwargs) -> WeatherForecast:
    defaults = {
        "site_key": "site1",
        "tenant_key": "tenantA",
        "forecast_date": date(2026, 7, 5),
        "source": "open-meteo",
        "fetched_at": datetime(2026, 7, 5, 6, 0, 0),
    }
    defaults.update(kwargs)
    return WeatherForecast(**defaults)


def _doc(**kwargs) -> dict:
    doc = {
        "_key": "wf1",
        "site_key": "site1",
        "tenant_key": "tenantA",
        "forecast_date": "2026-07-05",
        "source": "open-meteo",
        "fetched_at": "2026-07-05T06:00:00",
    }
    doc.update(kwargs)
    return doc


class TestUpsertDaily:
    def test_insert_when_absent_creates_doc_and_edge(self, repo, mock_db):
        # _find_existing → no match
        mock_db.aql.execute.return_value = iter([])
        coll = mock_db.collection.return_value
        coll.insert.return_value = {"new": _doc()}

        result = repo.upsert_daily(_model())

        assert isinstance(result, WeatherForecast)
        # forecast doc + has_forecast edge
        assert coll.insert.call_count == 2
        edge = coll.insert.call_args_list[1].args[0]
        assert edge["_from"] == "sites/site1"
        assert edge["_to"] == "weather_forecasts/wf1"

    def test_update_when_present_skips_edge(self, repo, mock_db):
        # _find_existing → one match
        mock_db.aql.execute.return_value = iter([_doc()])
        coll = mock_db.collection.return_value
        coll.update.return_value = {"new": _doc(temp_max_c=22.0)}

        result = repo.upsert_daily(_model(temp_max_c=22.0))

        assert result.temp_max_c == 22.0
        coll.update.assert_called_once()
        # No new insert (no duplicate edge) on the idempotent update path.
        coll.insert.assert_not_called()

    def test_find_existing_binds_composite_key(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])
        coll = mock_db.collection.return_value
        coll.insert.return_value = {"new": _doc()}

        repo.upsert_daily(_model())

        bind = mock_db.aql.execute.call_args_list[0].kwargs["bind_vars"]
        assert bind["site_key"] == "site1"
        assert bind["forecast_date"] == "2026-07-05"
        assert bind["source"] == "open-meteo"
        assert bind["tenant_key"] == "tenantA"


class TestFindBySite:
    def test_binds_site_and_tenant(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([_doc()])

        result = repo.find_by_site("site1", "tenantA")

        assert len(result) == 1
        assert isinstance(result[0], WeatherForecast)
        bind = mock_db.aql.execute.call_args.kwargs["bind_vars"]
        assert bind["site_key"] == "site1"
        assert bind["tenant_key"] == "tenantA"


class TestObservedPrecipitationKeepsItsReadTime:
    """F-28 acceptance-5: a fetch whose rain read failed keeps the earlier sum and its read time."""

    def _observed_doc(self, **kwargs) -> dict:
        fields = {
            "source": "ha_weather",
            "data_kind": "observed",
            "precipitation_mm": 4.0,
            "precipitation_read_at": "2026-07-05T06:00:00+00:00",
            "temp_max_c": 14.0,
        }
        fields.update(kwargs)
        return _doc(**fields)

    def test_an_observed_record_without_precipitation_keeps_the_stored_one(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([self._observed_doc()])
        coll = mock_db.collection.return_value
        coll.update.return_value = {"new": self._observed_doc(temp_max_c=19.0)}

        repo.upsert_daily(
            _model(source="ha_weather", data_kind="observed", temp_max_c=19.0, fetched_at=datetime(2026, 7, 5, 12, 0))
        )

        written = coll.update.call_args.args[0]
        assert written["temp_max_c"] == 19.0  # the rest of the record is rewritten
        assert written["precipitation_mm"] == 4.0
        assert written["precipitation_read_at"].startswith("2026-07-05T06:00:00")

    def test_a_forecast_record_is_rewritten_as_before(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([_doc(precipitation_mm=4.0)])
        coll = mock_db.collection.return_value
        coll.update.return_value = {"new": _doc()}

        repo.upsert_daily(_model(temp_max_c=22.0))

        assert "precipitation_read_at" not in coll.update.call_args.args[0]

    def test_a_new_precipitation_replaces_the_old_one(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([self._observed_doc()])
        coll = mock_db.collection.return_value
        coll.update.return_value = {"new": self._observed_doc()}
        read_at = datetime(2026, 7, 5, 12, 0, tzinfo=UTC)

        repo.upsert_daily(
            _model(
                source="ha_weather",
                data_kind="observed",
                precipitation_mm=6.0,
                precipitation_read_at=read_at,
                fetched_at=read_at,
            )
        )

        written = coll.update.call_args.args[0]
        assert written["precipitation_mm"] == 6.0
        assert written["precipitation_read_at"].startswith("2026-07-05T12:00:00")


class TestSetPrecipitation:
    """F-28 acceptance-8: the morning read writes only the precipitation and its read time."""

    def _call(self, repo):
        return repo.set_precipitation(
            site_key="site1",
            tenant_key="tenantA",
            forecast_date=date(2026, 7, 5),
            source="ha_weather",
            precipitation_mm=6.5,
            read_at=datetime(2026, 7, 6, 5, 30, tzinfo=UTC),
            is_current_conditions=False,
        )

    def test_an_existing_record_gets_a_partial_update_of_two_fields(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([_doc(source="ha_weather", data_kind="observed", temp_max_c=21.0)])
        coll = mock_db.collection.return_value
        coll.update.return_value = {"new": _doc(source="ha_weather", precipitation_mm=6.5)}

        self._call(repo)

        coll.update.assert_called_once()
        patch = coll.update.call_args.args[0]
        assert set(patch) == {"_key", "precipitation_mm", "precipitation_read_at", "updated_at"}
        assert patch["precipitation_mm"] == 6.5
        assert patch["precipitation_read_at"].startswith("2026-07-06T05:30:00")
        coll.insert.assert_not_called()

    def test_a_missing_record_is_created_with_the_precipitation_alone(self, repo, mock_db):
        mock_db.aql.execute.return_value = iter([])
        coll = mock_db.collection.return_value
        coll.insert.return_value = {"new": _doc(source="ha_weather")}

        self._call(repo)

        created = coll.insert.call_args_list[0].args[0]
        assert created["precipitation_mm"] == 6.5
        assert created["data_kind"] == "observed"
        assert created["source"] == "ha_weather"
        assert created["forecast_date"] == "2026-07-05"
        for field in ("temp_min_c", "temp_max_c", "humidity_percent", "wind_speed_kmh"):
            assert field not in created
        # The has_forecast edge, as on every first insert.
        assert coll.insert.call_count == 2
