"""The operator's list of terms a public text is asked about (REQ-055 PS-SOC-070, ``SOCIAL_BLOCKLIST_FILE``)."""

from __future__ import annotations

from pathlib import Path

from app.domain.engines.public_text_rules_engine import Phrases


def read_social_blocklist(path: str) -> Phrases:
    """One term per line, "#" starts a comment. Without a path no term at all.

    Raises:
        OSError: the file cannot be read.
        UnicodeDecodeError: it is not UTF-8.
    """
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines() if path.strip() else []
    return Phrases.of(map(_term, lines))


def _term(line: str) -> str:
    return line.partition("#")[0]
