"""Small text-sanitisation helpers shared across the app."""

import html
import re
import unicodedata
from typing import Final

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")

#: Format characters that turn the reading order of a text (bidi embeddings, overrides and isolates). A text with
#: one of them could show other text than it stores (a reversed name), so it is refused like a control character.
BIDI_FORMAT_CHARS: Final = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u200e\u200f\u061c")


#: Letters and symbols by their category, empty space to the eye: the Hangul fillers and the blank Braille pattern.
_BLANK_LETTERS: Final = frozenset("\u115f\u1160\u3164\u2800")


def hidden_character(line: str) -> str | None:
    """The first character that has no place in one line of text, or ``None``.

    ``Cc`` holds LF/CR/TAB, ``Zl``/``Zp`` the Unicode separators; the other controls and the bidi format characters
    are in here for what they could hide.
    """
    return next(filter(_is_hidden, line), None)


def shows_something(line: str) -> bool:
    """Whether ``line`` has a character a reader sees. Joiners and accents are fine beside one, not on their own."""
    return any(
        unicodedata.category(char)[0] not in "CZM" and char not in _BLANK_LETTERS
        for char in unicodedata.normalize("NFKC", line)
    )


def without_hidden_characters(line: str) -> str:
    """``line`` with a space for each of them: for a text that is taken over, not typed into the field."""
    return "".join(" " if _is_hidden(char) else char for char in line)


def _is_hidden(char: str) -> bool:
    return unicodedata.category(char) in {"Cc", "Zl", "Zp"} or char in BIDI_FORMAT_CHARS


def strip_html(value: str | None) -> str | None:
    """Reduce an HTML-bearing string to collapsed plain text.

    Reference-image attributions from Wikimedia Commons (``extmetadata`` →
    ``Artist``) can contain HTML such as ``<a href="...">Name</a> from France``.
    Persisting that markup leaks it into the gallery caption, so we strip tags,
    unescape entities and collapse whitespace at ingestion. ``None`` and strings
    that become empty after stripping return ``None`` (so callers keep treating
    "no attribution" uniformly).
    """
    if value is None:
        return None
    text = _WS_RE.sub(" ", html.unescape(_TAG_RE.sub("", value))).strip()
    return text or None
