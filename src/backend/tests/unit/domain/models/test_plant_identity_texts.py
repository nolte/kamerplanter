"""REQ-055 §9.2 (F-39) — what the texts and links of a profile may hold: what is checked is what is stored."""

from __future__ import annotations

import sys
import unicodedata

import pytest
from pydantic import TypeAdapter, ValidationError

from app.common.link_url import link_url_error
from app.domain.models.plant_identity import (
    AmbienceText,
    Bio,
    DisplayName,
    HttpsUrl,
    IdentityLink,
    LocationLabel,
    OriginText,
)

HIDDEN = ["\x00", "\x1b", "\x7f", "\x85", "\u2028", "\u2029", "\u202e", "\u2066", "\u200f"]


@pytest.mark.parametrize("hidden", [*HIDDEN, "\n", "\t"], ids=ascii)
@pytest.mark.parametrize(
    "line", [DisplayName, AmbienceText, OriginText, LocationLabel], ids=["name", "ambience", "origin", "location"]
)
def test_a_line_holds_no_character_that_hides_or_turns_the_text(line, hidden) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(line).validate_python(f"Mona{hidden}anoM")
    with pytest.raises(ValidationError):
        IdentityLink(label=f"Mona{hidden}anoM", url="https://example.org")


@pytest.mark.parametrize(
    "name", ["\u200b", " \u200b\ufeff", "\u2060\u00ad", "\ufe0f", "\u3164", "\u2800", "\u0301"], ids=ascii
)
def test_a_name_shows_something(name) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(DisplayName).validate_python(name)
    with pytest.raises(ValidationError):
        IdentityLink(label=name, url="https://example.org")


@pytest.mark.parametrize("name", ["👩\u200d🌾", "❤\ufe0f", "Mo\u200bna", "می\u200cخواهم", "!", "é"], ids=ascii)
def test_a_name_may_join_what_it_shows(name) -> None:
    assert TypeAdapter(DisplayName).validate_python(name) == name


@pytest.mark.parametrize("hidden", HIDDEN, ids=ascii)
def test_the_description_has_lines_but_nothing_hidden(hidden) -> None:
    bio = TypeAdapter(Bio)
    assert bio.validate_python("Zeile 1\r\nZeile 2\n\nمرحبا 👩\u200d🌾") == "Zeile 1\nZeile 2\n\nمرحبا 👩\u200d🌾"
    with pytest.raises(ValidationError):
        bio.validate_python(f"Zeile 1\nZeile{hidden} 2")


@pytest.mark.parametrize(
    "url",
    [
        'https://e\tvil.ex\nample/a"b',
        "https://good.com\\.evil.com",
        "https://a b.com",
        "https://a:99999/",
        "https://.",
        "https://\u202ecom.x",
        "https://localhost:8529/_api",
        "https://[::1]/",
        "https://169.254.1.1/",
        "http://example.org",
        "javascript:alert(1)",
        "https://",
        "https:///example.org",
        "https:example.org",
        "https://example.org:99999/",
        "https://example.org:x/",
        "https://example.org:0/",
        "https://me@example.org/",
        "https://me:pw@example.org/",
        "https://@example.org/",
        "https://example.org/<b>",
        'https://example.org/"onclick=',
        "https://example.org/a\u200bb",
        "https://example.org/a\u2028b",
        "https://exam\u200bple.org/",
        "https://example..org/",
        "https://example.org./",
        "https://-example.org/",
        "https://exa_mple.org/",
        "https://example%2eorg/",
        f"https://{'a' * 64}.org/",
        "https://intranet/",
        "https://app.localhost/",
        "https://nas.local/",
        "https://nas.LOCAL/",
        "https://kp.internal/",
        "https://fritz.box/",
        "https://router.lan/",
        "https://router.home.arpa/",
        "https://metadata.google.internal/",
        "https://127.0.0.1/",
        "https://127.1/",
        "https://2130706433/",
        "https://0x7f.0x1/",
        "https://１２７.0.0.1/",
        "https://127。0。0。1/",
        "https://ｌocalhost/",
        "https://[fe80::1%25eth0]/",
        "https://192.168.1.\U0001fbf1/",
        "https://router.\U0001f13b\U0001f13e\U0001f132\U0001f130\U0001f13b/",
        "https://fritz.\U0001f131\U0001f13e\U0001f147/",
    ],
    ids=ascii,
)
def test_a_link_that_is_refused(url) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(HttpsUrl).validate_python(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.org",
        "https://example.org/",
        "https://example.org:8443/a/b?c=d&e=ä#f",
        "https://sub.example-site.co.uk/@mona",
        "https://münchen.de/garten",
        "https://xn--mnchen-3ya.de/",
        "https://例え.テスト/",
        "https://straße.de/",
        "HTTPS://Example.org/A",
        "https://1und1.de/",
        "https://mona.garden",
    ],
)
def test_a_link_that_is_stored_as_it_was_sent(url) -> None:
    assert TypeAdapter(HttpsUrl).validate_python(f"  {url} ") == url


def test_no_other_spelling_of_a_letter_leads_into_a_local_network() -> None:
    """Every character a browser may read as an ASCII letter, a digit or a dot, in the place of that character."""
    hosts = [
        *("192.168.1.1", "10.20.30.45", "172.16.0.9", "0x7f.1", "127.86.0.1"),
        *("app.localhost", "x.localdomain", "router.local", "kp.internal", "x.intranet", "x.private", "x.corp"),
        *("x.lan", "x.home", "x.home.arpa", "fritz.box", "localhost", "intranet"),
    ]
    spellings = {
        char: read
        for char in map(chr, range(0x80, sys.maxunicode + 1))
        if (read := unicodedata.normalize("NFKC", char).casefold()).isascii() and read.replace(".", "").isalnum()
    }
    spellings |= dict.fromkeys("\u3002\uff0e\uff61", ".")
    assert len(spellings) > 1000
    accepted = [
        ascii(link)
        for char, read in spellings.items()
        for host in hosts
        if read in host and link_url_error(link := f"https://{host.replace(read, char, 1)}/") is None
    ]
    assert accepted == []
