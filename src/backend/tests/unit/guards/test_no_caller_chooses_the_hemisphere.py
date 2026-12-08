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

Parse tree, not source text: comments and docstrings are no call arguments. The
engines keep their ``hemisphere`` parameters (pure functions, fed by the service);
the resolver's own fallback constant is an assignment, not a call argument.
"""

from __future__ import annotations

import ast
from pathlib import Path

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
                elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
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
