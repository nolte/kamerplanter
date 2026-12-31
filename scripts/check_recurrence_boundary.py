#!/usr/bin/env python3
"""Refuse a cadence advanced outside ``RecurrenceEngine`` (ADR-008 boundary 1, #1061).

Invoked as the pre-commit hook ``recurrence-boundary`` in the required ``static`` job,
directly, or through ``task check:recurrence-boundary``::

    python3 scripts/check_recurrence_boundary.py                 # gate mode
    python3 scripts/check_recurrence_boundary.py --inventory     # never red, full list
    python3 scripts/check_recurrence_boundary.py --list          # also name justified sites
    python3 scripts/check_recurrence_boundary.py --json          # machine-readable

**What it measures.** ADR-008 boundary 1: ``RecurrenceEngine`` is the only place
that answers *"when is the next time"*, and the canonical cadence format is the
iCal ``RRULE`` (REQ-015 token). The domain engines stay the **interval
authority** — "every 6 days" is theirs to decide (boundary 2) — but turning that
interval into a date is not. In the ADR's own words: *"Ein zweites
``timedelta(days=...)`` im Service-Code ist ein Defekt, kein Sonderfall."*

The threshold is zero and there is no baseline: feature F-7 moved the last open site
into the engine. Phase 0 counted eleven sites; this version knows more spellings and
found one more in the backend (the day "later" postpones a care reminder to).

Counting definition (the shared vocabulary, F-6 acceptance-1)
-------------------------------------------------------------

A **site** is one of these ways to move a date or datetime:

* ``base ± timedelta(...)``, also ``+=``/``-=``, ``timedelta(days=1) * n``, under an
  import alias, and with the duration behind a name the module binds
  (``step = timedelta(...)``; ``step: timedelta``; ``self._step``; ``td = timedelta``;
  ``step, unit = timedelta(...), "day"``; ``last + (step := timedelta(...))``);
* the same with ``relativedelta``;
* a calendar part computed in place: ``day.replace(month=day.month + n)``,
  ``date(year + 1, month, day)``;
* a day or second count computed in place: ``date.fromordinal(day.toordinal() + n)``,
  ``datetime.fromtimestamp(ts + n)``;
* ``DATE_ADD`` / ``DATE_SUBTRACT`` in an AQL string.

It counts when it carries at least one of three signals:

``cadence_operand``
    The duration is built from a *recurring* quantity: an identifier, attribute
    or string key whose words include one of ``interval``, ``cadence``,
    ``frequency``, ``recurrence``, ``recurring``, ``snooze``, ``repeat``.
    ``timedelta(days=schedule.interval_days)`` is the shape the ADR names.

``occurrence_binding``
    The result is bound to a name that says it is the next one: words including
    ``next``, ``due``, ``upcoming``, ``occurrence`` — ``next_due = …``,
    ``task.due_date = …``, ``due_date=…`` as a keyword argument.

``occurrence_context``
    The enclosing function says so: ``calculate_due_date``,
    ``next_inspection_date``, ``get_next_watering_dates``, ``snooze_reminder``.

A fourth finding needs no signal: ``foreign_rule`` is an import of ``dateutil.rrule``
outside the owner, a second recurrence engine by definition.

What deliberately does **not** count, because the ADR's boundary is cadence and
not arithmetic on dates:

* **Template and clone offsets** — "this task is due N days after the run
  starts" (``timedelta(days=tt.days_offset)``). It answers *when is the first
  one*, not *when is the next one*, and it repeats nothing.
* **TTLs, expiries and retention horizons** — a refresh token, a cache entry, an
  export, an anonymisation deadline. One-shot deadlines, no recurrence.
* **Lookback windows and horizons** — ``now - timedelta(days=30)`` as a query
  cutoff, ``today + timedelta(days=horizon)`` as the end of a forecast range.
* **Durations** — a growth phase's typical length, a Karenz (safety interval), a
  recovery window. These *are* one date derived from another, but nothing about
  them repeats.

None of them counts *by itself*. The scan reads names, not intent: inside a function whose
name says ``next``, ``due``, ``upcoming``, ``occurrence``, ``snooze`` or ``postpone``, a TTL or a
lookback is reported like a cadence and needs the marker described below. So does one bound
to such a name (``due_cutoff = now - timedelta(...)``).

The line between the last group and a real cadence is a judgement, and where the
words happen to collide (``safety_interval_days`` reads as a cadence and is not
one) the answer is written **at the site**, not hidden in this file — see the
escape hatch below. That is deliberate: an exclusion list inside the scanner is a
rule nobody can argue with in review.

The escape hatch
----------------

A site may stand by carrying a justification on its own line, or in the comment
block directly above it::

    # recurrence-owner-ok: a Karenz period is a one-shot waiting time before
    # harvest, not a cadence — nothing recurs, so there is no rule to advance.
    safe_date = applied_at + timedelta(days=period["safety_interval_days"])

The reason is mandatory and must be more than a word, so the hatch cannot be
used as a silencer.

**A justification that no longer sits at a site is itself a finding**
(``stale_justification``). A register that can outlive its debt is how this
repository has been bitten before: the marker is written once, the code is fixed
later, and the pardon stays behind pardoning nothing. The rule is the one
``_KNOWN_OPEN`` in ``tests/unit/migrations/test_substrate_invariants.py``
already applies to seed data — an entry that has healed must be removed.

What this scan cannot see — stated rather than implied
------------------------------------------------------

A silently under-counting scan produces a baseline that looks better than
reality, which is worse than no baseline. The blind spots, all of them
one-directional (they *under*-count, so nothing can fake progress):

* **A duration from elsewhere.** A duration that arrives through an unannotated
  parameter or an import is not recognised; only what the module itself binds or
  annotates as ``timedelta`` is.
* **A number from elsewhere.** ``n = schedule.interval_days`` is followed to
  ``timedelta(days=n)`` inside its own function and the functions nested in it. A number that
  arrives as a parameter, a loop variable (``for n in schedule.intervals``), an attribute
  (``self._n``) or a dictionary entry says only what its own name says.
* **A constructor behind a call**: ``partial(timedelta, days=n)``, ``getattr(dt, "timedelta")``.
* **A cadence behind a helper.** ``self._advance(base, schedule)`` hides the
  arithmetic in a callee this scan attributes to that callee, not to the caller —
  and if the callee's names carry none of the three signals, to nobody.
* **A cadence with anonymous names.** ``base + timedelta(days=n)`` inside a
  function called ``_step`` carries no signal at all and is invisible.
* **Anything outside the scan root** (default ``src/backend/app``). The frontend has a
  guard of its own, ``src/frontend/src/test/guards/recurringDatesComeFromTheServer.test.ts``.

So a green run says that no *known spelling* advances a cadence outside the engine. That
each path gets its date from the engine is pinned by
``tests/unit/domain/engines/test_every_cadence_asks_the_engine.py``.

Modes
-----

* default — **gate**: red when a site carries no reason, or when a reason has
  gone stale.
* ``--inventory`` — never red. Prints the counts and every site with
  ``file:line`` attribution.

Standard library only, no application import, no running stack: the ``static``
job is Python-only, and importing the domain modules would drag in settings and
database clients for a question answerable from the source text.

Traces to ADR-008 (phases 0 and 4) and issue #1061, features F-6 and F-7 (no TC-ID:
a source-tree gate is not a user-facing case).
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

#: Where the backend application code lives, relative to the repository root.
DEFAULT_SCAN_ROOT = "src/backend/app"

#: The owner of boundary 1. Sites inside it are the authority, not a violation.
OWNER_MODULES = ("domain/engines/recurrence_engine.py",)

#: The marker that exempts a site, plus the minimum length of the reason that
#: must follow it. A bare marker is not an exemption.
JUSTIFICATION_MARKER = "# recurrence-owner-ok:"
MIN_JUSTIFICATION_CHARS = 12

#: The duration constructors this scan recognises, under any import alias.
DURATION_CALLS = frozenset({"timedelta", "relativedelta"})

#: Calls that build a date from parts, and the ones that build it from a running count.
CALENDAR_CALLS = frozenset({"date", "datetime"})
COUNT_CALLS = frozenset({"fromordinal", "fromtimestamp", "utcfromtimestamp"})
CALENDAR_PARTS = frozenset({"year", "month", "day"})

#: A shift inside an AQL string, with its arguments.
_AQL_SHIFT = re.compile(r"\bDATE_(?:ADD|SUBTRACT)\s*\(", re.IGNORECASE)

#: What a module must mention for any site to be possible; the others are not parsed, which saves most of the time.
_WORTH_PARSING = re.compile(
    r"timedelta|relativedelta|rrule|fromordinal|fromtimestamp|DATE_ADD|DATE_SUBTRACT"
    r"|\bdate(?:time)?\(|\b(?:year|month|day)\s*=[^=]|" + re.escape(JUSTIFICATION_MARKER),
    re.IGNORECASE,
)

#: Words that make a duration a *cadence* rather than a one-shot offset.
CADENCE_TOKENS = frozenset(
    {"interval", "intervals", "cadence", "frequency", "recurrence", "recurring", "snooze", "repeat"}
)

#: Words that make a name say "this is the next one".
OCCURRENCE_TOKENS = frozenset({"next", "due", "upcoming", "occurrence"})

#: Words that make a function one that computes the next one.
CONTEXT_TOKENS = OCCURRENCE_TOKENS | {"snooze", "postpone"}

#: Signal labels, in report order.
KIND_LABELS = {
    "cadence_operand": "cadence advance (the duration comes from a recurring interval)",
    "occurrence_binding": "cadence advance (the result is bound as the next occurrence)",
    "occurrence_context": "cadence advance (the enclosing function computes a next occurrence)",
    "foreign_rule": "a second recurrence engine (dateutil.rrule imported outside the owner)",
    "stale_justification": "stale exemption (a reason that no longer sits at a site)",
}

_TOKEN_SPLIT = re.compile(r"[^a-z0-9]+")

EXIT_OK = 0
EXIT_DEFECTS = 1
EXIT_USAGE = 2


class RecurrenceBoundaryError(Exception):
    """A usage or environment problem — not a finding about the code."""


@dataclass(frozen=True)
class Site:
    """One cadence advance (or one stale exemption) at one place in the tree."""

    path: Path
    line: int
    kinds: tuple[str, ...]
    function: str
    detail: str
    justification: str | None

    @property
    def justified(self) -> bool:
        return self.justification is not None

    def relative(self) -> str:
        try:
            return str(self.path.relative_to(REPO_ROOT))
        except ValueError:
            return str(self.path)

    def identity(self) -> str:
        """A line-number-free identity, stable across edits above the site.

        The machine-readable report carries it, so two reports can be compared: a site
        that moves down a file is the same site.
        """
        return f"{self.relative()}::{self.function or '<module>'}::{'+'.join(self.kinds)}"


# ── Name plumbing ────────────────────────────────────────────────────────────


def tokens(name: str) -> frozenset[str]:
    """Split a dotted / snake_case / camelCase name into lowercase words.

    ``schedule.interval_days`` → ``{schedule, interval, days}``;
    ``nextDueDate`` → ``{next, due, date}``.
    """
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)
    return frozenset(part for part in _TOKEN_SPLIT.split(spaced.lower()) if part)


def identifier_names(node: ast.AST) -> list[str]:
    """Every identifier-ish string inside an expression.

    Names, attribute labels and string subscripts all carry the vocabulary this
    scan reads — ``period["safety_interval_days"]`` says "interval" exactly as
    loudly as ``schedule.interval_days`` does.
    """
    found: list[str] = []
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            found.append(child.id)
        elif isinstance(child, ast.Attribute):
            found.append(child.attr)
        elif isinstance(child, ast.Constant) and isinstance(child.value, str):
            found.append(child.value)
    return found


def target_name(node: ast.expr) -> str:
    """Render an assignment target as a readable name (``task.due_date``)."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{target_name(node.value)}.{node.attr}".lstrip(".")
    if isinstance(node, ast.Subscript):
        return target_name(node.value)
    return ""


def called_name(node: ast.expr) -> str:
    """The last part of the name *node* calls; empty for anything but a call."""
    if not isinstance(node, ast.Call):
        return ""
    if isinstance(node.func, ast.Name):
        return node.func.id
    return node.func.attr if isinstance(node.func, ast.Attribute) else ""


class Durations:
    """Which expressions of one module are durations, and which words say what they are made of.

    A name counts module-wide: ``step`` bound to a duration in one function makes every ``step`` of the module one.
    That over-reports rather than misses, and a false hit still needs one of the signals. A plain number
    (``n = schedule.interval_days``) counts only where it is visible: in its own function and those inside it.
    """

    def __init__(self, nodes: list[ast.AST], ranges: list[tuple[int, int, str]]) -> None:
        self._constructors = set(DURATION_CALLS)
        #: Name -> the expressions it is bound to; an annotated parameter has none.
        self._bound: dict[str, list[ast.expr]] = {}
        for node in nodes:
            if isinstance(node, ast.ImportFrom):
                self._constructors |= {a.asname for a in node.names if a.asname and a.name in DURATION_CALLS}
            elif isinstance(node, ast.arg) and node.annotation is not None and self._names_a_duration(node.annotation):
                self._bound.setdefault(node.arg, [])
        bindings: list[tuple[str, ast.expr]] = []
        #: Name -> ``(first line, last line, expression)``: where a binding is visible, and what it binds.
        self._visible: dict[str, list[tuple[int, int, ast.expr]]] = {}
        for node in nodes:
            for name, value in self._bindings(node):
                bindings.append((name, value))
                start, end = _innermost_range(ranges, node.lineno)  # type: ignore[attr-defined]
                self._visible.setdefault(name, []).append((start, end, value))
        # A name may be bound to another name, so repeat until nothing is added.
        grew = True
        while grew:
            grew = False
            for name, value in bindings:
                if self._name_of(value) in self._constructors and name not in self._constructors:
                    self._constructors.add(name)
                    grew = True
                if value not in self._bound.get(name, []) and self.is_duration(value):
                    self._bound.setdefault(name, []).append(value)
                    grew = True

    @staticmethod
    def _bindings(node: ast.AST) -> list[tuple[str, ast.expr]]:
        if isinstance(node, ast.Assign):
            targets: list[ast.expr] = list(node.targets)
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            targets = [node.target]
        elif isinstance(node, ast.AugAssign):
            # `m += 1` binds `m` to `m + 1`.
            return Durations._bound_names(node.target, ast.BinOp(node.target, node.op, node.value))
        else:
            return []
        assert node.value is not None
        return [pair for target in targets for pair in Durations._bound_names(target, node.value)]

    @staticmethod
    def _bound_names(target: ast.expr, value: ast.expr) -> list[tuple[str, ast.expr]]:
        """``(name, expression)`` of one target; ``a, b = x, y`` pairs them, ``a, b = f()`` gives both the call."""
        if isinstance(target, (ast.Tuple, ast.List)):
            paired = isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts)
            values = value.elts if paired else [value] * len(target.elts)  # type: ignore[attr-defined]
            return [pair for t, v in zip(target.elts, values, strict=True) for pair in Durations._bound_names(t, v)]
        name = target_name(target).rsplit(".", 1)[-1]
        return [(name, value)] if name else []

    def _names_a_duration(self, annotation: ast.expr) -> bool:
        return any(name in DURATION_CALLS for name in identifier_names(annotation))

    def _name_of(self, node: ast.expr) -> str:
        if isinstance(node, ast.Name):
            return node.id
        return node.attr if isinstance(node, ast.Attribute) else ""

    def is_duration(self, node: ast.expr) -> bool:
        """Whether *node* is a duration: built here, scaled, negated, chosen from two, or a name bound to one."""
        if isinstance(node, ast.Call):
            if called_name(node) in {"min", "max", "abs"}:
                return any(self.is_duration(argument) for argument in node.args)
            return called_name(node) in self._constructors
        if isinstance(node, ast.BinOp):
            if isinstance(node.op, (ast.Add, ast.Sub)):
                return self.is_duration(node.left) and self.is_duration(node.right)
            if isinstance(node.op, ast.Mult):
                return self.is_duration(node.left) or self.is_duration(node.right)
            return isinstance(node.op, (ast.Div, ast.FloorDiv)) and (
                self.is_duration(node.left) and not self.is_duration(node.right)
            )
        if isinstance(node, ast.UnaryOp):
            return self.is_duration(node.operand)
        if isinstance(node, ast.NamedExpr):
            return self.is_duration(node.value)
        if isinstance(node, ast.IfExp):
            return self.is_duration(node.body) or self.is_duration(node.orelse)
        return self._name_of(node) in self._bound

    def behind(self, node: ast.expr, line: int) -> list[ast.expr]:
        """*node* and every expression bound to a plain name in it, as far as it is visible at *line*."""
        found, seen = [node], set()
        for current in found:
            for child in ast.walk(current):
                if isinstance(child, ast.Name) and child.id not in seen:
                    seen.add(child.id)
                    found += [value for start, end, value in self._visible.get(child.id, []) if start <= line <= end]
        return found

    def words(self, node: ast.expr, line: int) -> frozenset[str]:
        """The vocabulary of a duration, that of the expressions behind its names included."""
        found: set[str] = set()
        queue, seen = self.behind(node, line), set()
        while queue:
            current = queue.pop()
            for name in identifier_names(current):
                found |= tokens(name)
                if name in self._bound and name not in seen:
                    seen.add(name)
                    queue.extend(self._bound[name])
        return frozenset(found)


# ── Context maps ─────────────────────────────────────────────────────────────


def function_ranges(nodes: list[ast.AST]) -> list[tuple[int, int, str]]:
    """Every function's ``(start, end, name)``, innermost last after sorting."""
    ranges: list[tuple[int, int, str]] = []
    for node in nodes:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            ranges.append((node.lineno, node.end_lineno or node.lineno, node.name))
    # Narrowest range last, so a linear scan ends on the innermost enclosing one.
    return sorted(ranges, key=lambda entry: entry[1] - entry[0], reverse=True)


def _innermost_range(ranges: list[tuple[int, int, str]], line: int) -> tuple[int, int]:
    """First and last line of the innermost function containing *line*; the whole module without one."""
    return next(((start, end) for start, end, _ in reversed(ranges) if start <= line <= end), (0, sys.maxsize))


def enclosing_function(ranges: list[tuple[int, int, str]], line: int) -> str:
    """The innermost function containing *line*, or an empty string."""
    name = ""
    for start, end, candidate in ranges:
        if start <= line <= end:
            name = candidate
    return name


def binding_map(nodes: list[ast.AST]) -> dict[int, str]:
    """Map every expression node to the name its value is bound to.

    Assignments, annotated assignments, augmented assignments and keyword
    arguments all bind. ``ast.walk`` is breadth-first, so an inner keyword
    binding overwrites the outer assignment it sits inside — which is the
    reading a human gives ``x = Task(due_date=now + timedelta(...))`` too.
    """
    mapping: dict[int, str] = {}
    for node in nodes:
        binding = ""
        value: ast.expr | None = None
        if isinstance(node, ast.Assign):
            binding = next((target_name(t) for t in node.targets if target_name(t)), "")
            value = node.value
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            binding, value = target_name(node.target), node.value
        elif isinstance(node, ast.keyword) and node.arg:
            binding, value = node.arg, node.value
        if not binding or value is None:
            continue
        for sub in ast.walk(value):
            mapping[id(sub)] = binding
    return mapping


# ── Justifications ───────────────────────────────────────────────────────────


def _reason_from(text: str) -> str | None:
    """Extract a non-trivial reason following the marker in one source line."""
    position = text.find(JUSTIFICATION_MARKER)
    if position < 0:
        return None
    reason = text[position + len(JUSTIFICATION_MARKER) :].strip()
    return reason if len(reason) >= MIN_JUSTIFICATION_CHARS else None


def _continuation(lines: list[str], marker_line: int, stop_before: int) -> str:
    """Fold the rest of a marker's comment block into one readable reason.

    A reason worth writing rarely fits on one line, and a register that shows
    only its first clause is a register a reviewer cannot judge. Continuation
    lines are the plain ``#`` comments between the marker and the site.
    """
    parts: list[str] = []
    for index in range(marker_line + 1, stop_before):
        candidate = lines[index - 1].strip()
        # prose-permeable: the marker being read IS a comment — this is the register's own reader, not a claim about
        # code
        if not candidate.startswith("#") or JUSTIFICATION_MARKER in candidate:
            break
        parts.append(candidate.lstrip("#").strip())
    return " ".join(part for part in parts if part)


def justification_for(lines: list[str], line: int) -> tuple[str | None, int | None]:
    """Find the reason exempting the site at 1-based *line*.

    Accepted placements: trailing on the site's own line, or anywhere in the
    contiguous comment block directly above it — the same two placements the
    sibling gates use, because that is where this repository already writes
    "why this one is different".

    Returns:
        The reason and the 1-based line the marker sits on, or ``(None, None)``.
    """
    if 0 < line <= len(lines):
        reason = _reason_from(lines[line - 1])
        if reason:
            return reason, line
    cursor = line - 1
    while cursor >= 1:
        candidate = lines[cursor - 1].strip()
        if not candidate.startswith("#"):
            break
        reason = _reason_from(candidate)
        if reason:
            tail = _continuation(lines, cursor, line)
            return (f"{reason} {tail}".strip() if tail else reason), cursor
        cursor -= 1
    return None, None


# ── The scan ─────────────────────────────────────────────────────────────────


def _computes(node: ast.expr) -> bool:
    """Whether a calendar part or a count is computed in place (``day.month + 1``)."""
    return any(isinstance(sub, ast.BinOp) and isinstance(sub.op, (ast.Add, ast.Sub)) for sub in ast.walk(node))


def _moved_part(node: ast.Call, durations: Durations) -> bool:
    """Whether *node* builds a date from a year, month, day or running count computed there or behind a name."""
    name = called_name(node)
    parts = [keyword.value for keyword in node.keywords if keyword.arg in CALENDAR_PARTS]
    if name in CALENDAR_CALLS:
        parts += node.args[:3]
    elif name in COUNT_CALLS:
        parts += node.args[:1]
    elif name != "replace":
        return False
    return any(_computes(source) for part in parts for source in durations.behind(part, node.lineno))


def _aql_words(text: str) -> frozenset[str]:
    """The words in the arguments of every ``DATE_ADD``/``DATE_SUBTRACT`` in *text*; empty without one."""
    found: set[str] = set()
    for match in _AQL_SHIFT.finditer(text):
        depth, end = 1, match.end()
        while end < len(text) and depth:
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            end += 1
        found |= tokens(text[match.start() : end])
    return frozenset(found)


def _strings(tree: ast.Module) -> list[tuple[int, str]]:
    """Every string that is not a docstring as ``(line of its statement, text)``, f-strings as one text."""
    found: list[tuple[int, str]] = []

    def visit(node: ast.AST, line: int) -> None:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            return
        if isinstance(node, ast.stmt):
            line = node.lineno
        if isinstance(node, ast.JoinedStr):
            # A placeholder keeps its names: `{interval}` says "interval" as loudly as `@interval` does.
            parts = [
                str(part.value) if isinstance(part, ast.Constant) else f" {' '.join(identifier_names(part))} "
                for part in node.values
            ]
            found.append((line, "".join(parts)))
            return
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.append((line, node.value))
        for child in ast.iter_child_nodes(node):
            visit(child, line)

    visit(tree, 1)
    return found


def _shifts(
    tree: ast.Module, nodes: list[ast.AST], ranges: list[tuple[int, int, str]]
) -> list[tuple[int, frozenset[str], str]]:
    """Every moved date in the module as ``(line, words of what it is moved by, binding)``."""
    bindings = binding_map(nodes)
    durations = Durations(nodes, ranges)
    found: list[tuple[int, frozenset[str], str]] = []
    for node in nodes:
        if isinstance(node, ast.AugAssign):
            if (
                isinstance(node.op, (ast.Add, ast.Sub))
                and durations.is_duration(node.value)
                and not durations.is_duration(node.target)
            ):
                found.append((node.lineno, durations.words(node.value, node.lineno), target_name(node.target)))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            for side, other in ((node.right, node.left), (node.left, node.right)):
                if durations.is_duration(side) and not durations.is_duration(other):
                    found.append((node.lineno, durations.words(side, node.lineno), bindings.get(id(node), "")))
                    break
        elif isinstance(node, ast.Call) and _moved_part(node, durations):
            found.append((node.lineno, durations.words(node, node.lineno), bindings.get(id(node), "")))
    for line, text in _strings(tree):
        if _AQL_SHIFT.search(text):
            # The variable holding a query says nothing about the date inside it.
            found.append((line, _aql_words(text), ""))
    return found


def _foreign_rules(nodes: list[ast.AST]) -> list[int]:
    """The lines that import ``dateutil.rrule``."""
    lines = []
    for node in nodes:
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or "", *(f"{node.module}.{alias.name}" for alias in node.names)]
        else:
            continue
        if "dateutil.rrule" in modules:
            lines.append(node.lineno)
    return lines


def scan_source(path: Path, source: str) -> list[Site]:
    """Every cadence advance and stale exemption in one module's source text."""
    if not _WORTH_PARSING.search(source):
        return []
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise RecurrenceBoundaryError(f"cannot parse {path}: {exc}") from exc

    lines = source.splitlines()
    nodes = list(ast.walk(tree))
    ranges = function_ranges(nodes)
    sites: list[Site] = []
    claimed: set[int] = set()

    def add(line: int, kinds: tuple[str, ...], reason: str | None) -> None:
        detail = lines[line - 1].strip() if 0 < line <= len(lines) else ""
        sites.append(Site(path, line, kinds, enclosing_function(ranges, line), detail, reason))

    for line, words, binding in _shifts(tree, nodes, ranges):
        kinds: list[str] = []
        if words & CADENCE_TOKENS:
            kinds.append("cadence_operand")
        if binding and tokens(binding) & OCCURRENCE_TOKENS:
            kinds.append("occurrence_binding")
        if tokens(enclosing_function(ranges, line)) & CONTEXT_TOKENS:
            kinds.append("occurrence_context")
        if not kinds:
            continue
        reason, marker_line = justification_for(lines, line)
        if marker_line is not None:
            claimed.add(marker_line)
        add(line, tuple(kinds), reason)

    # No reason excuses a second engine, so none is looked up.
    for line in _foreign_rules(nodes):
        add(line, ("foreign_rule",), None)

    for index, text in enumerate(lines, start=1):
        if _reason_from(text) is not None and index not in claimed:
            add(index, ("stale_justification",), None)

    return sorted(sites, key=lambda site: (site.line, site.kinds))


def scan_file(path: Path) -> list[Site]:
    """Read and scan one module."""
    try:
        source = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RecurrenceBoundaryError(f"cannot read {path}: {exc}") from exc
    return scan_source(path, source)


def collect(scan_root: Path) -> list[Site]:
    """Every site below *scan_root*, justified or not.

    The owner module is skipped: ``RecurrenceEngine`` *is* the authority, so an
    advance inside it is the rule rather than a breach of it.
    """
    if not scan_root.exists():
        raise RecurrenceBoundaryError(f"scan root does not exist: {scan_root}")
    paths = sorted(path for path in scan_root.rglob("*.py"))
    if not paths:
        raise RecurrenceBoundaryError(f"no Python modules under {scan_root}")
    sites: list[Site] = []
    for path in paths:
        if path.relative_to(scan_root).as_posix() in OWNER_MODULES:
            continue
        sites.extend(scan_file(path))
    return sites


# ── Reporting ────────────────────────────────────────────────────────────────


def _as_json(sites: list[Site]) -> str:
    open_sites = [site for site in sites if not site.justified]
    justified = [site for site in sites if site.justified]
    return json.dumps(
        {
            "boundary": "recurrence",
            "owner": "app.domain.engines.recurrence_engine.RecurrenceEngine",
            "total": len(sites),
            "open": len(open_sites),
            "justified": len(justified),
            "sites": [
                {
                    "file": site.relative(),
                    "line": site.line,
                    "function": site.function,
                    "kinds": list(site.kinds),
                    "identity": site.identity(),
                    "detail": site.detail,
                    "reason": site.justification,
                }
                for site in sites
            ],
        },
        indent=2,
    )


def report(sites: list[Site], *, list_all: bool, as_json: bool, inventory: bool) -> int:
    """Print the outcome and return the process exit code."""
    open_sites = [site for site in sites if not site.justified]
    justified = [site for site in sites if site.justified]

    if as_json:
        print(_as_json(sites))
        return EXIT_OK if inventory or not open_sites else EXIT_DEFECTS

    if inventory:
        print(
            f"check_recurrence_boundary: {len(sites)} cadence advance(s) outside RecurrenceEngine "
            f"— {len(open_sites)} open, {len(justified)} justified.\n"
        )
        for site in sites:
            marker = "    " if site.justified else "  ! "
            print(f"{marker}{site.relative()}:{site.line}  [{'+'.join(site.kinds)}]  in {site.function or '<module>'}")
            print(f"        {site.detail}")
            if site.justification:
                print(f"        reason: {site.justification}")
        print(
            "\nInventory mode never fails. The open number must be zero for the hook to pass.\n"
            "It is a floor, not a census — see this script's docstring for what the scan\n"
            "cannot see."
        )
        return EXIT_OK

    if open_sites:
        print(f"check_recurrence_boundary: {len(open_sites)} cadence advance(s) outside RecurrenceEngine\n")
        for site in open_sites:
            print(f"  {site.relative()}:{site.line}: {KIND_LABELS[site.kinds[0]]}")
            print(f"      in {site.function or '<module>'}: {site.detail}")
        print(
            "\nADR-008 boundary 1: RecurrenceEngine is the only place that turns a cadence\n"
            "into the next date. The domain engine still decides WHAT the interval is; it\n"
            "no longer decides which day that lands on. Express the cadence as an RRULE\n"
            "and advance it with RecurrenceEngine.next_occurrence, or ask for the date with\n"
            "RecurrenceEngine.after_interval / interval_dates — or say, where it stands, why\n"
            "this shift is not a cadence at all:\n"
            "\n"
            f"    {JUSTIFICATION_MARKER} <why nothing here recurs>\n"
            "\n"
            f"The reason is mandatory and must be at least {MIN_JUSTIFICATION_CHARS} characters."
        )
        if any(site.kinds[0] == "stale_justification" for site in open_sites):
            print(
                "\nA stale exemption is a reason that no longer sits at a site: the code was\n"
                "fixed and the pardon stayed behind. Delete it — a register that outlives its\n"
                "debt stops being evidence of anything."
            )
        return EXIT_DEFECTS

    print(f"check_recurrence_boundary: OK — {len(justified)} justified site(s), no unexplained cadence advance.")
    if list_all:
        for site in justified:
            print(f"  {site.relative()}:{site.line} [{'+'.join(site.kinds)}]: {site.justification}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """Run the check.

    Returns:
        0 when every cadence advance carries a reason (or in ``--inventory``
        mode), 1 when at least one does not, 2 on a usage or environment error.
    """
    parser = argparse.ArgumentParser(
        prog="check_recurrence_boundary.py",
        description=(
            "Refuse a cadence advanced outside RecurrenceEngine (ADR-008 boundary 1). A site may stand by carrying a "
            f"'{JUSTIFICATION_MARKER} <reason>' comment."
        ),
    )
    parser.add_argument(
        "--scan-root",
        metavar="PATH",
        default=None,
        help=f"the source tree to scan (default: {DEFAULT_SCAN_ROOT})",
    )
    parser.add_argument(
        "--inventory",
        action="store_true",
        help="report the counts and every site without ever failing",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        dest="list_all",
        help="also name every justified site when the check passes",
    )
    parser.add_argument("--json", action="store_true", help="print the findings as JSON")
    args = parser.parse_args(argv)

    raw = args.scan_root or DEFAULT_SCAN_ROOT
    scan_root = Path(raw) if Path(raw).is_absolute() else REPO_ROOT / raw

    try:
        sites = collect(scan_root)
    except RecurrenceBoundaryError as exc:
        print(f"check_recurrence_boundary: {exc}", file=sys.stderr)
        return EXIT_USAGE

    return report(sites, list_all=args.list_all, as_json=args.json, inventory=args.inventory)


if __name__ == "__main__":
    raise SystemExit(main())
