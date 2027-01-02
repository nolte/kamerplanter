"""The steps that look for what a public text should not say (REQ-055 PS-SOC-072, PS-PRI-011, PS-PRI-030; F-40).

Heuristics: they warn and never decide. Each step takes the text and what it compares with, so that the check of a
post can reuse it. Every step reads a text once from start to end, whatever the text is.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Self

from app.common.enums import LocationDisclosure, TextHint
from app.common.text import LOOKALIKES
from app.domain.models.plant_identity import IdentityLink, PlantIdentity

#: A digit begins a new word: "Hauptstraße12", "malte2".
_WORD = re.compile(r"[^\W\d_]+|\d[^\W_]*")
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
#: These four are streets as part of a name ("Lindenweg"), or as a word of their own after one that says where.
_EVERYDAY_PLACES = frozenset({"weg", "hof", "markt", "platz"})
_AT_A_PLACE = frozenset({"am", "im", "beim", "zum"})
#: What may stand between a street and its number, and what makes an address of a number without a street.
_BEFORE_THE_NUMBER = frozenset({"nr", "no", "nummer", "hausnummer", "hausnr"})
_HOUSE = frozenset({"haus", "hausnummer", "hausnr"})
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

#: A capital stays one: it tells a name from an everyday word.
_LATIN = {code: chr(letter).upper() if chr(code).isupper() else chr(letter) for code, letter in LOOKALIKES.items()}

#: Parts of a surname that are everyday words.
_PARTICLES = frozenset({"von", "van", "den", "der", "und", "zum", "zur", "the", "and"})
#: Names that are everyday words too. Alone they count only with a capital, as a name is written: "bei Klein" but not
#: "noch klein". Folded when used, like the text.
_EVERYDAY_NAMES = (
    "alt arm blau braun bunt ernst fein flink frei frisch froh früh fromm gelb grau grob groß grün gut hart hell hoch "
    "jung kalt klar klein krumm kurz lang lieb lila lustig neu oliv reich rosa rot sauer scharf schmal schnell schön "
    "schwarz spät stark still stolz süß violett warm weich weiß weit wild zart "
    "april august autumn basil black bloom blue brown bush clover daisy dean faith field flora forest gray green grey "
    "hazel heather holly hope iris ivy jasmine june lily long mark may olive poppy rich rose rosemary sage short small "
    "summer sunny violet white will winter wood woods young"
)
#: "Al", "Jo": as a word of its own it says too little. The full name counts all the same.
_SHORTEST_NAME = 3


def _seen(text: str) -> str:
    """``text`` without accents, without characters nobody sees, and with Latin letters for those that look so."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c) not in ("Cf", "Mn"))
    return plain.translate(_LATIN)


def _as_written(text: str) -> str:
    """``text`` in one form of Unicode and without characters nobody sees. Letters that only look alike stay apart."""
    return "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf")


def _typed_words(text: str) -> list[str]:
    return _WORD.findall(_seen(text))


def _folded(word: str) -> str:
    return _UMLAUT.sub(r"\1", word.casefold())


def _words(text: str) -> list[str]:
    return [_folded(word) for word in _typed_words(text)]


_CAPITAL_ONLY = frozenset(_words(_EVERYDAY_NAMES))


@dataclass(frozen=True)
class Phrases:
    """Words, or words in a row, to find in a text: whole words, in any case, with or without umlauts."""

    by_first_word: Mapping[str, frozenset[tuple[str, ...]]]
    #: Single words that count only when they are written with a capital.
    capital_only: frozenset[tuple[str, ...]] = frozenset()

    @classmethod
    def of(cls, phrases: Iterable[str]) -> Self:
        return cls._index(tuple(_words(phrase)) for phrase in phrases)

    @classmethod
    def of_people(cls, names: Iterable[str]) -> Self:
        """A full name, and each part of it that is long enough; also in the genitive ("Maltes Küche")."""
        forms = (
            form for name in names for phrase in cls._name_forms(_words(name)) for form in (phrase, _genitive(phrase))
        )
        everyday = ((word,) for word in _CAPITAL_ONLY)
        return cls._index(forms, frozenset(form for word in everyday for form in (word, _genitive(word))))

    @staticmethod
    def _name_forms(words: list[str]) -> Iterator[tuple[str, ...]]:
        if len(words) > 1:
            yield tuple(words)
        yield from ((word,) for word in words if _names_alone(word))

    @classmethod
    def _index(cls, phrases: Iterable[tuple[str, ...]], capital_only: frozenset[tuple[str, ...]] = frozenset()) -> Self:
        found: dict[str, set[tuple[str, ...]]] = {}
        for phrase in filter(None, phrases):
            found.setdefault(phrase[0], set()).add(phrase)
        return cls({first: frozenset(rest) for first, rest in found.items()}, capital_only)

    def occur_in(self, text: str) -> bool:
        typed = _typed_words(text)
        words = [_folded(word) for word in typed]
        return any(
            tuple(words[at : at + len(phrase)]) == phrase
            and (phrase not in self.capital_only or typed[at][0].isupper())
            for at, word in enumerate(words)
            for phrase in self.by_first_word.get(word, ())
        )


def _names_alone(word: str) -> bool:
    return len(word) >= _SHORTEST_NAME and not word.isdigit() and word not in _PARTICLES


def _names_street(word: str, before: str) -> bool:
    if word in _EVERYDAY_PLACES:
        return before in _AT_A_PLACE
    return word == _RING or word.endswith(_STREET_ENDINGS)


def text_digest(text: str) -> str:
    """Stands for exactly this text. It is made of nothing but the text, so it tells nobody what was found in it."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _genitive(phrase: tuple[str, ...]) -> tuple[str, ...]:
    return (*phrase[:-1], f"{phrase[-1]}s")


@dataclass(frozen=True)
class TextFinding:
    """A field of the profile and what its text may contain. Never the words that were found.

    With the digest of the text it is also what a person confirms: of a text that changed meanwhile, or of a hint
    they were not shown, nothing is confirmed.
    """

    field: str
    hint: TextHint
    digest: str

    @property
    def answer(self) -> str:
        """How it is stored that somebody answered for this hint of this text, and for no other one (PS-SOC-072)."""
        return f"{self.hint.value}:{self.digest}"


def answered_digest(answer: str) -> str:
    """The digest of the text in a stored ``TextFinding.answer``."""
    return answer.rpartition(":")[2]


#: The setting whose change brings another text, or one at all, before the public.
_SHOWN_BY: Mapping[str, str] = {
    "location_label": "location_disclosure",
    "common_name": "language",
    "cultivar": "show_cultivar",
}


class PublicTextRulesEngine:
    # ── Steps ─────────────────────────────────────────────────────────

    @staticmethod
    def looks_like_address(text: str) -> bool:
        """A house number beside a street, or a postal code (PS-PRI-011)."""
        words = _words(text)
        for at, word in enumerate(words):
            before, after = words[at - 1] if at else "", words[at + 1] if at + 1 < len(words) else ""
            is_numbered = after in _BEFORE_THE_NUMBER and at + 2 < len(words)
            number = words[at + 2] if is_numbered else after
            is_house = word in _HOUSE and (is_numbered or word != "haus")
            if (is_house or _names_street(word, before)) and _HOUSE_NUMBER.fullmatch(number):
                return True
            following = words[at + 1 : at + 1 + _STREET_WORD_WITHIN]
            if _HOUSE_NUMBER.fullmatch(word) and not _STREET_WORDS.isdisjoint(following):
                return True
            if _POSTAL_CODE.fullmatch(word) and after not in _UNITS:
                return True
        return _POSTAL_CODE_WITH_COUNTRY.search(text) is not None

    @classmethod
    def has_outside_link(cls, text: str, allowed: Collection[str]) -> bool:
        """A web or mail address that is none of ``allowed`` (PS-SOC-070 step 2).

        What looks like an address is one. But it is an allowed one only letter for letter: an address with a
        Cyrillic "o" leads somewhere else.
        """
        known = {cls._bare(address) for address in allowed}
        # "。" separates the parts of a host name too, and NFKD leaves it alone.
        tokens: list[str] = _BETWEEN_ADDRESSES.split(_as_written(text).replace("。", "."))
        return any(cls._is_address(_seen(token)) and cls._bare(token) not in known for token in tokens)

    @staticmethod
    def _is_address(token: str) -> bool:
        lowered = token.casefold().lstrip("@")  # "@mona@example.social" is an address of the fediverse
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
        return _SCHEME.sub("", _as_written(address)).strip("/.:!?*_")

    # ── A profile ─────────────────────────────────────────────────────

    @staticmethod
    def texts_of(
        identity: PlantIdentity, own_names: Mapping[str, str], changed: Collection[str] | None = None
    ) -> dict[str, str]:
        """The texts of a profile that other people would read, by field; with ``changed`` only those it is about.

        ``own_names`` are those the garden gave its species and cultivar, by their field in the public profile. A
        change of ``links`` asks for all texts: the links decide which addresses a text may name.
        """
        shows_place = identity.location_disclosure != LocationDisclosure.NONE
        texts = {
            "display_name": identity.display_name,
            "bio": identity.bio,
            "ambience_text": identity.ambience_text,
            "origin_text": identity.origin_text,
            "location_label": identity.location_label if shows_place else None,
            **own_names,
            **{f"links.{number}.label": link.label for number, link in enumerate(identity.links)},
        }
        asked = frozenset(changed or ())
        everything = changed is None or "links" in asked
        return {
            field: text
            for field, text in texts.items()
            if text and (everything or field in asked or _SHOWN_BY.get(field) in asked)
        }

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
            digest = text_digest(text)
            found += [TextFinding(field, hint, digest) for hint, is_found in hints.items() if is_found]
        return found
