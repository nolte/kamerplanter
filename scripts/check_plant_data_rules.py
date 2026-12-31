#!/usr/bin/env python3
"""Vendor the shared plant-data rules from ``nolte/kamerplanter-goose``.

Same shape as ``src/libs/kp_errortracking/sync.py``, with one difference: the
source of truth is another repository, which neither an agent at run time nor a CI
runner can read. So the copy carries its own proof: ``vendor.json`` records the
source repository, the full commit, the excerpted headings and one SHA-256 per
vendored file. ``--check`` needs only that file, no network and no checkout.

What a green check does *not* say: that the pinned commit is the newest one.
Updating is a manual step (operator decision on #3457)::

    python3 scripts/check_plant_data_rules.py --check
    python3 scripts/check_plant_data_rules.py --update <kamerplanter-goose checkout> [--ref <commit>]

``--update`` reads through ``git show``, so uncommitted edits in that checkout can
never reach the copy, and refuses a commit that is on no remote branch: a pin nobody
else can look up is no provenance. Which headings are copied is edited in
``vendor.json``. Standard library only: the required ``static`` lane runs this on a
bare runner.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
RULES_DIR = _REPO_ROOT / ".claude" / "reference" / "plant-data-rules"
MANIFEST = "vendor.json"
#: Files of this repository in the directory: not vendored, edited by hand.
LOCAL_FILES = frozenset({MANIFEST, "README.md"})

_COMMIT = re.compile(r"[0-9a-f]{40}")
_HEADING = re.compile(r"(#{1,6}) ")


class VendorError(Exception):
    """The copy cannot be verified or written; the message says why."""


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def load_manifest(rules_dir: Path) -> dict[str, Any]:
    """Read ``vendor.json`` and refuse one that could not prove anything."""
    try:
        manifest = json.loads((rules_dir / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise VendorError(f"{MANIFEST} is missing or unreadable: {exc}") from exc
    if not isinstance(manifest, dict) or not manifest.get("repository"):
        raise VendorError(f"{MANIFEST} names no source repository")
    if not _COMMIT.fullmatch(str(manifest.get("commit", ""))):
        raise VendorError(f"{MANIFEST} names no full 40-character commit")
    if not manifest.get("files"):
        raise VendorError(f"{MANIFEST} lists no vendored file")
    return manifest


def check(rules_dir: Path = RULES_DIR) -> list[str]:
    """Return a list of human-readable findings (empty == the copy is as vendored)."""
    try:
        manifest = load_manifest(rules_dir)
    except VendorError as exc:
        return [str(exc)]

    findings: list[str] = []
    for entry in manifest["files"]:
        target = rules_dir / entry["target"]
        if not target.is_file():
            findings.append(f"{entry['target']} is missing")
            continue
        content = target.read_bytes()
        if _sha256(content) != entry.get("sha256"):
            findings.append(f"{entry['target']} differs from the vendored version")
        # The licence is copied whole and carries no banner.
        elif "excerpts" in entry and not content.startswith(_banner(manifest).encode()):
            findings.append(f"{entry['target']} was vendored from another commit than {MANIFEST} records")

    known = LOCAL_FILES | {entry["target"] for entry in manifest["files"]}
    findings.extend(
        f"{path.relative_to(rules_dir)} is not listed in {MANIFEST}"
        for path in sorted(rules_dir.rglob("*"))
        if path.is_file() and str(path.relative_to(rules_dir)) not in known
    )
    return findings


def extract(text: str, heading: str, *, intro_only: bool = False) -> str:
    """Return the section under *heading*, verbatim, without trailing blank lines.

    Args:
        text: The Markdown source.
        heading: The full heading line, e.g. ``## The plausibility checks``.
        intro_only: Stop at the next heading of any level, not at the next one of
            the same or a higher level.
    """
    section: list[str] = []
    level = 0
    fenced = False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        match = None if fenced else _HEADING.match(line)
        if level and match and (intro_only or len(match[1]) <= level):
            break
        if not level and not fenced and line == heading:
            level = len(heading) - len(heading.lstrip("#"))
        if level:
            section.append(line)
    if not section:
        raise VendorError(f"heading not found in the source: {heading}")
    return "\n".join(section).rstrip()


def _banner(manifest: dict[str, Any]) -> str:
    return (
        "<!-- VENDORED COPY, DO NOT EDIT: a hand edit fails the pre-commit hook `plant-data-rules`.\n"
        f"     Source: {manifest['repository']} @ {manifest['commit']}\n"
        "     Licence: MIT, see LICENSE in this directory. How to change or update: README.md. -->\n"
    )


def _git(checkout: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(checkout), *args], capture_output=True, check=False)
    if result.returncode != 0:
        raise VendorError(f"git {' '.join(args)}: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def update(checkout: Path, ref: str = "HEAD", rules_dir: Path = RULES_DIR) -> str:
    """Rewrite the vendored files from *ref* in *checkout*. Returns the full commit."""
    manifest = load_manifest(rules_dir)
    origin = _git(checkout, "remote", "get-url", "origin").decode().strip().removesuffix(".git")
    slug = "/".join(manifest["repository"].rstrip("/").split("/")[-2:])
    if not re.search(rf"[/:]{re.escape(slug)}$", origin):
        raise VendorError(f"{checkout} is a checkout of {origin}, not of {manifest['repository']}")
    commit = _git(checkout, "rev-parse", "--verify", f"{ref}^{{commit}}").decode().strip()
    if not _git(checkout, "branch", "--remotes", "--contains", commit).strip():
        raise VendorError(f"{commit} is on no remote branch of {manifest['repository']}")
    manifest["commit"] = commit

    # Render everything first, so a renamed heading leaves the old copy untouched.
    rendered: dict[str, bytes] = {}
    for entry in manifest["files"]:
        if "excerpts" not in entry:
            content = _git(checkout, "show", f"{commit}:{entry['path']}")
        else:
            parts = [_banner(manifest)]
            for excerpt in entry["excerpts"]:
                source = _git(checkout, "show", f"{commit}:{excerpt['path']}").decode()
                parts.append(f"<!-- From {excerpt['path']} -->\n")
                parts.extend(
                    extract(source, heading, intro_only=excerpt.get("intro_only", False)) + "\n"
                    for heading in excerpt["headings"]
                )
            content = "\n".join(parts).encode()
        entry["sha256"] = _sha256(content)
        rendered[entry["target"]] = content

    for name, content in rendered.items():
        (rules_dir / name).write_bytes(content)
    (rules_dir / MANIFEST).write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return commit


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="verify the copy against its checksums (CI guard)")
    mode.add_argument("--update", type=Path, metavar="CHECKOUT", help="rewrite the copy from a local checkout")
    parser.add_argument("--ref", default="HEAD", help="commit to vendor with --update (default: HEAD)")
    args = parser.parse_args()

    if args.update:
        try:
            commit = update(args.update, args.ref)
        except VendorError as exc:
            print(f"plant-data rules not updated: {exc}", file=sys.stderr)
            return 1
        print(f"plant-data rules vendored at {commit}.")
        return 0

    findings = check()
    if findings:
        print("The vendored plant-data rules are not as vendored:", file=sys.stderr)
        for finding in findings:
            print(f"  - {finding}", file=sys.stderr)
        print(
            "Change the rule in nolte/kamerplanter-goose, then run "
            "`python3 scripts/check_plant_data_rules.py --update <checkout>`.",
            file=sys.stderr,
        )
        return 1
    print("The vendored plant-data rules match their checksums.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
