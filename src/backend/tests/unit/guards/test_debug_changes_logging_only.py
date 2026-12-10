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
  argument or a subscript (``os.getenv("DEBUG")``, ``os.environ["DEBUG"]``).

Not seen: a ``debug`` value passed on under another name after one of the pinned
reads (``setup_logging`` receives it as a parameter and only picks the level).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[3]
APP_ROOT = BACKEND_ROOT / "app"

#: ``path::enclosing function`` -> what the read changes there. Logging only.
_DECIDED_READS: dict[str, str] = {
    "app/common/rate_limit.py::build_rate_limiter": (
        "silences the rate_limit_storage_counts_per_process warning for a memory:// storage; the storage "
        "and the limits are the same either way — a log line, not a protection"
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
            isinstance(node, ast.Call)
            and any(isinstance(argument, ast.Constant) and argument.value == "DEBUG" for argument in node.args)
        ) or (isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and node.slice.value == "DEBUG")
        if attribute_read or getattr_read or environment_read:
            reads.append((f"{rel}::{owner.get(node, '<module>')}", node.lineno, id(node) in log_level_arguments))
    return reads


def _app_reads() -> list[tuple[str, int, bool]]:
    reads: list[tuple[str, int, bool]] = []
    for path in sorted(APP_ROOT.rglob("*.py")):
        reads += _debug_reads(path.read_text(encoding="utf-8"), path.relative_to(BACKEND_ROOT).as_posix())
    return reads


def test_every_read_of_the_debug_setting_is_the_log_level_or_decided() -> None:
    undecided = [
        f"{site} (line {line})"
        for site, line, is_log_level in _app_reads()
        if not is_log_level and site not in _DECIDED_READS
    ]
    assert not undecided, (
        "settings.debug is read outside setup_logging(...). DEBUG changes logging only (#3246): a "
        "development convenience that weakens a check belongs under settings.allow_insecure_defaults. "
        "A read that only changes what is logged gets an entry in _DECIDED_READS saying so:\n  "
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
