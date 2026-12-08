"""SEC-003 — every internal-service HTTP call pins ``follow_redirects=False``.

The backend's clients for the cluster-internal microservices (inference-service,
knowledge-service) dial operator-set URLs (``INFERENCE_SERVICE_URL`` /
``KNOWLEDGE_SERVICE_URL``). httpx already defaults ``follow_redirects=False``, so
this is not a live bug — it pins the safe default so neither a future httpx
default flip nor a new sibling call added without the flag can let a compromised
or misconfigured internal service redirect the authenticated request (it carries
the shared ``internal_service_token``) to another internal host or the cloud
metadata endpoint. The InvenTree and HA clients already pin this via
``pinned_transport`` + ``follow_redirects=False``; those dial *tenant*-set URLs
and need the full address policy, which for a private-by-design internal target
would be inert — so these clients pin the redirect default alone.

The rule, ratcheted here against the #948/#1402 sibling-drift class: in each of
:data:`_MODULES`, every ``httpx.<verb>(...)`` call and every ``httpx.AsyncClient``
/ ``httpx.Client`` construction passes ``follow_redirects=False``.

What this does not see: an httpx call reached through a variable alias or a
helper, and outbound calls in modules outside :data:`_MODULES` — the Celery
reingest in ``app/tasks/ai_tasks.py`` is pinned inline but not scanned here.
"""

from __future__ import annotations

import ast
from pathlib import Path

from tests.support.execution_guards import find_project_root

_EXT = find_project_root(Path(__file__)) / "app" / "data_access" / "external"
_MODULES = [
    _EXT / "inference_service_client.py",
    _EXT / "pest_inference_client.py",
    _EXT / "cv_diagnosis_inference_client.py",
    _EXT / "knowledge_service_client.py",
    _EXT / "knowledge_service_adapter.py",
]
_VERBS = {"get", "post", "put", "patch", "delete", "request", "stream"}
_CLIENTS = {"AsyncClient", "Client"}


def _httpx_attr(node: ast.Call) -> str | None:
    """The httpx verb/constructor this call targets (``httpx.<attr>(...)``), else None."""
    func = node.func
    if (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id == "httpx"
        and (func.attr in _VERBS or func.attr in _CLIENTS)
    ):
        return func.attr
    return None


def _pins_no_redirect(node: ast.Call) -> bool:
    for kw in node.keywords:
        if kw.arg == "follow_redirects":
            return isinstance(kw.value, ast.Constant) and kw.value.value is False
    return False


def test_internal_service_calls_forbid_redirects() -> None:
    offenders: list[str] = []
    checked = 0
    for module in _MODULES:
        tree = ast.parse(module.read_text(encoding="utf-8"), str(module))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and (attr := _httpx_attr(node)):
                checked += 1
                if not _pins_no_redirect(node):
                    offenders.append(f"{module.name}:{node.lineno} httpx.{attr}")
    assert checked >= 25, f"guard looks vacuous: only {checked} httpx calls found in the internal-service clients"
    assert not offenders, "internal-service httpx calls missing follow_redirects=False:\n" + "\n".join(offenders)
