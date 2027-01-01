"""REQ-055 §9.2 (F-39) — what the texts and links of a profile may hold: what is checked is what is stored."""

from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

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
@pytest.mark.parametrize("line", [DisplayName, AmbienceText, OriginText, LocationLabel], ids=str)
def test_a_line_holds_no_character_that_hides_or_turns_the_text(line, hidden) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(line).validate_python(f"Mona{hidden}anoM")
    with pytest.raises(ValidationError):
        IdentityLink(label=f"Mona{hidden}anoM", url="https://example.org")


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
