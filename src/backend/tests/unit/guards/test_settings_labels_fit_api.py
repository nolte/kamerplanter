"""Every label declared in ``.github/settings.yml`` fits the GitHub labels API (#1632).

The Settings app syncs the ``labels:`` block through the REST labels endpoint,
which rejects a description longer than 100 characters. The rejection lands in
the app's log only: the declaration looks merged, the label never appears. The
``security-scan`` label sat undeclared-in-effect for that reason with a
193-character description.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from tests.support.repo_scripts import find_repo_root

_SETTINGS = find_repo_root(Path(__file__).resolve()) / ".github" / "settings.yml"

# Limits of POST /repos/{owner}/{repo}/labels, measured 2026-09-23:
# `gh label create probe --description <101 chars>` →
# "description is too long (maximum is 100 characters)".
_MAX_DESCRIPTION = 100
_MAX_NAME = 50


def _declared_labels() -> list[dict[str, str]]:
    settings = yaml.safe_load(_SETTINGS.read_text(encoding="utf-8"))
    return list(settings.get("labels") or [])


def test_the_settings_file_declares_labels() -> None:
    # Anti-vacuity: an empty or renamed block would make the check below pass on nothing.
    assert _declared_labels(), f"{_SETTINGS} declares no labels; the size check below would pass vacuously"


def test_every_declared_label_fits_the_labels_api() -> None:
    too_long = [
        f"{label['name']}: description {len(label.get('description', ''))} > {_MAX_DESCRIPTION}"
        for label in _declared_labels()
        if len(label.get("description", "")) > _MAX_DESCRIPTION
    ] + [
        f"{label['name']}: name {len(label['name'])} > {_MAX_NAME}"
        for label in _declared_labels()
        if len(label["name"]) > _MAX_NAME
    ]
    assert not too_long, "the Settings app cannot create these labels: " + "; ".join(too_long)


# The labels `gh-plumbing:.github/commons-settings.yml` declares (measured
# 2026-12-26); the App merges them with the block in this repository.
_COMMONS = frozenset(
    {
        "bug", "enhancement", "chore", "fix", "feat", "docs", "question", "documentation",
        "frontend", "backend", "test", "security", "cicd", "project-config", "breaking-change",
        "duplicate", "dependencies", "wontfix", "automerge", "spec", "skills", "agents",
        "claude-code", "release", "github-actions", "stale", "experimental", "on-hold",
    }
)  # fmt: skip

_WORKFLOWS = _SETTINGS.parent / "workflows"
_LABEL_CONST = re.compile(r"const LABEL = '([^']+)'")
_LABEL_LIST = re.compile(r"\blabels: \[([^\]]*)\]")
_LABEL_FILTER = re.compile(r"\blabels: '([^']+)'")
_QUOTED = re.compile(r"'([^']+)'")


def _labels_workflows_set_on_issues() -> dict[str, set[str]]:
    """Label name -> the workflow files that pass it to the issues API as a literal."""
    found: dict[str, set[str]] = {}
    for workflow in sorted(_WORKFLOWS.glob("*.y*ml")):
        text = workflow.read_text(encoding="utf-8")
        names = set(_LABEL_CONST.findall(text)) | set(_LABEL_FILTER.findall(text))
        for inner in _LABEL_LIST.findall(text):
            names |= set(_QUOTED.findall(inner))
        for name in names:
            found.setdefault(name, set()).add(workflow.name)
    return found


def test_every_label_a_workflow_sets_is_declared() -> None:
    """An undeclared label is deleted by the Settings app on its next sync (#3298).

    The alert workflows find their open issue by label. When the label goes, the
    next run finds no issue and opens a duplicate.
    """
    used = _labels_workflows_set_on_issues()
    assert "release-lag" in used, "the scan no longer finds the label release-lag.yml dedups on"
    declared = _COMMONS | {label["name"] for label in _declared_labels()}
    undeclared = {name: sorted(files) for name, files in used.items() if name not in declared}
    assert not undeclared, f"declare these labels in {_SETTINGS.name}: {undeclared}"
