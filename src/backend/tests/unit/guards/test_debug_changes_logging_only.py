"""#3246 — ``DEBUG`` changes logging only; it relaxes no security property.

``settings.debug`` is the switch an operator turns on to diagnose a *production*
instance. Three times it also turned a protection off: the default-secret start
gates (#3239), the OIDC endpoint check (``http`` to loopback, every private
address for a provider-named endpoint) and the console mail adapter, which wrote
password-reset links and step-up codes to the log (#3246). Each was found by
review, after the fact. The dev-only ``ALLOW_INSECURE_DEFAULTS`` owns all three
now.

The class is "a read of the debug setting decides something other than how much
is logged". It cannot be recognised from the expression, so every read is pinned:
a read of the setting is either the argument of ``setup_logging(...)`` — the log
level — or a decided entry of :data:`_DECIDED_READS` saying what it changes. A new
read fails here and is decided by a person, not discovered by a review.

Counted as a read, over the AST of every module under ``app/``:

* ``<anything>.debug`` that is not being called (``logger.debug(...)`` is a call),
  whatever the object is named — an aliased ``settings`` does not escape;
* ``getattr(<anything>, "debug", ...)``;
* the environment variable read around the settings object: ``"DEBUG"`` as an
  argument, a keyword argument or a subscript (``os.getenv("DEBUG")``,
  ``os.environ["DEBUG"]``);
* the log level as a proxy for the setting: ``isEnabledFor(...)``,
  ``getEffectiveLevel()`` and a comparison with ``logging.DEBUG``.

A decided site is pinned with its **count**: a second read in the same function
(``if settings.debug: return NoLimiter()`` next to the silenced warning) is new.
``setup_logging`` receives the value as its parameter ``debug``; the parameter is
pinned too — it is read once, to pick the level
(``test_setup_logging_reads_its_parameter_once_for_the_level``).

Not seen: ``settings.model_dump()["debug"]``, ``vars(settings)["debug"]``,
``operator.attrgetter("debug")`` — spellings nobody writes by accident; and the
ML sidecars (``src/knowledge-service``, ``src/inference-service``), which have no
``debug`` setting since #3239.
"""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[3]
APP_ROOT = BACKEND_ROOT / "app"

#: ``path::enclosing function`` -> (how many reads, what they change there). Logging only.
_DECIDED_READS: dict[str, tuple[int, str]] = {
    "app/common/rate_limit.py::build_rate_limiter": (
        1,
        "silences the rate_limit_storage_counts_per_process warning for a memory:// storage; the storage "
        "and the limits are the same either way — a log line, not a protection",
    ),
}


def _enclosing_functions(tree: ast.AST) -> dict[ast.AST, str]:
    """Every node -> the name of the innermost function around it (``<module>`` outside one)."""
    owner: dict[ast.AST, str] = {}

    def walk(node: ast.AST, name: str) -> None:
        for child in ast.iter_child_nodes(node):
            child_name = child.name if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef) else name
            owner[child] = child_name
            walk(child, child_name)

    walk(tree, "<module>")
    return owner


def _is_setup_logging_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    return (isinstance(func, ast.Name) and func.id == "setup_logging") or (
        isinstance(func, ast.Attribute) and func.attr == "setup_logging"
    )


def _debug_reads(source: str, rel: str) -> list[tuple[str, int, bool]]:
    """(``path::function``, line, is the log level) for every read of the debug setting in *source*."""
    tree = ast.parse(source)
    owner = _enclosing_functions(tree)
    called = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    log_level_arguments = {
        id(argument)
        for node in ast.walk(tree)
        if _is_setup_logging_call(node)
        for argument in [*node.args, *(keyword.value for keyword in node.keywords)]  # type: ignore[attr-defined]
    }
    reads: list[tuple[str, int, bool]] = []
    for node in ast.walk(tree):
        attribute_read = isinstance(node, ast.Attribute) and node.attr == "debug" and id(node) not in called
        getattr_read = (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "getattr"
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value == "debug"
        )
        environment_read = (
            (
                isinstance(node, ast.Call)
                and any(
                    isinstance(argument, ast.Constant) and argument.value == "DEBUG"
                    for argument in [*node.args, *(keyword.value for keyword in node.keywords)]
                )
            )
            or (
                # ``info.data["debug"]`` / ``model_dump()["debug"]`` and ``….get("debug")``: the validator spelling.
                isinstance(node, ast.Subscript)
                and isinstance(node.slice, ast.Constant)
                and node.slice.value in {"DEBUG", "debug"}
            )
            or (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "get"
                and bool(node.args)
                and isinstance(node.args[0], ast.Constant)
                and node.args[0].value == "debug"
            )
        )
        level_proxy_read = (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in {"isEnabledFor", "getEffectiveLevel"}
        ) or (
            isinstance(node, ast.Compare)
            and any(isinstance(side, ast.Attribute) and side.attr == "DEBUG" for side in [node.left, *node.comparators])
        )
        if attribute_read or getattr_read or environment_read or level_proxy_read:
            reads.append((f"{rel}::{owner.get(node, '<module>')}", node.lineno, id(node) in log_level_arguments))
    return reads


def _app_reads() -> list[tuple[str, int, bool]]:
    reads: list[tuple[str, int, bool]] = []
    for path in sorted(APP_ROOT.rglob("*.py")):
        reads += _debug_reads(path.read_text(encoding="utf-8"), path.relative_to(BACKEND_ROOT).as_posix())
    return reads


def test_every_read_of_the_debug_setting_is_the_log_level_or_decided() -> None:
    other_reads = [(site, line) for site, line, is_log_level in _app_reads() if not is_log_level]
    counts = Counter(site for site, _line in other_reads)
    undecided = [
        f"{site} (line {line})"
        for site, line in other_reads
        if site not in _DECIDED_READS or counts[site] != _DECIDED_READS[site][0]
    ]
    assert not undecided, (
        "settings.debug is read outside setup_logging(...). DEBUG changes logging only (#3246): a "
        "development convenience that weakens a check belongs under settings.allow_insecure_defaults. "
        "A read that only changes what is logged gets an entry in _DECIDED_READS saying so, with its count:\n  "
        + "\n  ".join(undecided)
    )


def test_the_sweep_sees_the_reads_it_is_about() -> None:
    """Not vacuous: the log-level reads of API and worker and the decided one are all found."""
    reads = _app_reads()
    log_level_sites = {site for site, _line, is_log_level in reads if is_log_level}
    assert {
        "app/main.py::<module>",
        "app/main.py::lifespan",
        "app/tasks/__init__.py::_configure_worker_logging",
    } <= log_level_sites, sorted(log_level_sites)
    other_sites = {site for site, _line, is_log_level in reads if not is_log_level}
    assert set(_DECIDED_READS) <= other_sites, "a decided read vanished — remove its stale entry"


@pytest.mark.parametrize(
    ("source", "found"),
    [
        pytest.param("if settings.debug:\n    relax()\n", True, id="plain read"),
        pytest.param("if not settings.debug:\n    check()\n", True, id="negated read"),
        pytest.param("ok = allow or settings.debug or trusted\n", True, id="inside a boolean"),
        pytest.param("from app.config.settings import settings as s\nif s.debug:\n    relax()\n", True, id="alias"),
        pytest.param("if get_settings().debug:\n    relax()\n", True, id="through a call"),
        pytest.param("if getattr(settings, 'debug', False):\n    relax()\n", True, id="getattr"),
        pytest.param("import os\nif os.getenv('DEBUG'):\n    relax()\n", True, id="getenv"),
        pytest.param("import os\nif os.environ['DEBUG']:\n    relax()\n", True, id="environ subscript"),
        pytest.param("import os\nif os.environ.get('DEBUG', '') == 'true':\n    relax()\n", True, id="environ.get"),
        pytest.param("import os\nif os.environ.get(key='DEBUG'):\n    relax()\n", True, id="keyword argument"),
        pytest.param("if logger.isEnabledFor(logging.DEBUG):\n    relax()\n", True, id="isEnabledFor"),
        pytest.param("if logging.getLogger().getEffectiveLevel() <= 10:\n    relax()\n", True, id="effective level"),
        pytest.param("if root.level == logging.DEBUG:\n    relax()\n", True, id="level comparison"),
        pytest.param("logger.debug('x', a=1)\n", False, id="a log call is not a read"),
        pytest.param("level = logging.DEBUG\n", False, id="the log level constant"),
        pytest.param("if settings.allow_insecure_defaults:\n    relax()\n", False, id="the dev flag"),
    ],
)
def test_the_sweep_knows_the_spellings_of_a_read(source: str, found: bool) -> None:
    reads = [read for read in _debug_reads(source, "probe.py") if not read[2]]
    assert bool(reads) is found, reads


def test_only_the_argument_of_setup_logging_counts_as_the_log_level() -> None:
    reads = _debug_reads("setup_logging(settings.debug)\nconfigure(settings.debug)\n", "probe.py")
    assert [is_log_level for _site, _line, is_log_level in reads] == [True, False]


def test_a_second_read_at_a_decided_site_is_undecided(monkeypatch: pytest.MonkeyPatch) -> None:
    """Security review of #3246: the entry is not a licence for the whole function."""
    module = __import__(__name__, fromlist=["_app_reads"])
    site = "app/common/rate_limit.py::build_rate_limiter"
    monkeypatch.setattr(module, "_app_reads", lambda: [(site, 500, False), (site, 512, False)])

    with pytest.raises(AssertionError, match="build_rate_limiter"):
        test_every_read_of_the_debug_setting_is_the_log_level_or_decided()


def test_setup_logging_reads_its_parameter_once_for_the_level() -> None:
    """The value travels on as ``setup_logging``'s parameter: there it may only pick the level.

    ``app/config/logging.py`` carries the redaction; ``if debug: <skip a filter>`` would be the
    same defect one call further in, invisible to the attribute sweep.
    """
    tree = ast.parse((APP_ROOT / "config" / "logging.py").read_text(encoding="utf-8"))
    (function,) = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "setup_logging"]
    assert [argument.arg for argument in function.args.args] == ["debug"]
    uses = [n for n in ast.walk(function) if isinstance(n, ast.Name) and n.id == "debug"]
    assert len(uses) == 1, [use.lineno for use in uses]
    (level,) = [
        n
        for n in ast.walk(function)
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "log_level" for t in n.targets)
    ]
    assert isinstance(level.value, ast.IfExp) and level.value.test is uses[0], ast.unparse(level)
    assert ast.unparse(level.value) == "logging.DEBUG if debug else logging.INFO"
