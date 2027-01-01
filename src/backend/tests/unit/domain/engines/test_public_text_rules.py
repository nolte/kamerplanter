"""REQ-055 PS-SOC-072, PS-PRI-011, PS-PRI-030, F-40 acceptance-5 — what a public text is asked about."""

from __future__ import annotations

from time import perf_counter

import pytest

from app.common.enums import TextHint
from app.common.exceptions import IdentityTextHintsError
from app.data_access.external.social_blocklist import read_social_blocklist
from app.domain.engines.public_text_rules_engine import Phrases, PublicTextRulesEngine, TextFinding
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
    ],
)
def test_it_names_an_outside_address(text) -> None:
    assert PublicTextRulesEngine.has_outside_link(text, [OWN, "https://blog.example/mona"])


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


def _identity(**fields) -> PlantIdentity:
    return PlantIdentity.model_validate(
        {"tenant_key": "t", "plant_instance_key": "p", "public_slug": "mona", "display_name": "Mona", **fields}
    )


def _findings(identity: PlantIdentity, changed=None) -> list[TextFinding]:
    return PublicTextRulesEngine.findings(
        PublicTextRulesEngine.texts_of(identity, changed),
        links=identity.links,
        own_address=OWN,
        people=Phrases.of_people(["Malte"]),
        blocked=Phrases.of(["verkaufen"]),
    )


def test_every_text_is_asked_for_every_hint() -> None:
    bad = "Ostweg 3 Malte x.de verkaufen"
    texts = {name: bad for name in ("display_name", "bio", "ambience_text", "origin_text", "location_label")}
    identity = _identity(
        **texts, links=[IdentityLink(label="Blog", url="https://a.example"), {"label": bad, "url": "https://b.example"}]
    )
    assert set(_findings(identity)) == {
        TextFinding(field, hint) for field in (*texts, "links.1.label") for hint in TextHint
    }


def test_only_what_changed_is_asked_about_and_a_change_of_links_is_about_all() -> None:
    identity = _identity(bio="bei Malte", origin_text="Ostweg 3")
    assert _findings(identity, ["bio", "show_cultivar"]) == [TextFinding("bio", TextHint.PERSON_NAME)]
    assert _findings(identity, ["show_cultivar"]) == []
    assert len(_findings(identity, ["links"])) == 2


def test_the_answer_never_says_which_word_it_is_about_nor_uses_the_words_of_the_list() -> None:
    """PS-ACC-078; a name in the answer could be one the caller is not shown."""
    error = IdentityTextHintsError((finding.field, finding.hint) for finding in _findings(_identity(bio="bei Malte")))
    assert (error.status_code, error.error_code) == (409, "identity.text_hints")
    assert [(d["field"], d["hint"], d["code"]) for d in error.details] == [
        ("bio", "person_name", "identity.text_hints")
    ]
    everything = IdentityTextHintsError([("bio", hint) for hint in TextHint])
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
