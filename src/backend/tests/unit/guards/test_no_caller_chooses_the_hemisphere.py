"""No caller chooses the hemisphere of a seasonal care computation (#3201).

REQ-022 reads the hemisphere of the winter watering period from the plant's own
site. Until #3201 the care reminder service passed a literal ``"north"`` in three
places, the print service in a fourth, the watering forecast relied on the engine
default, and the dashboard route took the value from the request — one value for
a whole tenant. The behaviour is pinned in
``tests/unit/domain/services/test_care_hemisphere_from_site.py``; this guard
refuses the class in the layers above the engines:

* a ``"north"`` / ``"south"`` literal handed to a call — positional or by keyword
  (``_get_interval_days(profile, rt, "north")`` was the positional form), and
* a ``hemisphere`` parameter that carries a default, i.e. a value a caller may
  leave out and silently get the northern calendar for.

The same value in other clothes is refused as well: the resolver's fallback
constant handed on by name, and a stated hemisphere written into a row — in the
spellings production uses for its rows (``{**row, _ROW_HEMISPHERE: …}`` with a
module constant as key, ``row["hemisphere"] = …``) as well as the plain
``{"hemisphere": "north"}`` literal.

**Leaving the argument out** is the third way to state north, and the one the
watering forecast took: the engines keep ``hemisphere="north"`` defaults. So every
call in ``app/`` of a function that turns a hemisphere into a watering interval
must name one (``HEMISPHERE_CONSUMERS``). Not closed here, and said so:
``calculate_due_date`` / ``should_generate_reminder`` keep their default because
their two callers without a hemisphere never ask for WATERING; removing the engine
defaults altogether is the structural end of this class and a larger change.

Parse tree, not source text: comments and docstrings are no call arguments. The
resolver's own fallback constant is an assignment, not a call argument.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[3] / "app"
#: The layers that orchestrate: they must resolve the hemisphere, never state it.
SCANNED = ("api", "domain/services", "tasks", "mcp_server")
LITERALS = {"north", "south"}

#: ``path::function`` -> why a ``hemisphere`` parameter with a default is tolerated there.
ALLOWED_DEFAULTED_PARAMETERS = {
    # Inert: ``WateringVolumeEngine.suggest_volume`` accepts ``hemisphere`` and never reads it,
    # so the value changes nothing today. Removing the parameter chain (route, service, engine,
    # frontend client) is recorded as a follow-up of #3201, not part of it.
    "api/v1/watering_events/tenant_router.py::suggest_watering_volume": "inert, see above",
    "domain/services/watering_service.py::suggest_volume": "inert, see above",
}
#: The same inert chain declares its default as ``Query(default="north")`` / ``Field(default="north")``:
#: file -> how many literal call arguments it may hold. A count, so a second one in the file is refused.
ALLOWED_LITERAL_ARGUMENTS = {
    "api/v1/watering_events/tenant_router.py": 1,
    "api/v1/watering_events/schemas.py": 1,
}


#: function name -> the positional index its hemisphere sits at. Every call in ``app/`` must fill it.
HEMISPHERE_CONSUMERS = {
    "_get_interval_days": 2,
    "generate_forecast": 4,
    "_next_watering_due_date": None,  # keyword-only
}


def _calls_without_a_hemisphere() -> list[str]:
    found: list[str] = []
    for path in sorted(APP.rglob("*.py")):
        relative = path.relative_to(APP).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)
            if name not in HEMISPHERE_CONSUMERS:
                continue
            index = HEMISPHERE_CONSUMERS[name]
            by_keyword = any(keyword.arg == "hemisphere" for keyword in node.keywords)
            by_position = index is not None and len(node.args) > index
            if not (by_keyword or by_position):
                found.append(f"{relative}:{node.lineno} calls {name}() without a hemisphere")
    return found


def test_every_watering_interval_call_names_a_hemisphere() -> None:
    assert _calls_without_a_hemisphere() == [], "an omitted hemisphere is the engine's default: north"


def test_the_consumer_list_names_live_functions() -> None:
    """A renamed consumer would leave the rule above matching nothing."""
    defined = {
        node.name
        for path in (APP / "domain").rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.FunctionDef)
    }
    assert set(HEMISPHERE_CONSUMERS) <= defined


ROW_KEY = "hemisphere"


def _stated_row_writes(tree: ast.AST) -> list[int]:
    """Lines that write a stated hemisphere under the row key — as a dict entry or a subscript assignment.

    The key is the string itself or a name bound to it in the same module (``_ROW_HEMISPHERE = "hemisphere"``);
    "stated" is any constant, or the resolver's fallback constant by name or attribute.
    """
    key_names = {
        target.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and node.value.value == ROW_KEY
        for target in node.targets
        if isinstance(target, ast.Name)
    }

    def is_key(node: ast.AST | None) -> bool:
        return (isinstance(node, ast.Constant) and node.value == ROW_KEY) or (
            isinstance(node, ast.Name) and node.id in key_names
        )

    def is_stated(node: ast.AST) -> bool:
        return (
            isinstance(node, ast.Constant)
            or (isinstance(node, ast.Name) and node.id == "DEFAULT_HEMISPHERE")
            or (isinstance(node, ast.Attribute) and node.attr == "DEFAULT_HEMISPHERE")
        )

    lines: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            lines += [v.lineno for k, v in zip(node.keys, node.values, strict=True) if is_key(k) and is_stated(v)]
        elif isinstance(node, ast.Assign) and is_stated(node.value):
            lines += [
                node.lineno for target in node.targets if isinstance(target, ast.Subscript) and is_key(target.slice)
            ]
    return lines


def _violations() -> list[str]:
    found: list[str] = []
    for layer in SCANNED:
        for path in sorted((APP / layer).rglob("*.py")):
            relative = path.relative_to(APP).as_posix()
            tree = ast.parse(path.read_text(encoding="utf-8"))
            literals: list[str] = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    arguments = [*node.args, *(keyword.value for keyword in node.keywords)]
                    for argument in arguments:
                        if isinstance(argument, ast.Constant) and argument.value in LITERALS:
                            literals.append(f"{relative}:{argument.lineno} passes the literal {argument.value!r}")
                        elif isinstance(argument, ast.Name) and argument.id == "DEFAULT_HEMISPHERE":
                            found.append(f"{relative}:{argument.lineno} passes the fallback constant")
            found.extend(
                f"{relative}:{line} writes a stated hemisphere into a row" for line in _stated_row_writes(tree)
            )
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    continue
                if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                    positional = [*node.args.posonlyargs, *node.args.args]
                    defaulted = positional[len(positional) - len(node.args.defaults) :]
                    defaulted += [
                        arg
                        for arg, default in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True)
                        if default is not None
                    ]
                    if any(arg.arg == "hemisphere" for arg in defaulted):
                        key = f"{relative}::{node.name}"
                        if key not in ALLOWED_DEFAULTED_PARAMETERS:
                            found.append(f"{relative}:{node.lineno} {node.name}() defaults its hemisphere")
            if len(literals) != ALLOWED_LITERAL_ARGUMENTS.get(relative, 0):
                found.extend(literals or [f"{relative}: allowlisted literal is gone, drop the allowlist entry"])
    return found


def test_no_layer_above_the_engines_states_a_hemisphere() -> None:
    assert _violations() == [], (
        "resolve the hemisphere from the plant's site (app/domain/services/plant_hemisphere.py) "
        "instead of passing or defaulting it"
    )


@pytest.mark.parametrize(
    "source",
    [
        'row = {"hemisphere": "north"}',
        '_ROW_HEMISPHERE = "hemisphere"\nrow = {**row, _ROW_HEMISPHERE: "south"}',
        'row["hemisphere"] = "north"',
        '_ROW_HEMISPHERE = "hemisphere"\nrow[_ROW_HEMISPHERE] = DEFAULT_HEMISPHERE',
        'row = {"hemisphere": plant_hemisphere.DEFAULT_HEMISPHERE}',
    ],
)
def test_the_row_rule_sees_every_spelling_production_writes_rows_in(source: str) -> None:
    """A rule that knew only the dict literal was blind to both spellings the services use (review of #3232)."""
    assert _stated_row_writes(ast.parse(source))


@pytest.mark.parametrize(
    "source",
    [
        '_ROW_HEMISPHERE = "hemisphere"\nrow = {**row, _ROW_HEMISPHERE: self._hemisphere_of(plant, memo)}',
        'row["hemisphere"] = hemisphere_of_placement(source, tenant_key=tenant_key)',
        "hemisphere = plant[_ROW_HEMISPHERE]",
    ],
)
def test_the_row_rule_accepts_a_resolved_hemisphere(source: str) -> None:
    assert _stated_row_writes(ast.parse(source)) == []


def test_the_allowlist_names_only_live_parameters() -> None:
    """A stale allowlist entry would let the parameter come back unnoticed after its removal."""
    live: set[str] = set()
    for key in ALLOWED_DEFAULTED_PARAMETERS:
        relative, function = key.split("::")
        tree = ast.parse((APP / relative).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == function:
                names = {a.arg for a in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]}
                if "hemisphere" in names:
                    live.add(key)
    assert live == set(ALLOWED_DEFAULTED_PARAMETERS)
