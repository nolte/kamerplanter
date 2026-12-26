"""Every reader of the stored weather records decides the record KIND, or is decided.

The ``weather_forecasts`` collection holds more than forecasts: a Home Assistant mapping writes measured
readings (``observed`` / ``is_current_conditions``), a provider may deliver reanalysis. A reader that claims a
prediction from it must keep only the forecasts of a day — :attr:`WeatherForecast.is_daily_forecast` is the
single predicate for that. The measured instance (#3275): ``SeasonSignalResolver._try_live`` took the minimum
temperature of every stored record, so a measured noon reading answered "no frost" for the coming night and a
measured night reading was reported as the predicted frost.

The population is derived, not listed: every function under ``app/`` (migrations and the repository itself
excluded) that calls a read method (:data:`READ_METHODS`) on a receiver whose source names ``weather`` or
``forecast``. A reader passes when it names ``is_daily_forecast``, when it hands the records to a verified
delegate (:data:`DELEGATES` — each delegate's own body must name the predicate or call another delegate), or
when it is on :data:`DECIDED` with the reason it claims no prediction. A :data:`DECIDED` entry that no longer
matches an undecided reader fails, so the list cannot outlive what it excused.

A second clause keeps the population honest: the collection is reached through the repository only. Any
other module that names ``WEATHER_FORECASTS`` or queries ``weather_forecasts`` would be a reader this walk
cannot see, so it must be on :data:`COLLECTION_NAMERS` with its reason. A third clause keeps the receiver
match honest: every name the repository is held under (a parameter annotated ``IWeatherForecastRepository``,
a target of ``get_weather_forecast_repo()``, an attribute such a parameter is stored in) must itself name
``weather`` or ``forecast``. A loader that only returns what it read is a pass-through: its callers are the
readers, not the loader.

Known limit: "decides" means the function names the predicate or calls a delegate somewhere in its body; a
second, unfiltered use of the same records beside it is not detected (pinned in the detector test below) —
except a hand-over to a use in :data:`MIXED_KIND_USES`, which makes the reader undecided whatever else it calls.
That rule sees direct calls only: a module wrapper around such a use (``_pick_weather`` in the irrigation
task) or an aliased import is not followed, so a DECIDED entry for such a reader keeps its reason in prose.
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
#: Read methods of the repository (the interface's ``find_by_site`` and the generic base-repository reads).
READ_METHODS = frozenset({"find_by_site", "get_all", "get_by_key", "find_by_field", "iter_for_tenants", "list_window"})
_AQL_COLLECTION = re.compile(r"\b(?:IN|INTO)\s+weather_forecasts\b")

#: Functions that decide the kind for their caller. Each one is verified below, not trusted.
DELEGATES = frozenset({"site_frost_verdict", "evaluate_forecast_frost_warning", "rain_of_completed_day"})
#: Uses that mix the record kinds on purpose (the F-28 per-day choice takes reanalysis or a measurement when no
#: forecast exists). A reader that hands its records to one of them is undecided even when it also calls a
#: delegate, so that use must be on DECIDED with its reason.
MIXED_KIND_USES = frozenset({"select_daily_weather"})

#: (relative path, function) -> why reading the stored records without the predicate claims no prediction.
DECIDED: dict[tuple[str, str], str] = {
    ("domain/services/environment_snapshot_service.py", "EnvironmentSnapshotService._read_weather_level"): (
        "Reads the current conditions on purpose (is_current_conditions): the diary snapshot records what was "
        "measured at the time of the entry, not a forecast."
    ),
    ("domain/services/sensor_service.py", "SensorService.get_site_weather_forecast"): (
        "The site weather widget: each row is the F-28 per-day choice (select_daily_weather) and carries its "
        "data_kind, so the UI shows a measured or reanalysis day as such; the frost verdict beside it goes "
        "through evaluate_forecast_frost_warning. A display with provenance, no prediction claimed from a "
        "non-forecast record."
    ),
    ("tasks/irrigation_tasks.py", "compute_irrigation_demand"): (
        "F-28 per-day selection in measured_rain_engine.select_daily_weather: rain from a fresh measurement on "
        "purpose; temperature/ET0 from the highest-priority record whose data_kind is not 'observed' (a reanalysis "
        "record counts there), else from the measurement itself. A demand computation, no frost or season "
        "prediction (noted in #3275's class sweep, not this class)."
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
    if any(_called_name(n) in MIXED_KIND_USES for n in nodes):
        return False
    return any(_names_predicate(n) or _calls_delegate(n) for n in nodes)


def _is_record_read(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in READ_METHODS
        and bool(_RECEIVER.search(ast.unparse(node.func.value)))
    )


def _is_pass_through(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Whether the function returns the records it read (directly or in a tuple) — a loader, not a reader."""
    for node in ast.walk(function):
        if isinstance(node, ast.Return) and node.value is not None:
            values = node.value.elts if isinstance(node.value, ast.Tuple) else [node.value]
            if any(_is_record_read(value) for value in values):
                return True
    return False


def _functions(tree: ast.AST) -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    found: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]] = []

    def visit(node: ast.AST, scope: tuple[str, ...]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, (*scope, child.name))
            elif isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                found.append((".".join((*scope, child.name)), child))
                visit(child, (*scope, child.name))
            else:
                visit(child, scope)

    visit(tree, ())
    return found


def _readers(source: str) -> list[tuple[str, bool]]:
    """``(function name, decides the kind)`` for each function that reads the stored weather records.

    A pass-through loader (it returns what it read) is replaced by the functions of the same module that call
    it: they are the ones that use the records. A loader no function of its module calls stays in the
    population as an undecided reader, so it cannot drop out of sight.
    """
    tree = ast.parse(textwrap.dedent(source))
    functions = _functions(tree)
    found: list[tuple[str, bool]] = []
    loaders: set[str] = set()
    for name, function in functions:
        nodes = list(ast.walk(function))
        if not any(_is_record_read(n) for n in nodes):
            continue
        if _is_pass_through(function) and not _decides(nodes):
            loaders.add(function.name)
        else:
            found.append((name, _decides(nodes)))
    qualified = {function.name: name for name, function in functions}
    while loaders:
        callers: set[str] = set()
        called: set[str] = set()
        for name, function in functions:
            if function.name in loaders:
                continue
            nodes = list(ast.walk(function))
            hits = {n for n in loaders if any(_called_name(node) == n for node in nodes)}
            if not hits:
                continue
            called |= hits
            if _is_pass_through_of(function, loaders) and not _decides(nodes):
                callers.add(function.name)
            elif (name, _decides(nodes)) not in found:
                found.append((name, _decides(nodes)))
        # A loader nobody in its module calls stays a reader itself: its users are out of sight.
        found.extend((qualified[n], False) for n in sorted(loaders - called))
        loaders = callers

    outside = [
        n
        for stmt in tree.body
        if not isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
        for n in ast.walk(stmt)
    ]
    if any(_is_record_read(n) for n in outside):
        found.append(("<module>", _decides(outside)))
    return found


def _is_pass_through_of(function: ast.FunctionDef | ast.AsyncFunctionDef, loaders: set[str]) -> bool:
    for node in ast.walk(function):
        if isinstance(node, ast.Return) and node.value is not None:
            values = node.value.elts if isinstance(node.value, ast.Tuple) else [node.value]
            if any(_called_name(value) in loaders for value in values):
                return True
    return False


def _misnamed_holders(source: str) -> list[str]:
    """Names a weather-forecast repository is held under that the receiver match would not see."""
    tree = ast.parse(textwrap.dedent(source))
    holders: list[str] = []
    typed_params: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            if "IWeatherForecastRepository" in ast.unparse(node.annotation):
                typed_params.add(node.arg)
                holders.append(node.arg)
        elif isinstance(node, ast.AnnAssign) and "IWeatherForecastRepository" in ast.unparse(node.annotation):
            holders.append(ast.unparse(node.target))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        from_factory = _called_name(node.value) == "get_weather_forecast_repo"
        from_param = isinstance(node.value, ast.Name) and node.value.id in typed_params
        if from_factory or from_param:
            holders.extend(ast.unparse(target) for target in node.targets)
    return sorted({holder for holder in holders if not _RECEIVER.search(holder)})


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
        f"these functions read the stored weather records ({sorted(READ_METHODS)}) without deciding the record kind: "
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
    # Reached through the pass-through loader _load_site_forecasts, and undecided because its widget rows
    # are the mixed-kind F-28 choice (its DECIDED entry says why).
    assert population[("domain/services/sensor_service.py", "SensorService.get_site_weather_forecast")] is False


def test_a_mixed_kind_use_beside_a_delegate_leaves_the_reader_undecided() -> None:
    source = """
    def reader(repo_weather, site_key):
        records = repo_weather.find_by_site(site_key)
        verdict = evaluate_forecast_frost_warning(records)
        rows = [select_daily_weather(records, day=d) for d in days]
        return verdict, rows
    """
    assert _readers(source) == [("reader", False)]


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


def test_every_repository_holder_is_named_so_the_receiver_match_sees_it() -> None:
    misnamed = sorted((relative, holder) for relative, source in _app_modules() for holder in _misnamed_holders(source))
    assert not misnamed, (
        f"a weather-forecast repository is held under a name the reader guard cannot see: {misnamed}. Name it "
        "after what it holds (weather_forecast_repo, forecast_repo, forecasts) so its reads are found."
    )


def test_the_holder_detector_sees_a_neutral_name() -> None:
    assert _misnamed_holders("def f(repo: IWeatherForecastRepository): pass\n") == ["repo"]
    assert _misnamed_holders("store = get_weather_forecast_repo()\n") == ["store"]
    assert _misnamed_holders(
        "class S:\n    def __init__(self, forecast_repo: IWeatherForecastRepository):\n"
        "        self._store = forecast_repo\n"
    ) == ["self._store"]
    assert _misnamed_holders("forecast_repo = get_weather_forecast_repo()\n") == []


def test_a_loader_hands_its_callers_to_the_population() -> None:
    loader = """
    class S:
        def _load(self, key):
            return self._weather_repo.find_by_site(key, "t"), "UTC"

        def widget(self, key):
            records, _tz = self._load(key)
            return [r.temp_min_c for r in records]

        def verdict(self, key):
            records, _tz = self._load(key)
            return evaluate_forecast_frost_warning(records)
    """
    assert sorted(_readers(loader)) == [("S.verdict", True), ("S.widget", False)]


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
    # Known limit (module docstring): a delegate call beside an unfiltered use still counts as deciding.
    beside = """
    def read(forecast_repo, key):
        records = forecast_repo.find_by_site(key, "t")
        site_frost_verdict(records)
        return min(r.temp_min_c for r in records)
    """
    assert _readers(beside) == [("read", True)]


def test_the_collection_detector_ignores_prose_and_task_names() -> None:
    assert _names_collection("from app.data_access.arango.collections import WEATHER_FORECASTS\n")
    assert _names_collection('Q = """\nFOR f IN weather_forecasts\n  RETURN f\n"""\n')
    assert _names_collection('_delete("weather_forecasts")\n')
    assert not _names_collection('"""Collection ``weather_forecasts`` (REQ-005)."""\n')
    assert not _names_collection('TASK = "app.tasks.weather_tasks.fetch_weather_forecasts"\n')
