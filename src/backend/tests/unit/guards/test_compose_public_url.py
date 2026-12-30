"""#3425 — the links the Compose stacks hand out lead to a port that answers.

``APP_BASE_URL`` bases the QR codes on printed labels and the iCal subscription
URLs. Neither Compose file passed it, so the setting's development default
(``http://localhost:5173``, the Vite server no Compose stack runs) was printed
on every label, and a value in ``.env`` changed nothing.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

import pytest
import yaml

from tests.support.repo_scripts import find_repo_root

_REPO_ROOT = find_repo_root(Path(__file__).resolve())
if _REPO_ROOT is None:  # pragma: no cover — only outside a full checkout
    pytest.skip("repository root not found", allow_module_level=True)


@pytest.mark.parametrize("name", ["docker-compose.yml", "docker-compose.release.yml"])
def test_app_base_url_is_configurable_and_defaults_to_the_web_ui_port(name: str) -> None:
    assert _REPO_ROOT is not None
    services = yaml.safe_load((_REPO_ROOT / name).read_text(encoding="utf-8"))["services"]
    value = services["backend"]["environment"].get("APP_BASE_URL", "")
    (web_ui,) = services["frontend"]["ports"]

    assert value.startswith("${APP_BASE_URL:-"), value
    default = urlsplit(value.removeprefix("${APP_BASE_URL:-").removesuffix("}"))
    assert default.scheme == "http"
    assert str(default.port) == web_ui.split(":")[-2]
