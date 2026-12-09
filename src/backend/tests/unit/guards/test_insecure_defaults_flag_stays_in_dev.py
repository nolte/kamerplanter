"""#3239 — ``ALLOW_INSECURE_DEFAULTS`` stays in the development overlays.

The flag lets the API, the worker and the ML sidecars start on default or missing
secrets — among them the publicly known placeholder ``JWT_SECRET_KEY``, with which
anyone can forge a token for any account. It replaced ``DEBUG`` as the relaxation
precisely so that a production instance switched to debug logging cannot boot on
those defaults. That only holds while no production configuration sets the flag.

Held here over the parsed YAML (every key at any depth, so every container of
every controller): the chart's production ``values.yaml`` does not set the
variable, and no other ``values*.yaml`` than a ``values-dev*.yaml`` overlay sets it
to anything but ``"false"``. The E2E and security-scan compose stacks boot with
real secrets and ``DEBUG=false``; they do not set it either. Templates render the
values, so a value that is absent here is absent from the rendered chart.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

_REPO = Path(__file__).resolve().parents[5]
_CHART = _REPO / "helm" / "kamerplanter"
_FLAG = "ALLOW_INSECURE_DEFAULTS"


def _load(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _flag_values(node: Any) -> Iterator[Any]:
    """Every value the flag is given anywhere in a parsed YAML tree."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == _FLAG:
                yield value
            yield from _flag_values(value)
    elif isinstance(node, list):
        for item in node:
            yield from _flag_values(item)


def test_the_production_values_never_set_the_flag() -> None:
    assert list(_flag_values(_load(_CHART / "values.yaml"))) == [], (
        f"values.yaml sets {_FLAG}; it is for development and CI only (#3239)"
    )


@pytest.mark.parametrize(
    "path",
    sorted(p for p in _CHART.glob("values*.yaml") if not p.name.startswith("values-dev")),
    ids=lambda p: p.name,
)
def test_no_non_dev_values_file_turns_the_flag_on(path: Path) -> None:
    turned_on = [value for value in _flag_values(_load(path)) if str(value).strip().lower() != "false"]
    assert turned_on == [], f"{path.name} sets {_FLAG}={turned_on}; only a values-dev*.yaml overlay may (#3239)"


@pytest.mark.parametrize("name", ["docker-compose.e2e.yml", "docker-compose.security.override.yml"])
def test_the_e2e_and_scan_stacks_boot_without_the_flag(name: str) -> None:
    """They run with real secrets and ``DEBUG=false``: a scan of a relaxed stack would test the wrong thing."""
    assert list(_flag_values(_load(_REPO / name))) == []


def test_the_dev_overlay_sets_the_flag_where_its_secret_carries_no_salts() -> None:
    """The dev kamerplanter-secrets carries neither salt: without the flag the dev backend and worker refuse."""
    controllers = _load(_CHART / "values-dev.yaml")["controllers"]
    for name in ("backend", "celery-worker"):
        env = controllers[name]["containers"]["main"]["env"]
        assert env.get(_FLAG) == "true", f"values-dev.yaml {name} must set {_FLAG} (#3239)"
