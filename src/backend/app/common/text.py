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


#: Cyrillic and Greek letters that look like a Latin one, in the form they have in the name (a capital may differ).
LOOKALIKES = str.maketrans(
    "\u0410\u0412\u0421\u0415\u041d\u0406\u0408\u041a\u041c\u041e\u0420\u0405\u0422\u0425"
    "\u0430\u0441\u0501\u0435\u04bb\u0456\u0458\u043a\u043c\u043e\u0440\u0455\u0442\u0443\u0445"
    "\u0391\u0392\u0395\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a7\u03f9"
    "\u03b1\u03b9\u03ba\u03bd\u03bf\u03c1\u03c5\u03f2",
    "abcehijkmopstxacdehijkmopstyxabehikmnoptxcaikvopuc",
)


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
