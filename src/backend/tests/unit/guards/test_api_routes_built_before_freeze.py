"""Behavioral regression guard for #3168: FastAPI route schemas must build before freeze_time."""

from __future__ import annotations

import datetime as dt
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from freezegun import freeze_time

BACKEND_ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Full backend app import requires Linux Pango/GTK libraries for WeasyPrint",
)
def test_bed_rotation_api_passes_standalone_with_autouse_freeze_time() -> None:
    """Running test_bed_rotation_api.py alone must not fail Pydantic date schema generation."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/api/test_bed_rotation_api.py", "-v"],
        cwd=BACKEND_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        f"Standalone test_bed_rotation_api.py failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )


def test_openapi_prebuild_protects_date_query_param_under_freeze_time() -> None:
    """Building app.openapi() before freeze_time caches real datetime.date type adapters."""
    app = FastAPI()

    @app.get("/check-date")
    def check_date(target_date: dt.date) -> dict[str, str]:
        return {"target_date": target_date.isoformat()}

    # Pre-building route schemas before freeze_time matches tests/api/conftest.py (#3168)
    app.openapi()

    with freeze_time("2026-03-15"):
        client = TestClient(app)
        response = client.get("/check-date", params={"target_date": "2026-03-15"})

    assert response.status_code == 200
    assert response.json() == {"target_date": "2026-03-15"}
