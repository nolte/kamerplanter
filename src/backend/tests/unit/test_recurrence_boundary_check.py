"""Tests for the recurrence-boundary gate (``scripts/check_recurrence_boundary.py``).

**What is under test.** Two different things, kept apart on purpose:

*The detection logic*, driven against **constructed** trees written into
``tmp_path`` — never against the real ``src/backend/app``. A test asserting
"the tree holds eleven cadence advances" would go red on the next legitimate
refactor and teach nobody anything; what is worth pinning is what the scanner
does with a given input, in both directions.

*The real tree*, at threshold zero: the scanner is a hook of the required ``static`` job, and
a backend-only test run goes red here too. The register of open sites this file carried from
phase 0 on is gone with its last entry (F-7).

**Red first, and the falsification asserts the same expression.** Every
"it stays quiet here" test has a partner that shows the same construct going red
when the one thing that excuses it is removed. A green test next to a rule that
is inert is this repository's most expensive recurring mistake; the only proof
against it is the negative control, on the *same* expression.

Traces to ADR-008 phases 0 and 4 and issue #1061, features F-6 and F-7 (no TC-ID: a source-tree
gate is not a user-facing case).
"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

import pytest
import yaml

from tests.support.repo_scripts import find_repo_root, load_repo_script

checker = load_repo_script("check_recurrence_boundary")


def scan(source: str, name: str = "some_engine.py") -> list:
    """Scan one module's source text as if it were a file called *name*."""
    return checker.scan_source(Path(name), textwrap.dedent(source))


def kinds_at(sites: list) -> set[str]:
    """Every signal reported across *sites*."""
    return {kind for site in sites for kind in site.kinds}


# ── It can fail: the three signals, each on its own ──────────────────────────


class TestItCanFail:
    """A gate nobody has watched fail is a gate nobody knows works."""

    def test_a_cadence_operand_is_reported(self) -> None:
        sites = scan(
            """
            from datetime import timedelta

            def compute(last, schedule):
                return last + timedelta(days=schedule.interval_days)
            """
        )
        assert len(sites) == 1
        assert sites[0].kinds == ("cadence_operand",)
        assert sites[0].function == "compute"
        assert not sites[0].justified

    def test_a_next_occurrence_binding_is_reported(self) -> None:
        sites = scan(
            """
            from datetime import timedelta

            def compute(last, step):
                next_due = last + timedelta(days=step)
                return next_due
            """
        )
        assert kinds_at(sites) == {"occurrence_binding"}

    def test_a_next_occurrence_function_is_reported(self) -> None:
        sites = scan(
            """
            from datetime import timedelta

            def next_watering_date(base, step):
                return base + timedelta(days=step)
            """
        )
        assert kinds_at(sites) == {"occurrence_context"}

    def test_an_augmented_advance_is_reported(self) -> None:
        """``cursor += timedelta(...)`` is the loop form of the same defect."""
        sites = scan(
            """
            from datetime import timedelta

            def walk(start, schedule, end):
                cursor = start
                while cursor < end:
                    cursor += timedelta(days=schedule.interval_days)
                return cursor
            """
        )
        assert len(sites) == 1
        assert "cadence_operand" in sites[0].kinds

    def test_a_cadence_read_from_a_string_key_is_reported(self) -> None:
        """``config["interval_days"]`` says "interval" as loudly as an attribute does."""
        sites = scan(
            """
            from datetime import timedelta

            def compute(last, config):
                return last + timedelta(days=config["interval_days"])
            """
        )
        assert kinds_at(sites) == {"cadence_operand"}


# ── What it must refuse to report ────────────────────────────────────────────


class TestTheQuietSide:
    """A counter that drowns the baseline in legitimate offsets is switched off."""

    def test_a_ttl_is_not_a_cadence(self) -> None:
        sites = scan(
            """
            from datetime import UTC, datetime, timedelta

            def issue_token(hours):
                expires_at = datetime.now(UTC) + timedelta(hours=hours)
                return expires_at
            """
        )
        assert sites == []

    def test_a_lookback_window_is_not_a_cadence(self) -> None:
        sites = scan(
            """
            from datetime import UTC, datetime, timedelta

            def purge(days):
                cutoff = datetime.now(UTC) - timedelta(days=days)
                return cutoff
            """
        )
        assert sites == []

    def test_a_template_offset_is_not_a_cadence(self) -> None:
        """A first-occurrence offset from a template repeats nothing.

        This is the shape the counting definition names outside the boundary, and
        the one ``task_service.instantiate_workflow`` carries. It is caught by the
        *binding* signal (``due_date``) — deliberately, so that it must be argued
        down at the site rather than silently dropped — and it is the reason the
        real tree carries seven written reasons.
        """
        sites = scan(
            """
            from datetime import timedelta

            def instantiate(now, template):
                due_date = now + timedelta(days=template.days_offset)
                return due_date
            """
        )
        assert kinds_at(sites) == {"occurrence_binding"}

    @pytest.mark.parametrize(
        "body",
        [
            "step = timedelta(days=days)\n    return start - step",
            "return date(day.year, day.month + 1, 1)",
            "return start.replace(year=start.year + 1)",
            "return date.fromordinal(start.toordinal() + days)",
            "return db.aql.execute(\"RETURN DATE_ADD(@start, @days, 'day')\")",
        ],
    )
    def test_the_other_spellings_need_a_signal_too(self, body: str) -> None:
        """The partners of :class:`TestEverySpelling`: the same shapes without a word that says "next" or "every"."""
        assert _spelled(body, "lookback(start, day, days, db)") == []

    def test_a_docstring_about_a_shift_is_not_one(self) -> None:
        assert _spelled('"""AQL: DATE_ADD(last, interval_days, \'day\')."""\n    return last', "compute(last)") == []

    def test_two_durations_added_up_move_no_date(self) -> None:
        body = "interval = timedelta(days=1)\n    return interval + timedelta(hours=1)"
        assert _spelled(body, "compute()") == []

    def test_a_cadence_with_anonymous_names_is_not_seen(self) -> None:
        """A documented blind spot, pinned so nobody mistakes silence for absence."""
        assert _spelled("return base + timedelta(days=n)", "_step(base, n)") == []


# ── Every spelling of the same defect ────────────────────────────────────────


def _spelled(body: str, signature: str) -> list:
    """Scan one function holding *body*, in a module that imports what the spellings need."""
    return scan(
        f"import datetime as dt\nfrom datetime import date, datetime, timedelta\n\ndef {signature}:\n    {body}\n"
    )


class TestEverySpelling:
    """F-7 acceptance-6: a next date computed outside the engine is red however it is written."""

    @pytest.mark.parametrize(
        "body",
        [
            "return last + timedelta(days=schedule.interval_days)",
            "return timedelta(days=schedule.interval_days) + last",
            "return last + dt.timedelta(days=schedule.interval_days)",
            "return last + timedelta(days=1) * schedule.interval_days",
            "return last + (timedelta(days=schedule.interval_days) if schedule else timedelta(days=7))",
            "return last + max(timedelta(days=schedule.interval_days), timedelta(days=1))",
            "step = timedelta(days=schedule.interval_days)\n    return last + step",
            "step = timedelta(days=schedule.interval_days)\n    last += step\n    return last",
            "self._step = timedelta(days=schedule.interval_days)\n    return last + self._step",
            "a = timedelta(days=schedule.interval_days)\n    b = a * 2\n    return last + b",
            "return last + relativedelta(months=schedule.interval_months)",
            "return last.replace(day=last.day + schedule.interval_days)",
            "return date(last.year, last.month + schedule.interval_months, 1)",
            "return datetime(year=last.year + schedule.interval_years, month=1, day=1)",
            "return date.fromordinal(last.toordinal() + schedule.interval_days)",
            "return datetime.fromtimestamp(last.timestamp() + schedule.interval_days * 86400)",
            "return db.execute(\"RETURN DATE_ADD(@last, @interval_days, 'day')\")",
            "return db.execute(\"RETURN date_subtract(@last, -1 * s.interval_days, 'day')\")",
            "return db.execute(f\"RETURN DATE_ADD(@last, {schedule.interval_days}, 'day')\")",
            # The number, the constructor or the calendar part behind a name of the same function.
            "n = schedule.interval_days\n    return last + timedelta(days=n)",
            "n = schedule.interval_days\n    while last < db:\n        last += timedelta(days=n)\n    return last",
            "a = schedule.interval_days\n    n = max(a, 1)\n    return last + timedelta(days=n)",
            "n: int = schedule.interval_days\n    step = timedelta(days=n)\n    return last + step",
            "n, unit = schedule.interval_days, 'day'\n    return last + timedelta(days=n)",
            "return last + (step := timedelta(days=schedule.interval_days))",
            "td = timedelta\n    return last + td(days=schedule.interval_days)",
            "td = dt.timedelta\n    return last + td(days=schedule.interval_days)",
            "step, unit = timedelta(days=schedule.interval_days), 'day'\n    return last + step",
            "y = last.year + schedule.interval_years\n    return last.replace(year=y)",
            "m = last.month\n    m += schedule.interval_months\n    return date(last.year, m, 1)",
        ],
    )
    def test_a_cadence_is_seen(self, body: str) -> None:
        sites = _spelled(body, "compute(self, last, schedule, db)")
        assert kinds_at(sites) == {"cadence_operand"}
        assert not any(site.justified for site in sites)

    def test_a_calendar_part_behind_a_name_is_seen(self) -> None:
        sites = _spelled("y = last.year + 1\n    return last.replace(year=y)", "next_flowering(last)")
        assert kinds_at(sites) == {"occurrence_context"}

    def test_a_number_of_another_function_says_nothing_about_this_one(self) -> None:
        source = (
            "from datetime import timedelta\n\ndef a(s):\n    n = s.interval_days\n    return n\n\n"
            "def b(now, n):\n    return now - timedelta(days=n)\n"
        )
        assert scan(source) == []

    def test_an_import_alias_is_seen_through(self) -> None:
        sites = scan(
            "from datetime import timedelta as _td\n\ndef f(last, s):\n    return last + _td(days=s.interval_days)\n"
        )
        assert kinds_at(sites) == {"cadence_operand"}

    def test_a_duration_parameter_is_seen(self) -> None:
        sites = _spelled("return last + interval", "compute(last, interval: timedelta)")
        assert kinds_at(sites) == {"cadence_operand"}

    def test_the_day_later_postpones_to_is_seen(self) -> None:
        """The twelfth place: ``snooze_reminder`` worked the date out a second time, under names that said nothing."""
        sites = _spelled("target = today() + timedelta(days=days)\n    return target", "snooze_reminder(days)")
        assert kinds_at(sites) == {"occurrence_context"}

    @pytest.mark.parametrize(
        "statement", ["from dateutil.rrule import rrulestr", "from dateutil import rrule", "import dateutil.rrule"]
    )
    def test_a_second_recurrence_engine_is_seen_and_not_excusable(self, statement: str) -> None:
        sites = scan(f"# recurrence-owner-ok: only this once, promised\n{statement}\n")
        assert "foreign_rule" in kinds_at(sites)
        assert not any(site.justified for site in sites)

    def test_a_reason_above_the_statement_excuses_a_query(self) -> None:
        body = (
            "# recurrence-owner-ok: a one-shot waiting time\n"
            '    return db.execute("""\n RETURN DATE_ADD(@a, @interval, \'day\')""")'
        )
        [site] = _spelled(body, "compute(db)")
        assert site.justified


# ── The escape hatch, and its negative control ───────────────────────────────


_JUSTIFIED = """
from datetime import timedelta

def compute(last, schedule):
    # recurrence-owner-ok: this is a one-shot waiting period, nothing recurs
    return last + timedelta(days=schedule.interval_days)
"""

_TRAILING = """
from datetime import timedelta

def compute(last, schedule):
    return last + timedelta(days=schedule.interval_days)  # recurrence-owner-ok: nothing recurs here at all
"""

_BARE_MARKER = """
from datetime import timedelta

def compute(last, schedule):
    # recurrence-owner-ok: no
    return last + timedelta(days=schedule.interval_days)
"""


class TestTheEscapeHatch:
    """A site may stand by carrying a reason — and only by carrying one."""

    def test_a_reason_above_the_site_excuses_it(self) -> None:
        sites = scan(_JUSTIFIED)
        assert len(sites) == 1
        assert sites[0].justified
        assert sites[0].justification == "this is a one-shot waiting period, nothing recurs"

    def test_a_trailing_reason_excuses_it_too(self) -> None:
        sites = scan(_TRAILING)
        assert len(sites) == 1 and sites[0].justified

    def test_removing_the_reason_makes_the_same_site_red_again(self) -> None:
        """The negative control, on the same expression the positive test used.

        Not "a similar site is red" — *this* site, with one line deleted. That is
        the only form that proves the reason is what turned it green.
        """
        without = _JUSTIFIED.replace(
            "    # recurrence-owner-ok: this is a one-shot waiting period, nothing recurs\n", ""
        )
        assert without != _JUSTIFIED
        sites = scan(without)
        assert len(sites) == 1
        assert not sites[0].justified

    def test_a_bare_marker_is_not_an_exemption(self) -> None:
        """`no` is not a reason. A hatch that opens on a keystroke is a silencer."""
        sites = scan(_BARE_MARKER)
        assert len(sites) == 1
        assert not sites[0].justified

    def test_a_multi_line_reason_is_reported_whole(self) -> None:
        """A register showing only the first clause is one a reviewer cannot judge."""
        sites = scan(
            """
            from datetime import timedelta

            def compute(last, schedule):
                # recurrence-owner-ok: a Karenz period is a one-shot waiting time,
                # not a cadence — nothing recurs here.
                return last + timedelta(days=schedule.interval_days)
            """
        )
        assert sites[0].justification == (
            "a Karenz period is a one-shot waiting time, not a cadence — nothing recurs here."
        )


class TestTheRegisterCannotOutliveItsDebt:
    """A pardon left behind after the fix pardons nothing, and must go."""

    def test_a_reason_with_no_site_under_it_is_a_finding(self) -> None:
        sites = scan(
            """
            from datetime import timedelta

            def compute(last, schedule):
                # recurrence-owner-ok: this used to be a cadence advance, and is not any more
                return schedule.next_run
            """
        )
        assert len(sites) == 1
        assert sites[0].kinds == ("stale_justification",)
        assert not sites[0].justified

    def test_a_reason_that_still_covers_a_site_is_not_stale(self) -> None:
        """The negative control: the same marker, with the code still under it."""
        sites = scan(_JUSTIFIED)
        assert [site.kinds for site in sites] == [("cadence_operand",)]


# ── The tree contract ────────────────────────────────────────────────────────


class TestTheTreeContract:
    """Discovery, owner exclusion, exit codes and the machine-readable shape."""

    def _tree(self, root: Path, files: dict[str, str]) -> Path:
        for relative, source in files.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(textwrap.dedent(source), encoding="utf-8")
        return root

    def test_the_owner_module_is_not_counted_against_itself(self, tmp_path: Path) -> None:
        root = self._tree(
            tmp_path,
            {
                "domain/engines/recurrence_engine.py": """
                    from datetime import timedelta

                    def next_occurrence(base, schedule):
                        return base + timedelta(days=schedule.interval_days)
                """,
                "domain/services/other.py": """
                    from datetime import timedelta

                    def next_occurrence(base, schedule):
                        return base + timedelta(days=schedule.interval_days)
                """,
            },
        )
        sites = checker.collect(root)
        assert [site.relative().endswith("other.py") for site in sites] == [True]

    def test_an_empty_scan_root_is_a_usage_error_not_a_green(self, tmp_path: Path) -> None:
        """A scan that measured nothing must not look like a scan that found nothing."""
        (tmp_path / "empty").mkdir()
        assert checker.main(["--scan-root", str(tmp_path / "empty")]) == checker.EXIT_USAGE

    def test_gate_mode_is_red_and_inventory_mode_is_not(self, tmp_path: Path) -> None:
        root = self._tree(
            tmp_path,
            {
                "engine.py": """
                    from datetime import timedelta

                    def compute(last, schedule):
                        return last + timedelta(days=schedule.interval_days)
                """
            },
        )
        assert checker.main(["--scan-root", str(root)]) == checker.EXIT_DEFECTS
        assert checker.main(["--scan-root", str(root), "--inventory"]) == checker.EXIT_OK

    def test_json_reports_counts_and_site_attribution(self, tmp_path: Path, capsys) -> None:  # noqa: ANN001
        root = self._tree(
            tmp_path,
            {
                "engine.py": """
                    from datetime import timedelta

                    def compute(last, schedule):
                        # recurrence-owner-ok: a one-shot waiting period, nothing recurs
                        first = last + timedelta(days=schedule.interval_days)
                        return first + timedelta(days=schedule.interval_days)
                """
            },
        )
        assert checker.main(["--scan-root", str(root), "--json"]) == checker.EXIT_DEFECTS
        payload = json.loads(capsys.readouterr().out)
        assert payload["total"] == 2
        assert payload["open"] == 1
        assert payload["justified"] == 1
        assert all(site["file"] and site["line"] for site in payload["sites"])


# ── The real tree, at zero ───────────────────────────────────────────────────


class TestTheGate:
    """F-7 acceptance-1 and -6: nothing is open, and the hook keeps it that way."""

    def test_no_cadence_is_advanced_outside_the_engine(self) -> None:
        root = find_repo_root(Path(__file__).resolve())
        if root is None:  # pragma: no cover — only outside a full checkout
            pytest.skip("checkout root not found")
        sites = checker.collect(root / checker.DEFAULT_SCAN_ROOT)

        assert [site.identity() for site in sites if not site.justified] == []
        assert [site for site in sites if site.justified], "the scan saw nothing at all"

    def test_the_scanner_is_a_hook_in_gate_mode(self) -> None:
        """It runs on every change, without a flag that keeps it green."""
        root = find_repo_root(Path(__file__).resolve())
        assert root is not None
        config = yaml.safe_load((root / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
        hooks = [hook for repo in config["repos"] for hook in repo["hooks"]]
        [hook] = [hook for hook in hooks if hook["id"] == "recurrence-boundary"]
        assert hook["entry"] == "python3 scripts/check_recurrence_boundary.py"
        assert hook["always_run"] is True
        assert hook["pass_filenames"] is False
        assert "stages" not in hook
