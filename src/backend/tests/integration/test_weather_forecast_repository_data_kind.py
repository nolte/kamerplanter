"""Integration test: ``data_kind`` is part of a weather record's identity (F-28 review H1).

The rule lives in the AQL of ``ArangoWeatherForecastRepository._find_existing``: a forecast and
a measurement of the same site, day and source are two documents, and a document written before
REQ-046 (no ``data_kind`` attribute at all) is matched as the ``forecast`` it is. How the server
treats a missing attribute in that filter is what a mocked database cannot show, so it is
measured here.

Run with::

    docker run -d --rm -p 127.0.0.1:8529:8529 -e ARANGO_ROOT_PASSWORD=rootpassword arangodb:3.12
    pytest tests/integration/test_weather_forecast_repository_data_kind.py -v
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from arango import ArangoClient

from app.data_access.arango import collections as col
from app.data_access.arango.weather_forecast_repository import ArangoWeatherForecastRepository
from app.domain.models.weather import WeatherForecast
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the identity filter of the weather-record upsert is the SUT"),
]

_DB_NAME = run_database_name("weather_forecast_data_kind")
DAY = date(2026, 7, 6)
FETCHED = datetime(2026, 7, 6, 6, 0, tzinfo=UTC)


@pytest.fixture
def db():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(_DB_NAME):
        system.delete_database(_DB_NAME)
    system.create_database(_DB_NAME)
    database = client.db(_DB_NAME, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    database.create_collection(col.WEATHER_FORECASTS)
    database.create_collection(col.HAS_FORECAST, edge=True)
    yield database
    system.delete_database(_DB_NAME)


def _record(data_kind: str, **fields: object) -> WeatherForecast:
    return WeatherForecast(
        site_key="s1",
        tenant_key="t1",
        forecast_date=DAY,
        source="ha_weather",
        fetched_at=FETCHED,
        data_kind=data_kind,  # type: ignore[arg-type]
        **fields,  # type: ignore[arg-type]
    )


def _stored(db) -> list[dict]:
    return sorted(db.collection(col.WEATHER_FORECASTS).all(), key=lambda doc: str(doc.get("data_kind")))


def test_a_forecast_and_a_measurement_of_the_same_day_and_source_are_two_records(db) -> None:
    repo = ArangoWeatherForecastRepository(db)

    repo.upsert_daily(_record("forecast", temp_min_c=12.0, temp_max_c=25.0, precipitation_mm=8.0))
    repo.upsert_daily(
        _record(
            "observed",
            temp_max_c=14.0,
            precipitation_mm=3.0,
            precipitation_read_at=FETCHED,
            is_current_conditions=True,
        )
    )

    forecast, observed = _stored(db)
    assert (forecast["data_kind"], forecast["temp_min_c"], forecast["temp_max_c"]) == ("forecast", 12.0, 25.0)
    assert forecast["precipitation_mm"] == 8.0
    assert "precipitation_read_at" not in forecast
    assert forecast["is_current_conditions"] is False
    assert (observed["data_kind"], observed["temp_max_c"], observed["precipitation_mm"]) == ("observed", 14.0, 3.0)
    assert "temp_min_c" not in observed
    assert observed["is_current_conditions"] is True


def test_a_legacy_document_without_a_kind_is_matched_as_the_forecast(db) -> None:
    db.collection(col.WEATHER_FORECASTS).insert(
        {
            "site_key": "s1",
            "tenant_key": "t1",
            "forecast_date": DAY.isoformat(),
            "source": "ha_weather",
            "fetched_at": FETCHED.isoformat(),
            "temp_max_c": 20.0,
        }
    )
    repo = ArangoWeatherForecastRepository(db)

    repo.upsert_daily(_record("forecast", temp_max_c=22.0))
    assert len(_stored(db)) == 1  # updated, not duplicated
    assert _stored(db)[0]["temp_max_c"] == 22.0

    repo.upsert_daily(_record("observed", precipitation_mm=1.0, precipitation_read_at=FETCHED))
    kinds = [doc["data_kind"] for doc in _stored(db)]
    assert kinds == ["forecast", "observed"]  # the measurement did not merge into the legacy forecast


def test_the_morning_read_leaves_the_forecast_of_the_same_source_alone(db) -> None:
    repo = ArangoWeatherForecastRepository(db)
    repo.upsert_daily(_record("forecast", temp_max_c=25.0, precipitation_mm=8.0))
    read_at = datetime(2026, 7, 6, 5, 30, tzinfo=UTC)

    repo.set_precipitation(
        site_key="s1",
        tenant_key="t1",
        forecast_date=DAY,
        source="ha_weather",
        precipitation_mm=0.0,
        read_at=read_at,
        is_current_conditions=True,
    )

    forecast, observed = _stored(db)
    assert forecast["precipitation_mm"] == 8.0
    assert "precipitation_read_at" not in forecast
    assert observed["precipitation_mm"] == 0.0
    assert observed["precipitation_read_at"].startswith("2026-07-06T05:30:00")
