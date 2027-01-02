"""Both Compose stacks give the API and the worker one writable place for photos and data exports.

The image runs as a user that cannot create ``/data``. Without the volume every upload ended in a server error.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from app.config.settings import Settings
from tests.support.repo_scripts import find_repo_root

_REPO_ROOT = find_repo_root(Path(__file__).resolve())
if _REPO_ROOT is None:  # pragma: no cover — only outside a full checkout
    pytest.skip("repository root not found", allow_module_level=True)

ROOT = Settings.model_fields["storage_local_fs_root"].default


@pytest.mark.parametrize("name", ["docker-compose.yml", "docker-compose.release.yml", "docker-compose.e2e.yml"])
def test_api_and_worker_share_one_volume(name: str) -> None:
    assert _REPO_ROOT is not None
    stack = yaml.safe_load((_REPO_ROOT / name).read_text(encoding="utf-8"))
    mounts = {
        service: [
            source
            for source, target, *mode in (volume.split(":") for volume in stack["services"][service].get("volumes", []))
            if target == ROOT and mode != ["ro"]
        ]
        for service in ("backend", "celery-worker")
    }
    assert len(mounts["backend"]) == 1, f"{name}: the API cannot write to {ROOT}"
    assert mounts["backend"] == mounts["celery-worker"]
    assert mounts["backend"][0] in stack["volumes"], "a bind mount would belong to root"


def test_the_image_hands_the_volume_to_its_user() -> None:
    assert _REPO_ROOT is not None
    lines = (_REPO_ROOT / "src/backend/Dockerfile").read_text(encoding="utf-8").splitlines()
    instructions = [line for line in lines if not line.lstrip().startswith("#")]
    production = instructions[next(i for i, line in enumerate(instructions) if line.endswith(" AS prod")) :]
    before_user = production[: production.index("USER 1000")]
    assert any({"mkdir", ROOT} <= set(line.split()) for line in before_user)
    assert any({"chown", "1000:1000", ROOT} <= set(line.split()) for line in before_user)
    assert "ENV STORAGE_LOCAL_FS_REQUIRE_MOUNT=true" in before_user
