"""The steps that look for what a public text should not say (REQ-055 PS-SOC-072, PS-PRI-011, PS-PRI-030; F-40).

Heuristics: they warn and never decide. Each step takes the text and what it compares with, so that the check of a
post can reuse it. Every step reads a text once from start to end, whatever the text is.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Self

from app.common.enums import TextHint
from app.domain.models.plant_identity import IdentityLink, PlantIdentity

_WORD = re.compile(r"[^\W_]+")
#: "ä", "ae" and "a" are one letter here, whatever somebody's keyboard has; the same for "ö" and "ü".
_UMLAUT = re.compile(r"([aou])e")

#: How the name of a street ends, folded like the text. "ring" only where no English word ends so ("flowering 3").
_STREET_ENDINGS = ("strasse", "str", "weg", "allee", "gasse", "platz", "nring", "rring", "ufer", "damm", "chaussee") + (
    "steig",
    "stieg",
    "pfad",
    "promenade",
    "markt",
    "hof",
)
_RING = "ring"
#: "avenue" and "rue" without their last letter: see ``_UMLAUT``.
_STREET_WORDS = frozenset({"street", "road", "rd", "avenu", "ave", "lane", "boulevard", "blvd", "ru"})
_HOUSE_NUMBER = re.compile(r"\d{1,3}[a-z]?")
#: "12 Main Street": how far the word may stand from the number.
_STREET_WORD_WITHIN = 3
#: Not the thousands, which are amounts ("10000 Samen"): no street lies in such a postal code.
_POSTAL_CODE = re.compile(r"\d{5}(?<!000)")
_UNITS = frozenset({"lux", "lumen", "lm", "kelvin", "ppm"})
_POSTAL_CODE_WITH_COUNTRY = re.compile(r"(?<!\w)(?:A|AT|B|CH|DK|L|NL)-\d{4}(?!\d)")

#: A colon too, unless it belongs to a scheme or a port.
_BETWEEN_ADDRESSES = re.compile(r"(?:[\s()<>\[\]{}\"'„“”‚‘’«»|,;]|:(?![/\d]))+")
_SCHEME = re.compile(r"^https?://", re.IGNORECASE)
_BARE_HOST = re.compile(
    r"(?:[\w-]+\.)+(?:(?:com|org|net|info|biz|de|at|ch|li|eu|uk|us|fr|it|es|nl|be|pl|io|app|dev|social|blog|shop"
    r"|online|site|xyz|me|tv|garden|club|store|ly|gg|gl)(?:[:/?#].*)?|[a-z]{2,}/.+)"
)

#: Parts of a surname that are everyday words.
_PARTICLES = frozenset({"von", "van", "den", "der", "und", "zum", "zur", "the", "and"})
#: "Al", "Jo": as a word of its own it says too little. The full name counts all the same.
_SHORTEST_NAME = 3


def _seen(text: str) -> str:
    """``text`` without accents and without characters nobody sees."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c) not in ("Cf", "Mn"))


def _words(text: str) -> list[str]:
    return [_UMLAUT.sub(r"\1", word) for word in _WORD.findall(_seen(text).casefold())]


@dataclass(frozen=True)
class Phrases:
    """Words, or words in a row, to find in a text: whole words, in any case, with or without umlauts."""

    by_first_word: Mapping[str, frozenset[tuple[str, ...]]]

    @classmethod
    def of(cls, phrases: Iterable[str]) -> Self:
        return cls._index(tuple(_words(phrase)) for phrase in phrases)

    @classmethod
    def of_people(cls, names: Iterable[str]) -> Self:
        """A full name, and each part of it that is long enough; also in the genitive ("Maltes Küche")."""
        return cls._index(
            form for name in names for phrase in cls._name_forms(_words(name)) for form in (phrase, _genitive(phrase))
        )

    @staticmethod
    def _name_forms(words: list[str]) -> Iterator[tuple[str, ...]]:
        if len(words) > 1:
            yield tuple(words)
        yield from ((word,) for word in words if _names_alone(word))

    @classmethod
    def _index(cls, phrases: Iterable[tuple[str, ...]]) -> Self:
        found: dict[str, set[tuple[str, ...]]] = {}
        for phrase in filter(None, phrases):
            found.setdefault(phrase[0], set()).add(phrase)
        return cls({first: frozenset(rest) for first, rest in found.items()})

    def occur_in(self, text: str) -> bool:
        words = _words(text)
        return any(
            tuple(words[at : at + len(phrase)]) == phrase
            for at, word in enumerate(words)
            for phrase in self.by_first_word.get(word, ())
        )


def _names_alone(word: str) -> bool:
    return len(word) >= _SHORTEST_NAME and not word.isdigit() and word not in _PARTICLES


def _names_street(word: str) -> bool:
    return word == _RING or word.endswith(_STREET_ENDINGS)


def _genitive(phrase: tuple[str, ...]) -> tuple[str, ...]:
    return (*phrase[:-1], f"{phrase[-1]}s")


@dataclass(frozen=True)
class TextFinding:
    """A field of the profile and what its text may contain. Never the words that were found."""

    field: str
    hint: TextHint


class PublicTextRulesEngine:
    # ── Steps ─────────────────────────────────────────────────────────

    @staticmethod
    def looks_like_address(text: str) -> bool:
        """A house number beside a street, or a postal code (PS-PRI-011)."""
        words = _words(text)
        for at, word in enumerate(words):
            after = words[at + 1] if at + 1 < len(words) else ""
            if _names_street(word) and _HOUSE_NUMBER.fullmatch(after):
                return True
            following = words[at + 1 : at + 1 + _STREET_WORD_WITHIN]
            if _HOUSE_NUMBER.fullmatch(word) and not _STREET_WORDS.isdisjoint(following):
                return True
            if _POSTAL_CODE.fullmatch(word) and after not in _UNITS:
                return True
        return _POSTAL_CODE_WITH_COUNTRY.search(text) is not None

    @classmethod
    def has_outside_link(cls, text: str, allowed: Collection[str]) -> bool:
        """A web or mail address that is none of ``allowed`` (PS-SOC-070 step 2)."""
        known = {cls._bare(address) for address in allowed}
        # "。" separates the parts of a host name too, and NFKD leaves it alone.
        tokens: list[str] = _BETWEEN_ADDRESSES.split(_seen(text).replace("。", "."))
        return any(cls._is_address(token) and cls._bare(token) not in known for token in tokens)

    @staticmethod
    def _is_address(token: str) -> bool:
        lowered = token.casefold()
        if "://" in lowered or lowered.startswith("www."):
            return True
        host: str
        name, at, host = lowered.partition("@")
        if name and at and "." in host.strip("."):
            return True
        # In the case it was typed: "Topf.Es" is the next sentence, not a Spanish address.
        typed = lowered if token.isupper() else token
        return _BARE_HOST.fullmatch(typed.strip(".:!?*_")) is not None

    @staticmethod
    def _bare(address: str) -> str:
        return _SCHEME.sub("", _seen(address)).strip("/.:!?*_")

    # ── A profile ─────────────────────────────────────────────────────

    @staticmethod
    def texts_of(identity: PlantIdentity, changed: Collection[str] | None = None) -> dict[str, str]:
        """The texts of a profile that other people would read, by field; with ``changed`` only those among it.

        A change of ``links`` asks for all of them: the links decide which addresses a text may name.
        """
        texts = {
            "display_name": identity.display_name,
            "bio": identity.bio,
            "ambience_text": identity.ambience_text,
            "origin_text": identity.origin_text,
            "location_label": identity.location_label,
        }
        labels = {f"links.{number}.label": link.label for number, link in enumerate(identity.links)}
        if changed is not None and "links" not in changed:
            texts = {field: text for field, text in texts.items() if field in changed}
            labels = {}
        return {field: text for field, text in {**texts, **labels}.items() if text}

    @classmethod
    def findings(
        cls,
        texts: Mapping[str, str],
        *,
        links: Iterable[IdentityLink],
        own_address: str,
        people: Phrases,
        blocked: Phrases,
    ) -> list[TextFinding]:
        allowed = [own_address, *(link.url for link in links)]
        found: list[TextFinding] = []
        for field, text in texts.items():
            hints = {
                TextHint.ADDRESS: cls.looks_like_address(text),
                TextHint.PERSON_NAME: people.occur_in(text),
                TextHint.OUTSIDE_LINK: cls.has_outside_link(text, allowed),
                TextHint.BLOCKED_TERM: blocked.occur_in(text),
            }
            found += [TextFinding(field, hint) for hint, is_found in hints.items() if is_found]
        return found
