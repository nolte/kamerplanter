"""REQ-055 PS-SOC-072, PS-PRI-011, PS-PRI-030, F-40 acceptance-5 — what a public text is asked about."""

from __future__ import annotations

import re
from time import perf_counter

import pytest

from app.common.enums import TextHint
from app.common.exceptions import IdentityTextHintsError
from app.data_access.external.social_blocklist import read_social_blocklist
from app.domain.engines.public_projection_engine import _ALT_TEXTS, _TEXTS
from app.domain.engines.public_text_rules_engine import (
    NameMarks,
    Phrases,
    PublicTextRulesEngine,
    TextFinding,
    text_digest,
)
from app.domain.models.plant_identity import IdentityLink, PlantIdentity

OWN = "https://kamerplanter.example/p/mona"


@pytest.mark.parametrize(
    "text",
    [
        "Ostweg 3 – Besuch Meier",
        "Steht in der Hauptstraße 12a.",
        "HAUPTSTRASSE 12",
        "Hauptstr. 12",
        "Am Markt 5",
        "Am Ring 5",
        "Kaiserring 7",
        "Königsallee 101",
        "Koenigsallee 101",
        "Ost\u00adweg 3",
        "12 Main Street",
        "221b Baker Street",
        "7 Park Avenue",
        "12 rue Lepic",
        "20095 Hamburg",
        "in 20095",
        "A-1010 Wien",
        "CH-8001 Zürich",
        "Ostweg Nr. 3",
        "Ostweg, Hausnummer 3",
        "Hausnummer 5",
        "Haus-Nr. 5",
        "Hauptstraße12",
        "Lindenweg12a",
        "H\u0430uptstraße 12",
        "Im Hof 3",
        "Beim Markt 7b",
        "Zum Hof 2",
    ],
)
def test_it_looks_like_an_address(text) -> None:
    assert PublicTextRulesEngine.looks_like_address(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Ostfenster, hell",
        "Seit 2024 bei uns, 3 neue Blätter.",
        "Auf dem Weg nach oben",
        "Auf dem richtigen Weg: 2024 kamen Blätter",
        "Flowering 3 weeks, watering 2 times, during 3 months",
        "Braucht 10000 Lux und 12500 Lux am Mittag",
        "10000 Samen",
        "12 cm am Straßenrand",
        "a 2024 cutting",
        "Telefon 0123456789",
        "Der lange Weg 3 Jahre später",
        "Markt 3 Tomaten",
        "Auf Platz 2",
        "Hof 3 Hühner",
        "Ableger Nr. 3",
        "Haus 3",
        "Hausnummer",
        "Ostweg Nr.",
    ],
)
def test_it_does_not_look_like_an_address(text) -> None:
    assert not PublicTextRulesEngine.looks_like_address(text)


@pytest.mark.parametrize(
    "text",
    [
        "Mehr auf https://evil.example/x",
        "HTTP://EVIL.EXAMPLE",
        "www.evil.example",
        "shop.de",
        "SHOP.DE",
        "(siehe instagram.com/mona)",
        "zu Hause:example.garden/beet",
        "ｅｖｉｌ．ｃｏｍ",
        "evil。com",
        "ev\u200bil.com",
        "lena@example.org",
        "mailto:lena@example.org",
        "https://kamerplanter.example/p/other",
        "https://evil.example/p/mona",
        "müller.de",
        "@mona@mastodon.social",
        "Folgt @@mona@mastodon.social!",
        "https://kamerpl\u0430nter.example/x",
        "\u0435xample.\u0441om",
    ],
)
def test_it_names_an_outside_address(text) -> None:
    assert PublicTextRulesEngine.has_outside_link(text, [OWN, "https://blog.example/mona"])


@pytest.mark.parametrize(
    "text",
    [
        "https://bl\u043eg.example/mona",  # Cyrillic "o"
        "bl\u043eg.example/mona",
        "https://bl\u00f6g.example/mona",
        "https://blo\u0301g.example/mona",
    ],
)
def test_an_address_that_only_looks_like_an_allowed_one_is_outside(text: str) -> None:
    assert PublicTextRulesEngine.has_outside_link(text, [OWN, "https://blog.example/mona"])


@pytest.mark.parametrize(
    "text", ["https://bl\u00f6g.example", "https://blo\u0308g.example", "https://bl\u00f6g.\u200bexample"]
)
def test_an_allowed_address_is_known_however_its_accents_are_stored(text: str) -> None:
    assert not PublicTextRulesEngine.has_outside_link(text, ["https://bl\u00f6g.example"])


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Im Topf.Es wächst. z.B. so, u.a. hier.",
        "3.5 cm, 12.5.2024",
        "und/oder",
        "@mona",
        "Mein Blog: https://blog.example/mona.",
        "blog.example/mona/",
        "(http://blog.example/mona)",
        OWN,
        "kamerplanter.example/p/mona",
    ],
)
def test_it_names_no_outside_address(text) -> None:
    assert not PublicTextRulesEngine.has_outside_link(text, [OWN, "https://blog.example/mona"])


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("Malte", "Seit 2024 bei Malte"),
        ("malte", "MALTE gießt"),
        ("Malte", "Maltes Küche"),
        ("Malte Schulz", "Von Malte bekommen"),
        ("Malte Schulz", "Familie Schulz"),
        ("Jörg Müller", "Joerg Mueller war hier"),
        ("Joerg Mueller", "bei Jörg"),
        ("Jörg Müller", "bei Jo\u0308rg"),
        ("René", "Rene gießt"),
        ("Groß", "bei Gross"),
        ("Anna-Lena", "Lena gießt"),
        ("Al Bo", "von Al Bo"),
        ("Erika von Stein", "bei Stein"),
        ("Malte", "Ma\u200blte"),
        ("Malte", "bei M\u0430lte"),
        ("M\u0430lte", "bei Malte"),
        ("Malte", "malte2 gießt"),
        ("Malte2", "bei Malte"),
        ("Anna Klein", "bei Klein"),
        ("Anna Klein", "KLEINS Garten"),
        ("Anna Klein", "anna klein"),
        ("Groß", "Familie Groß"),
        ("Jan Grün", "von Gruen"),
        ("Jan Klein", "\u041alein"),
    ],
)
def test_a_name_is_found_however_it_is_written(name, text) -> None:
    assert Phrases.of_people([name]).occur_in(text)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("Al", "Al dente, also alles"),
        ("Al Bo", "Al dente"),
        ("Ute", "Gute Erde, heute minutenlang"),
        ("Erika von Stein", "Ableger von Oma"),
        ("Garten 2024", "Seit 2024 hier"),
        ("Malte", "Maltese cross"),
        ("Anna Klein", "ist noch klein"),
        ("Groß", "schon ganz groß und gross"),
        ("Jan Grün", "wird grün, später gruen"),
        ("Rosa Lang", "rosa Blüten, lang gestielt"),
        ("Will Rose", "it will rise, a rose"),
        ("", "Irgendwas"),
        ("🌵", "Irgendwas 🌵"),
    ],
)
def test_a_short_or_common_part_is_no_name(name, text) -> None:
    assert not Phrases.of_people([name]).occur_in(text)


def test_the_operators_terms(tmp_path) -> None:
    file = tmp_path / "terms.txt"
    file.write_text("\ufeff# what we ask about\n\nGewinnspiel\nzu verkaufen # offers\n", encoding="utf-8")
    terms = read_social_blocklist(str(file))
    assert all(terms.occur_in(text) for text in ("GEWINNSPIEL!", "Ableger  zu\nverkaufen"))
    assert not any(
        terms.occur_in(text) for text in ("Gewinnspiele", "zu viel verkaufen", "offers", "what we ask about")
    )
    assert not read_social_blocklist("").occur_in("Gewinnspiel")
    with pytest.raises(FileNotFoundError):
        read_social_blocklist(str(tmp_path / "gone.txt"))
    file.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(UnicodeDecodeError):
        read_social_blocklist(str(file))


# ── A profile ─────────────────────────────────────────────────────────


MARKS = NameMarks("a-secret-of-the-tests")


def _identity(**fields) -> PlantIdentity:
    return PlantIdentity.model_validate(
        {"tenant_key": "t", "plant_instance_key": "p", "public_slug": "mona", "display_name": "Mona", **fields}
    )


def _findings(identity: PlantIdentity, changed=None, names=None) -> list[tuple[str, TextHint]]:
    found = PublicTextRulesEngine.findings(
        PublicTextRulesEngine.texts_of(identity, names or {}, changed),
        links=identity.links,
        own_address=OWN,
        people=Phrases.of_people(["Malte"]),
        blocked=Phrases.of(["verkaufen"]),
        marks=MARKS,
    )
    return [(finding.field, finding.hint) for finding in found]


def test_every_text_is_asked_for_every_hint() -> None:
    bad = "Ostweg 3 Malte x.de verkaufen"
    texts = {name: bad for name in ("display_name", "bio", "ambience_text", "origin_text", "location_label")}
    identity = _identity(
        **texts,
        location_disclosure="city",
        links=[IdentityLink(label="Blog", url="https://a.example"), {"label": bad, "url": "https://b.example"}],
    )
    assert set(_findings(identity)) == {(field, hint) for field in (*texts, "links.1.label") for hint in TextHint}


def test_only_what_changed_is_asked_about_and_a_change_of_links_is_about_all() -> None:
    identity = _identity(bio="bei Malte", origin_text="Ostweg 3")
    assert _findings(identity, ["bio", "show_cultivar"]) == [("bio", TextHint.PERSON_NAME)]
    assert _findings(identity, ["show_cultivar"]) == []
    assert len(_findings(identity, ["links"])) == 2


def test_a_place_is_asked_about_when_it_is_shown() -> None:
    hidden, shown = (_identity(location_label="Ostweg 3", location_disclosure=level) for level in ("none", "city"))
    found = [("location_label", TextHint.ADDRESS)]
    assert _findings(hidden) == _findings(hidden, ["location_label"]) == _findings(hidden, ["links"]) == []
    assert (
        _findings(shown) == _findings(shown, ["location_label"]) == _findings(shown, ["location_disclosure"]) == found
    )
    assert _findings(shown, ["bio"]) == []


@pytest.mark.parametrize(
    ("field", "setting"), [("scientific_name", None), ("common_name", "language"), ("cultivar", "show_cultivar")]
)
def test_a_name_the_garden_gave_is_asked_about_when_it_comes_before_others(field, setting) -> None:
    found = [(field, TextHint.PERSON_NAME)]
    names = {field: "Maltes Tomate"}
    assert _findings(_identity(), names=names) == found
    for changed in ("bio", "language", "show_cultivar"):
        assert _findings(_identity(), [changed], names) == (found if changed == setting else [])


def test_what_is_confirmed_is_this_hint_about_exactly_this_text() -> None:
    def of(bio: str) -> TextFinding:
        identity = _identity(bio=bio)
        (finding,) = PublicTextRulesEngine.findings(
            PublicTextRulesEngine.texts_of(identity, {}),
            links=(),
            own_address=OWN,
            people=Phrases.of_people(["Malte", "Lena"]),
            blocked=Phrases.of(()),
            marks=MARKS,
        )
        return finding

    assert of("bei Malte") == of("bei Malte")
    assert of("bei Malte") != of("bei Lena")
    assert of("bei Malte").digest == text_digest("bei Malte"), "of the text alone, which the caller knows"


def test_the_answer_never_says_which_word_it_is_about_nor_uses_the_words_of_the_list() -> None:
    """PS-ACC-078; a name in the answer could be one the caller is not shown."""
    error = IdentityTextHintsError(
        (*found, text_digest("bei Malte")) for found in _findings(_identity(bio="bei Malte"))
    )
    assert (error.status_code, error.error_code) == (409, "identity.text_hints")
    assert [(d["field"], d["hint"], d["code"]) for d in error.details] == [
        ("bio", "person_name", "identity.text_hints")
    ]
    everything = IdentityTextHintsError([("bio", hint, "0" * 16) for hint in TextHint])
    said = f"{everything.message} {everything.details}".lower()
    assert "malte" not in said
    for word in (
        "member",
        "mitglied",
        "user",
        "nutzer",
        "admin",
        "slug",
        "identität",
        "policy",
        "unlisted",
        "mastodon",
    ):
        assert word not in said.replace("identity.text_hints", ""), word


@pytest.mark.parametrize(
    "unit",
    [
        "a",
        "a.",
        "a-",
        "1 ",
        "12345",
        "weg ",
        "@",
        "www.",
        "a@",
        "://",
        "\u0308",
        "\u0307\u0323",
        "ue",
        "\ufdfa",
        ".a/",
        "A-1",
        "s s ",
    ],
)
def test_the_time_grows_with_the_text_and_not_faster(unit) -> None:
    """Far beyond the 500 characters a text can have, so that a quadratic step would take minutes."""
    text = (unit * 50_000)[:50_000]
    people = Phrases.of_people(["a a a a b", "s s s t", "1 1 1 2"])
    started = perf_counter()
    PublicTextRulesEngine.looks_like_address(text)
    PublicTextRulesEngine.has_outside_link(text, [OWN])
    people.occur_in(text)
    assert perf_counter() - started < 10


def _answers(
    people: list[str], text: str = "Malte mit Ostrid", secret: str = "a-secret-of-the-tests"
) -> frozenset[str]:
    found = PublicTextRulesEngine.findings(
        {"title": text},
        links=(),
        own_address=OWN,
        people=Phrases.of_people(people),
        blocked=Phrases.of(()),
        marks=NameMarks(secret),
    )
    return frozenset(answer for finding in found for answer in finding.answers)


def test_an_answer_is_for_each_person_and_names_none() -> None:
    both = _answers(["Malte Berg", "Ostrid"])
    assert _answers(["Malte Berg"]) < both and len(both) == 2
    assert _answers(["Malte Berg", "Malte Tal"]) > _answers(["Malte Berg"]), "another person of the same first name"
    assert not _answers(["Malte"], "Hier ist Malte") & _answers(["Malte"]), "in another text it is another mark"
    assert not _answers(["Malte"], secret="another") & _answers(["Malte"]), "nobody can try names without the secret"
    assert "malte" not in str(both).lower()


def test_no_word_of_an_event_is_part_of_a_name() -> None:
    """Else a member with an everyday name could keep the ordinary texts of a garden off its page."""
    spoken = [text for by_language in (*_TEXTS.values(), _ALT_TEXTS) for text in by_language.values()]
    words = {word for text in spoken for word in re.findall(r"[^\W\d_]+", text.replace("{plant}", ""))}
    assert len(words) > 50
    found = {word.lower() for word in words if Phrases.of_people([f"Xaver {word}"]).occur_in(word.title())}
    assert found == {"neue"}, "people are called Neu: a name that stays unseen is worse than a question too many"


def test_an_everyday_name_counts_as_a_whole() -> None:
    people = Phrases.of_people(["Das Blatt Neue", "Blatt"])
    assert len(people.people_in("Hier war Das Blatt Neue")) == 2
    assert len(people.people_in("Das neue Blatt")) == 1, "only the one who is called just that"
    assert people.occur_in("Bei Blatt")
    assert not Phrases.of_people(["Maria Blatt"]).occur_in("Ein Blatt")
    assert Phrases.of_people(["Maria Blatt"]).occur_in("Maria gießt")


@pytest.mark.parametrize("text", ["Besuch bei Will", "Frau Neu war da"])
def test_a_name_that_is_an_ordinary_word_too_counts_with_a_capital(text) -> None:
    people = Phrases.of_people(["Will Neu"])
    assert people.occur_in(text)
    assert not people.occur_in("it will rise, neu getopft")
