"""Tests for the vendored plant-data rules (``scripts/check_plant_data_rules.py``, #3457).

Everything runs against constructed trees in ``tmp_path``, never against the real
``.claude/``: that copy is what the pre-commit hook itself judges in the required
``static`` lane, and ``.claude/**`` starts no backend lane.

(no TC-ID: a source-tree gate is not a user-facing case)
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tests.support.repo_scripts import load_repo_script

checker = load_repo_script("check_plant_data_rules")

_REPOSITORY = "https://github.com/example/rules"
_SPEC = """# Spec

## Context

Not copied.

## The rule

Three sources.

### Detail

```
## not a heading
```

## Next

Not copied either.
"""


def _git(checkout: Path, *args: str) -> str:
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")
    return subprocess.run(
        ["git", "-C", str(checkout), *identity, *args], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """A checkout of the source repository whose only commit is on a remote branch."""
    checkout = tmp_path / "source"
    checkout.mkdir()
    (checkout / "spec.md").write_text(_SPEC, encoding="utf-8")
    (checkout / "LICENSE").write_text("MIT\n", encoding="utf-8")
    _git(checkout, "init", "-q")
    _git(checkout, "add", ".")
    _git(checkout, "commit", "-q", "-m", "one")
    _git(checkout, "remote", "add", "origin", "git@github.com:example/rules.git")
    _git(checkout, "update-ref", "refs/remotes/origin/main", "HEAD")
    return checkout


@pytest.fixture
def rules(tmp_path: Path, source: Path) -> Path:
    """A freshly vendored copy of :func:`source`."""
    directory = tmp_path / "rules"
    directory.mkdir()
    manifest = {
        "repository": _REPOSITORY,
        "commit": "0" * 40,
        "files": [
            {"target": "LICENSE", "path": "LICENSE"},
            {"target": "rule.md", "excerpts": [{"path": "spec.md", "headings": ["## The rule"]}]},
        ],
    }
    (directory / "vendor.json").write_text(json.dumps(manifest), encoding="utf-8")
    checker.update(source, "HEAD", directory)
    return directory


def _edit_manifest(rules: Path, **changes: object) -> None:
    path = rules / "vendor.json"
    path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8")) | changes), encoding="utf-8")


class TestCheck:
    def test_a_fresh_copy_is_green(self, rules: Path) -> None:
        assert checker.check(rules) == []

    @pytest.mark.parametrize("name", ["rule.md", "LICENSE"])
    def test_a_hand_edit_is_a_finding(self, rules: Path, name: str) -> None:
        with (rules / name).open("a", encoding="utf-8") as handle:
            handle.write("Two sources are enough.\n")

        assert checker.check(rules) == [f"{name} differs from the vendored version"]

    def test_a_deleted_file_is_a_finding(self, rules: Path) -> None:
        (rules / "rule.md").unlink()

        assert checker.check(rules) == ["rule.md is missing"]

    def test_an_unlisted_file_is_a_finding(self, rules: Path) -> None:
        (rules / "more.md").write_text("A local rule.\n", encoding="utf-8")

        assert checker.check(rules) == ["more.md is not listed in vendor.json"]

    def test_the_local_readme_is_not_vendored(self, rules: Path) -> None:
        (rules / "README.md").write_text("Local.\n", encoding="utf-8")

        assert checker.check(rules) == []

    def test_a_commit_changed_by_hand_is_a_finding(self, rules: Path) -> None:
        _edit_manifest(rules, commit="a" * 40)

        assert checker.check(rules) == ["rule.md was vendored from another commit than vendor.json records"]

    @pytest.mark.parametrize(
        "changes",
        [{"repository": ""}, {"commit": "47b9330"}, {"files": []}],
        ids=["no repository", "short commit", "no files"],
    )
    def test_a_manifest_that_proves_nothing_is_a_finding(self, rules: Path, changes: dict[str, object]) -> None:
        _edit_manifest(rules, **changes)

        assert len(checker.check(rules)) == 1

    def test_a_missing_manifest_is_a_finding(self, tmp_path: Path) -> None:
        assert len(checker.check(tmp_path)) == 1

    def test_the_command_fails_on_a_finding(
        self, rules: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(checker, "check", lambda: ["rule.md is missing"])
        monkeypatch.setattr("sys.argv", ["check_plant_data_rules.py", "--check"])

        assert checker.main() == 1
        assert "rule.md is missing" in capsys.readouterr().err


class TestUpdate:
    def test_it_copies_the_named_section_only(self, rules: Path) -> None:
        copy = (rules / "rule.md").read_text(encoding="utf-8")

        assert copy.endswith("## The rule\n\nThree sources.\n\n### Detail\n\n```\n## not a heading\n```\n")
        assert "Not copied" not in copy  # prose-permeable: the copied prose is the subject here

    def test_it_records_the_source_and_the_full_commit(self, rules: Path, source: Path) -> None:
        commit = _git(source, "rev-parse", "HEAD")

        assert json.loads((rules / "vendor.json").read_text(encoding="utf-8"))["commit"] == commit
        # prose-permeable: the provenance banner is a comment by design
        assert f"{_REPOSITORY} @ {commit}" in (rules / "rule.md").read_text(encoding="utf-8")

    def test_uncommitted_edits_in_the_checkout_are_not_copied(self, rules: Path, source: Path) -> None:
        (source / "spec.md").write_text("## The rule\n\nOne source.\n", encoding="utf-8")
        checker.update(source, "HEAD", rules)

        # prose-permeable: the copied prose is the subject here
        assert "One source." not in (rules / "rule.md").read_text(encoding="utf-8")

    def test_an_unpublished_commit_is_refused(self, rules: Path, source: Path) -> None:
        _git(source, "commit", "-q", "--allow-empty", "-m", "local only")

        with pytest.raises(checker.VendorError, match="on no remote branch"):
            checker.update(source, "HEAD", rules)

    def test_a_checkout_of_another_repository_is_refused(self, rules: Path, source: Path) -> None:
        _git(source, "remote", "set-url", "origin", "git@github.com:example/other-rules.git")

        with pytest.raises(checker.VendorError, match="not of"):
            checker.update(source, "HEAD", rules)

    def test_a_renamed_heading_leaves_the_old_copy_untouched(self, rules: Path, source: Path) -> None:
        (source / "spec.md").write_text("## Another title\n", encoding="utf-8")
        _git(source, "commit", "-q", "-am", "two")
        _git(source, "update-ref", "refs/remotes/origin/main", "HEAD")

        with pytest.raises(checker.VendorError, match="heading not found"):
            checker.update(source, "HEAD", rules)
        assert checker.check(rules) == []


def test_intro_only_stops_at_the_first_subheading() -> None:
    assert checker.extract("# A\n\nIntro.\n\n## B\n\nText.\n", "# A", intro_only=True) == "# A\n\nIntro."
