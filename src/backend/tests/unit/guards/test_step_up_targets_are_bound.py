"""#1884 — every step-up call names the target its act acts on, and only a targeted act names one.

The defect class: a guard whose decision input is narrower than the act it guards.
The verifier bound a code or re-authentication token to the account and the act,
never to *what* the act acts on, so a factor obtained to verify user A verified
user B, one obtained to unlink provider X unlinked provider Y. The fix makes
``target`` a keyword-only argument without a default on every verifier entry that
binds or checks a factor (``verify``, ``issue_code``, ``admit_reauth``,
``issue_reauth_token``); a missing keyword is a ``TypeError`` at runtime. This guard
is the static half, over every call site in ``app/``:

**Predicate** — a call whose callee attribute is one of those four names on a
receiver whose spelling ends in ``step_up_verifier`` (``self._step_up_verifier``,
``privacy_service._step_up_verifier``). Every such call must

* pass ``target=`` as a keyword;
* where ``action=`` is a string literal: pass a non-``None`` target exactly when
  the act is in :data:`TARGETED_ACTIONS` — a literal ``None`` for a targeted act,
  or a non-``None`` target for an untargeted one, is the drift.

**Spellings this predicate cannot see:** a call through a local alias of the verifier
(``v = self._step_up_verifier; v.verify(...)``), a ``**kwargs`` splat, and an
``action`` held in a variable (the target is then only required to be passed — the
runtime check ``assert_target_bound`` covers the pairing).
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import get_args

from app.domain.services.step_up_service import CODE_PURPOSES, TARGETED_ACTIONS, StepUpAction

APP = Path(__file__).resolve().parents[3] / "app"
_ENTRIES = {"verify", "issue_code", "admit_reauth", "issue_reauth_token"}

#: Call sites measured when this guard was written (#1884) — a change is a signal to
#: read: a new site must bind its target, a vanished one may mean the predicate went blind.
#: 11 at #1884; 13 since #2009 (``TenantService.admin_update_tenant`` / ``admin_remove_membership``);
#: 16 since #2032 (``admin_change_membership_role``, ``change_member_role``, ``remove_member``);
#: 17 since #2106 (``admin_add_membership``).
EXPECTED_CALL_SITES = (
    27  # +2 social_connection_create and _disconnect (F-46: SocialConnectionService, bound to garden and connection);
    # +1 plant_identity_deletion (F-39: PlantIdentityService.delete, bound to the profile);
    # +1 plant_identity_moderation (F-42: PlantProfileModerationService, block and release, bound to the profile);
    # +1 light_mode_takeover (#1855 SEC-003: ModeSwitchService.decide_takeover, bound to the light-mode tenant);
    # +1 tenant_erasure_cancel (#2123); +3 service_account_change (#2137: create, rotate, remove);
    # +1 change_member_scopes (MT-045.2, #2144: the scope change passes tenant_member_role_change, bound to the
    # membership — the credential-change guard counts it as before, now gated instead of classified)
)


def _receiver_spelling(node: ast.expr) -> str:
    if isinstance(node, ast.Attribute):
        return f"{_receiver_spelling(node.value)}.{node.attr}"
    if isinstance(node, ast.Name):
        return node.id
    return ""


def _call_sites() -> list[tuple[str, int, ast.Call]]:
    sites: list[tuple[str, int, ast.Call]] = []
    for path in sorted(APP.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in _ENTRIES
                and _receiver_spelling(node.func.value).endswith("step_up_verifier")
            ):
                sites.append((str(path.relative_to(APP)), node.lineno, node))
    return sites


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def _violations(sites: list[tuple[str, int, ast.Call]]) -> list[str]:
    found: list[str] = []
    for rel, line, call in sites:
        where = f"{rel}:{line} {call.func.attr}"  # type: ignore[attr-defined]
        target = _keyword(call, "target")
        if target is None:
            found.append(f"{where}: passes no target=")
            continue
        action = _keyword(call, "action")
        if isinstance(action, ast.Constant) and isinstance(action.value, str):
            literal_none = isinstance(target, ast.Constant) and target.value is None
            if action.value in TARGETED_ACTIONS and literal_none:
                found.append(f"{where}: targeted act {action.value!r} with target=None")
            if action.value not in TARGETED_ACTIONS and not literal_none:
                found.append(f"{where}: untargeted act {action.value!r} names a target")
    return found


def test_the_sweep_finds_the_call_sites() -> None:
    """The control: a sweep over nothing is green over nothing."""
    sites = _call_sites()
    print(f"step-up call sites: {len(sites)}")  # noqa: T201 - the measured count, read by the reviewer
    for rel, line, call in sites:
        print(f"  {rel}:{line} {call.func.attr}")  # type: ignore[attr-defined]  # noqa: T201
    assert len(sites) == EXPECTED_CALL_SITES, [(rel, line) for rel, line, _ in sites]


def test_the_mail_can_name_every_act() -> None:
    """An act without its words fails with a ``KeyError`` after the code is stored and counted (F-39 review)."""
    acts = set(get_args(StepUpAction.__value__))
    assert set(CODE_PURPOSES) == acts
    assert acts >= TARGETED_ACTIONS


def test_every_call_site_binds_the_target_its_act_needs() -> None:
    violations = _violations(_call_sites())
    assert not violations, "Step-up calls that do not bind their act's target (#1884):\n  " + "\n  ".join(violations)


def test_the_predicate_catches_each_drift_shape() -> None:
    """Falsification on the same expression: each drift shape is reported."""
    source = (
        "class S:\n"
        "    def a(self):\n"
        "        self._step_up_verifier.verify(u, action='admin_account_update', echo_ok=None)\n"
        "    def b(self):\n"
        "        self._step_up_verifier.verify(u, action='tenant_deletion', target=None)\n"
        "    def c(self):\n"
        "        self._step_up_verifier.issue_code(u, action='password_change', target=key)\n"
        "    def d(self):\n"
        "        self._step_up_verifier.verify(u, action='provider_unlink', target=provider_key)\n"
        "    def e(self):\n"
        "        self._step_up_verifier.issue_reauth_token(u, action=action, target=target)\n"
    )
    sites = [
        ("probe.py", node.lineno, node)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in _ENTRIES
        and _receiver_spelling(node.func.value).endswith("step_up_verifier")
    ]
    violations = _violations(sites)

    assert len(sites) == 5
    assert any("probe.py:3" in v and "no target" in v for v in violations)
    assert any("probe.py:5" in v and "with target=None" in v for v in violations)
    assert any("probe.py:7" in v and "names a target" in v for v in violations)
    assert not any("probe.py:9" in v or "probe.py:11" in v for v in violations)


# ── A confirmation is not skipped because of the mode ─────────────────────────

#: Functions in which the step-up runs only under a condition, and the condition.
CONDITIONAL_STEP_UPS = {
    "domain/services/tenant_service.py::admin_update_tenant": "changes_active",
    "domain/services/user_service.py::admin_update_user": "changes_trust",
    # Operator decision 2027-01-01: where nobody signs in, the typed address of the profile is enough (PS-SEC-014).
    "domain/services/plant_identity_service.py::delete": "self._sign_in_required",
    # Where nobody signs in there is no sign-in to confirm; the operator confirms the act in the dialog (REQ-055 §9.5).
    "domain/services/plant_profile_moderation_service.py::_act": "self._sign_in_required",
    # PS-SEC-014: the account of a single plant needs no step-up, that of the whole garden does.
    "domain/services/social_connection_service.py::authorize_link": "scope == SocialConnectionScope.TENANT",
    "domain/services/social_connection_service.py::disconnect": "connection.scope == SocialConnectionScope.TENANT",
}
#: The ones that do so because of the mode.
ASK_FOR_THE_MODE = {
    "domain/services/plant_identity_service.py::delete",
    "domain/services/plant_profile_moderation_service.py::_act",
}
#: How a function could ask for the mode of the installation.
_MODE = {"kamerplanter_mode", "light_mode", "_light_mode", "is_light_mode", "sign_in_required", "_sign_in_required"}


def _names(node: ast.AST) -> set[str]:
    return {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(node) if isinstance(n, _NAMED)}


_NAMED = (ast.Attribute, ast.Name)


def _conditions(source: str) -> dict[str, tuple[str, bool]]:
    """For each function that checks a step-up: the conditions around it, and whether the function asks for the mode."""
    found: dict[str, tuple[str, bool]] = {}

    def visit(function: ast.AST, node: ast.AST, around: tuple[str, ...]) -> None:
        for child in ast.iter_child_nodes(node):
            inner = around
            if isinstance(node, ast.If | ast.IfExp) and child is not node.test:
                inner = (*around, ast.unparse(node.test))
            if (
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Attribute)
                and child.func.attr == "verify"
                and _receiver_spelling(child.func.value).endswith("step_up_verifier")
            ):
                found[function.name] = (" and ".join(inner), bool(_names(function) & _MODE))  # type: ignore[attr-defined]
            visit(function, child, inner)

    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            visit(node, node, ())
    return found


def test_only_acts_on_plant_profiles_ask_for_the_mode() -> None:
    found = {
        f"{path.relative_to(APP)}::{name}": seen
        for path in sorted(APP.rglob("*.py"))
        for name, seen in _conditions(path.read_text(encoding="utf-8")).items()
    }
    assert {name: condition for name, (condition, _) in found.items() if condition} == CONDITIONAL_STEP_UPS
    assert {name for name, (_, mode) in found.items() if mode} == ASK_FOR_THE_MODE
    verifier = (APP / "domain/services/step_up_service.py").read_text(encoding="utf-8")
    assert not _names(ast.parse(verifier)) & _MODE, "the verifier itself would exempt every act"


def test_the_mode_comes_from_the_settings_of_the_server() -> None:
    given = [
        ast.unparse(keyword.value)
        for path in sorted(APP.rglob("*.py"))
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        for keyword in node.keywords
        if keyword.arg == "sign_in_required"
    ]
    assert given == ["settings.kamerplanter_mode != 'light'"] * len(ASK_FOR_THE_MODE)


def test_both_ways_to_skip_a_step_up_are_seen() -> None:
    around = "def f(self):\n    if not self.light_mode:\n        self._step_up_verifier.verify(u)\n"
    before = "def f(self):\n    if self.light_mode:\n        return\n    self._step_up_verifier.verify(u)\n"
    assert _conditions(around) == {"f": ("not self.light_mode", True)}
    assert _conditions(before) == {"f": ("", True)}
