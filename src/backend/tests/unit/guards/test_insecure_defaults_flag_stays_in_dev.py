"""#3239 — ``ALLOW_INSECURE_DEFAULTS`` stays in the development configuration.

The flag lets the API, the worker and the ML sidecars start on default or missing
secrets — among them the publicly known placeholder ``JWT_SECRET_KEY``, with which
anyone can forge a token for any account. It replaced ``DEBUG`` as the relaxation
precisely so that a production instance switched to debug logging cannot boot on
those defaults. That only holds while no production configuration sets the flag.

Held here over the parsed YAML, every key at any depth, in the three shapes an
environment takes: a mapping (``ALLOW_INSECURE_DEFAULTS: "true"``), the Kubernetes
list (``- name: ALLOW_INSECURE_DEFAULTS`` / ``value:``) and the compose list
(``- ALLOW_INSECURE_DEFAULTS=true``):

* the chart's production ``values.yaml`` does not set it, and no other
  ``values*.yaml`` than a ``values-dev*.yaml`` overlay sets it to anything but
  ``"false"`` (there are no ``ci/`` values files; a new one is swept by the glob);
* the end-user release stack and the E2E, E2E-CI, scan and reach stacks do not set
  it at all — they boot with real secrets;
* the dev ``docker-compose.yml`` passes it to backend and worker defaulting to
  ``false``, and the dev Helm overlay sets it where its secret carries no salts.

Templates render the values, so a value that is absent here is absent from the
rendered chart.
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
_DEV_COMPOSE_VALUE = "${ALLOW_INSECURE_DEFAULTS:-false}"

#: Stacks that must not pass the flag in any form: they run with real secrets.
_STACKS_WITHOUT_THE_FLAG = (
    "docker-compose.release.yml",
    "docker-compose.e2e.yml",
    "docker-compose.e2e.ci.yml",
    "docker-compose.security.override.yml",
    "docker-compose.reach.yml",
)


class _ComposeLoader(yaml.SafeLoader):
    """Safe loading that reads compose's merge tags (``!override``, ``!reset``) as their plain node."""


def _untagged(loader: yaml.SafeLoader, _suffix: str, node: yaml.Node) -> Any:
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node, deep=True)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_scalar(node)


_ComposeLoader.add_multi_constructor("!", _untagged)


def _load(path: Path) -> Any:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=_ComposeLoader)  # noqa: S506 - a SafeLoader subclass


def _flag_values(node: Any) -> Iterator[Any]:
    """Every value the flag is given anywhere in a parsed YAML tree, in all three environment shapes."""
    if isinstance(node, dict):
        if node.get("name") == _FLAG:
            yield node.get("value")
        for key, value in node.items():
            if key == _FLAG:
                yield value
            yield from _flag_values(value)
    elif isinstance(node, list):
        for item in node:
            if isinstance(item, str):
                name, sep, value = item.partition("=")
                if name.strip() == _FLAG:
                    yield value if sep else None
            else:
                yield from _flag_values(item)


@pytest.mark.parametrize(
    ("tree", "expected"),
    [
        ({"env": {_FLAG: "true"}}, ["true"]),
        ({"env": [{"name": _FLAG, "value": "true"}]}, ["true"]),
        ({"environment": [f"{_FLAG}=true"]}, ["true"]),
        ({"environment": [_FLAG]}, [None]),
        ({"env": {"DEBUG": "true"}, "other": [{"name": "DEBUG", "value": "true"}, "DEBUG=true"]}, []),
    ],
    ids=["mapping", "k8s-list", "compose-list", "compose-list-passthrough", "unrelated"],
)
def test_the_sweep_sees_every_environment_shape(tree: Any, expected: list[Any]) -> None:
    """The measuring tool must know each spelling, or a clean sweep proves nothing."""
    assert list(_flag_values(tree)) == expected


def test_the_production_values_never_set_the_flag() -> None:
    assert list(_flag_values(_load(_CHART / "values.yaml"))) == [], (
        f"values.yaml sets {_FLAG}; it is for development and CI only (#3239)"
    )


@pytest.mark.parametrize(
    "path",
    sorted(p for p in _CHART.rglob("values*.yaml") if not p.name.startswith("values-dev")),
    ids=lambda p: str(p.relative_to(_CHART)),
)
def test_no_non_dev_values_file_turns_the_flag_on(path: Path) -> None:
    turned_on = [value for value in _flag_values(_load(path)) if str(value).strip().lower() != "false"]
    assert turned_on == [], f"{path.name} sets {_FLAG}={turned_on}; only a values-dev*.yaml overlay may (#3239)"


@pytest.mark.parametrize("name", _STACKS_WITHOUT_THE_FLAG)
def test_release_and_test_stacks_do_not_pass_the_flag(name: str) -> None:
    """The release stack is an end-user artifact; the test and scan stacks must test the real gate."""
    assert list(_flag_values(_load(_REPO / name))) == [], f"{name} passes {_FLAG} (#3239)"


def test_the_dev_compose_stack_defaults_the_flag_to_false() -> None:
    services = _load(_REPO / "docker-compose.yml")["services"]
    for name in ("backend", "celery-worker"):
        assert list(_flag_values(services[name])) == [_DEV_COMPOSE_VALUE], name
    assert list(_flag_values(services["celery-beat"])) == []


def test_the_dev_overlay_sets_the_flag_where_its_secret_carries_no_salts() -> None:
    """The dev kamerplanter-secrets carries neither salt: without the flag the dev backend and worker refuse."""
    controllers = _load(_CHART / "values-dev.yaml")["controllers"]
    for name in ("backend", "celery-worker"):
        env = controllers[name]["containers"]["main"]["env"]
        assert env.get(_FLAG) == "true", f"values-dev.yaml {name} must set {_FLAG} (#3239)"
