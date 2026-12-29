"""A seed job with an aborted file is not reported as completed (#3417, NFR-016 S-2).

``plant_info_extended`` loads eight files and isolates each one. Until #3417 it swallowed the abort: the registry logged
``seed_completed`` and recorded no failed job, so a waiting replica also took the run for a complete one.
"""

from __future__ import annotations

import pytest
from structlog.testing import capture_logs

from app.migrations import seed_plant_info_extended as loader
from app.migrations.framework import tracking
from app.migrations.framework.report import SeedFilesAbortedError
from app.migrations.seeds.registry import SeedJob, run_seeds
from tests.unit.migrations.framework.conftest import FakeDatabase

_BROKEN = loader.YAML_FILES[2]


@pytest.fixture
def seeded(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The files the loader was asked to seed; one of them aborts."""
    files: list[str] = []

    def _seed(filename: str) -> None:
        files.append(filename)
        if filename == _BROKEN:
            raise KeyError("vpd_target_kpa")

    monkeypatch.setattr(loader, "_seed_yaml_file", _seed)
    return files


def test_the_job_names_the_aborted_file_after_seeding_the_others(seeded: list[str]) -> None:
    with capture_logs() as logs, pytest.raises(SeedFilesAbortedError, match=_BROKEN) as raised:
        loader.run_seed_plant_info_extended()

    assert raised.value.files == [_BROKEN]
    assert seeded == loader.YAML_FILES
    assert [e["files"] for e in logs if e["event"] == "seed_files_aborted"] == [[_BROKEN]]


def test_a_missing_file_is_an_aborted_file(monkeypatch: pytest.MonkeyPatch) -> None:
    def _missing(filename: str) -> None:
        raise FileNotFoundError(filename)

    monkeypatch.setattr(loader, "_seed_yaml_file", _missing)

    with pytest.raises(SeedFilesAbortedError) as raised:
        loader.run_seed_plant_info_extended()

    assert raised.value.files == loader.YAML_FILES


def test_the_registry_records_the_job_as_failed_and_goes_on(seeded: list[str]) -> None:
    db = FakeDatabase()
    later: list[str] = []
    jobs = [
        SeedJob("plant_info_extended", lambda _db: loader.run_seed_plant_info_extended()),
        SeedJob("later", lambda _db: later.append("ran")),
    ]

    with capture_logs() as logs:
        run_seeds(db, jobs=jobs)

    outcome = {e["seed"]: e["event"] for e in logs if e["event"] in ("seed_completed", "seed_failed")}
    assert outcome == {"plant_info_extended": "seed_failed", "later": "seed_completed"}
    assert later == ["ran"]
    marker = tracking.seed_run_marker(db)
    assert marker is not None
    assert marker["failed_jobs"] == ["plant_info_extended"]


def test_a_run_without_an_aborted_file_is_completed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loader, "_seed_yaml_file", lambda _filename: None)

    loader.run_seed_plant_info_extended()
