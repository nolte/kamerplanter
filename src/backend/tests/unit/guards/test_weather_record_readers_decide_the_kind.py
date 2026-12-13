"""Every reader of the stored weather records decides the record KIND, or is decided.

The ``weather_forecasts`` collection holds more than forecasts: a Home Assistant mapping writes measured
readings (``observed`` / ``is_current_conditions``), a provider may deliver reanalysis. A reader that claims a
prediction from it must keep only the forecasts of a day — :attr:`WeatherForecast.is_daily_forecast` is the
single predicate for that. The measured instance (#3275): ``SeasonSignalResolver._try_live`` took the minimum
temperature of every stored record, so a measured noon reading answered "no frost" for the coming night and a
measured night reading was reported as the predicted frost.

The population is derived, not listed: every function under ``app/`` (migrations and the repository itself
excluded) that calls ``<receiver>.find_by_site(...)`` on a receiver whose source names ``weather`` or
``forecast``. A reader passes when it names ``is_daily_forecast``, when it hands the records to a verified
delegate (:data:`DELEGATES` — each delegate's own body must name the predicate or call another delegate), or
when it is on :data:`DECIDED` with the reason it claims no prediction. A :data:`DECIDED` entry that no longer
matches an undecided reader fails, so the list cannot outlive what it excused.

A second clause keeps the population honest: the collection is reached through the repository only. Any
other module that names ``WEATHER_FORECASTS`` or queries ``weather_forecasts`` would be a reader this walk
cannot see, so it must be on :data:`COLLECTION_NAMERS` with its reason.
"""

from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path

APP = Path(__file__).resolve().parents[3] / "app"
REPOSITORY = "data_access/arango/weather_forecast_repository.py"
PREDICATE = "is_daily_forecast"
_RECEIVER = re.compile(r"weather|forecast", re.IGNORECASE)
_AQL_COLLECTION = re.compile(r"\b(?:IN|INTO)\s+weather_forecasts\b")

#: Functions that decide the kind for their caller. Each one is verified below, not trusted.
DELEGATES = frozenset({"site_frost_verdict", "evaluate_forecast_frost_warning"})

#: (relative path, function) -> why reading the stored records without the predicate claims no prediction.
DECIDED: dict[tuple[str, str], str] = {
    ("domain/services/environment_snapshot_service.py", "EnvironmentSnapshotService._read_weather_level"): (
        "Reads the current conditions on purpose (is_current_conditions): the diary snapshot records what was "
        "measured at the time of the entry, not a forecast."
    ),
    ("domain/services/sensor_service.py", "SensorService._load_site_forecasts"): (
        "The weather widget shows every record kind with its data_kind provenance badge (REQ-046 §4.2 / AC-10); "
        "the rows claim no prediction."
    ),
    ("tasks/irrigation_tasks.py", "compute_irrigation_demand"): (
        "F-28 per-day selection in measured_rain_engine.select_daily_weather: rain from a fresh measurement on "
        "purpose, temperature/ET0 from the forecast-kind record, a reanalysis record counts as the base there "
        "(noted in #3275's class sweep, not this class)."
    ),
}

#: Modules besides the repository that may name the collection -> why that is no record reader.
COLLECTION_NAMERS: dict[str, str] = {
    "data_access/arango/collections.py": "Defines the constant, the has_forecast edge target and the index.",
    "data_access/arango/site_repository.py": "Deletes the site's dependent rows with the site; reads no record.",
    "domain/engines/tenant_erasure_engine.py": "Deletes the tenant's rows on erasure; reads no record.",
    "domain/engines/tenant_document_check.py": "Maps the collection to its model for the tenant-key check.",
}


def _called_name(node: ast.AST) -> str | None:
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    return func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None


def _calls_delegate(node: ast.AST) -> bool:
    return _called_name(node) in DELEGATES


def _names_predicate(node: ast.AST) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr == PREDICATE) or (
        isinstance(node, ast.Name) and node.id == PREDICATE
    )


def _decides(nodes: list[ast.AST]) -> bool:
    return any(_names_predicate(n) or _calls_delegate(n) for n in nodes)


def _is_record_read(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "find_by_site"
        and bool(_RECEIVER.search(ast.unparse(node.func.value)))
    )


def _readers(source: str) -> list[tuple[str, bool]]:
    """``(function name, decides the kind)`` for each function that reads the stored weather records."""
    tree = ast.parse(textwrap.dedent(source))
    found: list[tuple[str, bool]] = []

    def visit(node: ast.AST, scope: tuple[str, ...]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, (*scope, child.name))
            elif isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                nodes = list(ast.walk(child))
                if any(_is_record_read(n) for n in nodes):
                    found.append((".".join((*scope, child.name)), _decides(nodes)))
                visit(child, (*scope, child.name))
            else:
                visit(child, scope)

    visit(tree, ())
    outside = [
        n
        for stmt in tree.body
        if not isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
        for n in ast.walk(stmt)
    ]
    if any(_is_record_read(n) for n in outside):
        found.append(("<module>", _decides(outside)))
    return found


def _app_modules() -> list[tuple[str, str]]:
    modules: list[tuple[str, str]] = []
    for path in sorted(APP.rglob("*.py")):
        relative = path.relative_to(APP).as_posix()
        if relative.startswith("migrations/"):
            continue
        modules.append((relative, path.read_text(encoding="utf-8")))
    return modules


def _population() -> dict[tuple[str, str], bool]:
    population: dict[tuple[str, str], bool] = {}
    for relative, source in _app_modules():
        if relative == REPOSITORY:
            continue
        for function, decides in _readers(source):
            population[(relative, function)] = decides
    return population


def _docstrings(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                ids.add(id(body[0].value))
    return ids


def _names_collection(source: str) -> bool:
    tree = ast.parse(textwrap.dedent(source))
    docstrings = _docstrings(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "WEATHER_FORECASTS":
            return True
        if isinstance(node, ast.Attribute) and node.attr == "WEATHER_FORECASTS":
            return True
        if isinstance(node, ast.alias) and node.name == "WEATHER_FORECASTS":
            return True
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings
            and (node.value == "weather_forecasts" or _AQL_COLLECTION.search(node.value))
        ):
            return True
    return False


def test_every_weather_record_reader_decides_the_kind_or_is_decided() -> None:
    missing = sorted(key for key, decides in _population().items() if not decides and key not in DECIDED)
    assert not missing, (
        f"these functions read the stored weather records (find_by_site) without deciding the record kind: "
        f"{missing}. The collection also holds measured readings (observed / is_current_conditions) and reanalysis. "
        "Use WeatherForecast.is_daily_forecast before claiming a prediction, hand the records to one of "
        f"{sorted(DELEGATES)}, or add (file, function) to DECIDED with the reason the reader claims no prediction."
    )


def test_every_decided_entry_still_matches_an_undecided_reader() -> None:
    population = _population()
    stale = sorted(key for key in DECIDED if population.get(key) is not False)
    assert not stale, (
        f"DECIDED entries that no longer name an undecided weather record reader: {stale}. "
        "Remove them (the function was renamed, moved, or now uses WeatherForecast.is_daily_forecast)."
    )


def test_the_derived_population_is_not_vacuous() -> None:
    population = _population()
    # A broken walk must not pass silently: six readers existed when this guard was written (#3275).
    assert len(population) >= 6, f"the AST walk found only {sorted(population)}"
    # The measured instance, now deciding the kind itself.
    assert population[("domain/services/season_signal_resolver.py", "SeasonSignalResolver._try_live")] is True
    # Readers that pass through a delegate.
    assert population[("domain/services/frost_forecast.py", "read_site_frost_verdict")] is True
    assert population[("tasks/frost_forecast_tasks.py", "evaluate_forecast_frost_warnings")] is True


def test_every_delegate_decides_the_kind_itself() -> None:
    bodies: dict[str, list[tuple[str, list[ast.AST]]]] = {name: [] for name in DELEGATES}
    for relative, source in _app_modules():
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name in DELEGATES:
                bodies[node.name].append((relative, list(ast.walk(node))))
    for name, definitions in sorted(bodies.items()):
        assert len(definitions) == 1, f"delegate {name} must be defined exactly once under app/, found {definitions}"
        relative, nodes = definitions[0]
        other_delegate = any(_called_name(n) in DELEGATES - {name} for n in nodes)
        assert any(_names_predicate(n) for n in nodes) or other_delegate, (
            f"delegate {relative}:{name} neither uses WeatherForecast.is_daily_forecast nor calls another "
            f"delegate of {sorted(DELEGATES)}; it can no longer vouch for its callers. Restore the predicate "
            "there or remove it from DELEGATES."
        )


def test_only_the_repository_and_decided_modules_name_the_collection() -> None:
    namers = {relative for relative, source in _app_modules() if _names_collection(source)}
    unexpected = sorted(namers - set(COLLECTION_NAMERS) - {REPOSITORY})
    assert not unexpected, (
        f"these modules name the weather_forecasts collection directly: {unexpected}. A record read there "
        "bypasses the reader guard. Read through IWeatherForecastRepository and use "
        "WeatherForecast.is_daily_forecast, or add the module to COLLECTION_NAMERS with the reason it reads no record."
    )
    stale = sorted(set(COLLECTION_NAMERS) - namers)
    assert not stale, f"COLLECTION_NAMERS entries that no longer name the collection: {stale}"
    assert REPOSITORY in namers, "the repository no longer names the collection; the detector is broken"


def test_the_detector_tells_a_deciding_reader_from_a_blind_one() -> None:
    blind = """
    class R:
        def read(self, site):
            return min(r.temp_min_c for r in self._weather_repo.find_by_site(site.key, site.tenant_key))
    """
    deciding = """
    class R:
        def read(self, site):
            return [r for r in self._weather_repo.find_by_site(site.key, "t") if r.is_daily_forecast]
    """
    delegating = """
    def read(forecast_repo, key):
        return site_frost_verdict(forecast_repo.find_by_site(key, "t"))
    """
    docstring_only = '''
    def read(forecast_repo, key):
        """Uses is_daily_forecast somewhere, it claims."""
        return forecast_repo.find_by_site(key, "t")
    '''
    other_repo = """
    def read(config_repo, key):
        return config_repo.find_by_site(key, "t")
    """
    assert _readers(blind) == [("R.read", False)]
    assert _readers(deciding) == [("R.read", True)]
    assert _readers(delegating) == [("read", True)]
    assert _readers(docstring_only) == [("read", False)]
    assert _readers(other_repo) == []


def test_the_collection_detector_ignores_prose_and_task_names() -> None:
    assert _names_collection("from app.data_access.arango.collections import WEATHER_FORECASTS\n")
    assert _names_collection('Q = """\nFOR f IN weather_forecasts\n  RETURN f\n"""\n')
    assert _names_collection('_delete("weather_forecasts")\n')
    assert not _names_collection('"""Collection ``weather_forecasts`` (REQ-005)."""\n')
    assert not _names_collection('TASK = "app.tasks.weather_tasks.fetch_weather_forecasts"\n')
