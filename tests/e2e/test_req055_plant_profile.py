"""E2E tests for REQ-055 §25.2-§25.4 — the "Profil" tab of a plant: from "no profile yet" to the shared link (F-43), and
what the profile tells (F-44), and its extras: views, the year in numbers, then and now, a photo for it (F-45).

Spec-TC Mapping (test TC -> spec/e2e-testcases/TC-REQ-055.md):
  TC-055-001  ->  TC-055-001  Leerer Zustand „Gib Mona ein Profil" mit Beispielkarte und Bestand
                  TC-055-043, TC-055-045 partial: no word about Mastodon, in light mode too
  TC-055-002  ->  TC-055-002  Profil in 3 Schritten — „Jeder mit dem Link", Vorschau mit eigenem Foto, Link kopieren
                  TC-055-005  Sichtprüfung der Begriffe im Link-Pfad
  TC-055-003  ->  TC-055-003  Haushalts-Default — „Speichern" statt Link
  TC-055-004  ->  TC-055-004  Anstoß nach dem ersten Foto — einmalig und abweisbar
  TC-055-007  ->  TC-055-007  „Foto zum Profil" — ein Tippen, sofort sichtbar
  TC-055-010  ->  TC-055-010  „Link neu erzeugen" — alter Link ist ungültig
  TC-055-011  ->  TC-055-011  „Profil verbergen" — Seite nicht mehr erreichbar
                  partial: the address of the picture is covered by the integration suite
  TC-055-012  ->  TC-055-012  Link teilen und Vorschau-Dialog „So sieht der Link in WhatsApp aus"
  TC-055-013  ->  TC-055-013  „Für alle im Netz auffindbar" mit Wer-sieht-was und Foto-Hinweis
  TC-055-014  ->  TC-055-014  Aufrufzähler nur für Verwalter
                  partial: the viewer, who sees no number, is a vitest and covered by the integration suite
  TC-055-015  ->  TC-055-015  Jahresrückblick
                  partial: only photos can be given a day of last year; the counts of waterings and new leaves of
                  last year are covered by the integration suite and a vitest
  TC-055-016  ->  TC-055-016  Vorher/Nachher
  TC-055-017  ->  TC-055-017  Adresse ändern — alter Link leitet weiter
  TC-055-018  ->  TC-055-018  Adresse ungültig, vergeben oder zu oft geändert
  TC-055-020  ->  TC-055-020  Profil löschen mit Bestätigung
                  partial: no Mastodon part before Sprint 18; the grower's case is a vitest
  TC-055-021  ->  TC-055-021  Cannabis — Stufen „Link" und „auffindbar" gesperrt
                  partial: no Mastodon part before Sprint 18
  TC-055-048  ->  TC-055-048  Ein einzelnes Ereignis freigeben und zurücknehmen
                  partial: the entry added later is covered by the integration suite and a vitest
  TC-055-049  ->  TC-055-049  Regeln je Art von Ereignis: eigenes Foto sofort, Schalter, Regel, Standard
                  partial: one grower; an address in a title is asked about like a name, and the name of another
                  person is covered by the integration suite
  TC-055-051  ->  TC-055-051  „Foto zum Profil", wenn eigene Fotos nicht sofort erscheinen

Every case has a plant of its own. The public page reads no session (test_req055_public_profile.py opens it without
one), so these cases open it in the browser that created it.
"""

from __future__ import annotations

import struct
import urllib.request
import zlib
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from ._auth_helpers import own_account
from ._garden_plan_helpers import species, tenant_request, unique_tag, utc_today
from .pages import (
    PlantPhotoGalleryPage,
    PlantProfilePage,
    PlantTimelinePage,
    PublicPlantPage,
)
from .pages.field_mode_page import set_phone_viewport

_FIXTURES = Path(__file__).parent / "fixtures"
# Two files: the same bytes again are the same photo to the server, and the gallery would not grow.
PHOTOS = (_FIXTURES / "sample_plant_photo.png", _FIXTURES / "second_plant_photo.png")

INTERNAL = "Nur in diesem Garten"
UNLISTED = "Jeder mit dem Link"
PUBLIC = "Für alle im Netz auffindbar"
PHOTO_HINT = (
    "Auf deinen Fotos können Fenster, Straßenschilder oder Personen zu sehen sein. "
    "Schau kurz drüber."
)
NEVER_SEEN = (
    "Das sehen sie nie: Sensorwerte, wie viel du gießt oder düngst, welche Mittel du nimmst "
    "und den Text deiner Tagebucheinträge."
)
OWN_ACTIONS = "Neue Fotos und Meilensteine stehen meist sofort auf einem geteilten Profil"
OWN_WORDS = "Dein Name und dein Wohnort stehen nur drin, wenn du sie selbst einträgst."
#: PS-ACC-078. The texts themselves are guarded in profileVocabulary.test.ts; here it is the page as a whole.
FORBIDDEN = ("Mastodon", "Provider", "Policy", "Slug", "Allowlist", "unlisted", "Identität")


@pytest.fixture
def profile(browser: WebDriver, base_url: str) -> PlantProfilePage:
    return PlantProfilePage(browser, base_url)


@pytest.fixture
def visitor(browser: WebDriver, base_url: str) -> PublicPlantPage:
    return PublicPlantPage(browser, base_url)


@pytest.fixture
def timeline(browser: WebDriver, base_url: str) -> PlantTimelinePage:
    return PlantTimelinePage(browser, base_url)


@pytest.fixture
def gallery(browser: WebDriver, base_url: str) -> PlantPhotoGalleryPage:
    return PlantPhotoGalleryPage(browser, base_url)


def _call(
    base_url: str,
    seed: dict,
    method: str,
    path: str,
    data: dict | None = None,
    *,
    expect: int = 200,
) -> dict:
    status, body = tenant_request(base_url, seed, method, path, data)
    assert status == expect and isinstance(body, dict), (
        f"{method} {path} answered {status}: {body!r}"
    )
    return body


def _plant(base_url: str, seed: dict, scientific_name: str = "Ocimum basilicum") -> tuple[str, str]:
    """A fresh plant; its key and its name."""
    tag = unique_tag().lower()
    name = f"Mona {tag}"
    body = _call(
        base_url,
        seed,
        "POST",
        "/plant-instances",
        {
            "instance_id": f"PT-{tag}",
            "species_key": species(base_url, seed, scientific_name)["key"],
            "plant_name": name,
            "planted_on": utc_today().isoformat(),
        },
        expect=201,
    )
    return body["key"], name


@pytest.fixture
def plant(base_url: str, e2e_seed_data: dict) -> Callable[..., tuple[str, str]]:
    def _create(scientific_name: str = "Ocimum basilicum") -> tuple[str, str]:
        return _plant(base_url, e2e_seed_data, scientific_name)

    return _create


@pytest.fixture
def shared_plant(base_url: str, e2e_seed_data: dict) -> Callable[[str], tuple[str, str, str]]:
    """A fresh plant that has a profile of the given level; its key, its name and the address it chose."""

    def _create(level: str) -> tuple[str, str, str]:
        key, name = _plant(base_url, e2e_seed_data)
        slug = f"e2e-{unique_tag().lower()}"
        path = f"/plant-instances/{key}/identity"
        _call(
            base_url,
            e2e_seed_data,
            "POST",
            path,
            {"display_name": name, "public_slug": slug},
            expect=201,
        )
        _call(base_url, e2e_seed_data, "PUT", f"{path}/visibility", {"visibility": level})
        return key, name, slug

    return _create


def _upload(gallery: PlantPhotoGalleryPage, plant_key: str, count: int) -> None:
    gallery.open(plant_key)
    gallery.open_upload_dialog()
    gallery.select_file(str(PHOTOS[count - 1]))
    gallery.wait_for_upload_preview()
    gallery.confirm_upload()
    gallery.wait_for_photo_count(count)


def _without_javascript(base_url: str, address: str) -> tuple[str, str]:
    """What the link preview of a messenger and a search engine read: the page and its word to search engines."""
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/p/{address}", headers={"User-Agent": "WhatsApp/2.23"}
    )
    with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 - the stack under test
        return response.read().decode(), response.headers.get("X-Robots-Tag") or ""


def _assert_everyday_words(profile: PlantProfilePage, where: str) -> None:
    shown = profile.text().casefold()
    found = [word for word in FORBIDDEN if word.casefold() in shown]
    assert not found, f"TC-055-005: {where} says {found}"


def test_tc_055_001_a_plant_without_a_profile_says_what_one_is(
    profile: PlantProfilePage,
    plant: Callable[..., tuple[str, str]],
    base_url: str,
    e2e_seed_data: dict,
    screenshot,
) -> None:
    """TC-055-001 — title, benefit, an example marked as one, and what the garden already knows of the plant."""
    key, name = plant()
    _call(
        base_url,
        e2e_seed_data,
        "POST",
        "/watering-logs",
        {"plant_keys": [key], "volume_liters": 0.5},
        expect=201,
    )
    profile.require_branch(profile.open(key), "empty", "plant without a profile")
    empty = profile.part("empty-state").text
    assert f"Gib {name} ein Profil" in empty
    assert f"Zeig Freunden, wie {name} wächst" in empty
    assert "Beispiel" in profile.part("example-card").text
    assert "1× gegossen" in profile.part("stock").text
    assert profile.part("create").is_displayed()
    profile.press("what-others-see")
    explained = profile.part("who-sees-what").text
    screenshot("055_001_01_empty", "Tab Profil ohne Profil")
    assert NEVER_SEEN in explained
    assert OWN_WORDS in explained
    _assert_everyday_words(profile, "the empty tab")


def test_tc_055_002_three_steps_lead_to_the_copied_link(
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    gallery: PlantPhotoGalleryPage,
    plant: Callable[..., tuple[str, str]],
    base_url: str,
    screenshot,
) -> None:
    """TC-055-002, TC-055-005 — name, level, preview with the own photo, and a link that opens the profile."""
    key, name = plant()
    _upload(gallery, key, 1)
    profile.require_branch(profile.open(key), "empty", "plant without a profile")

    profile.press("create")
    profile.part("step-1")
    assert f"ich bin {name}" in profile.part("tone-sample").text
    profile.press("tone-minimalist")
    profile.poll().until(
        lambda _d: f"{name} hat ein neues Blatt" in profile.part("tone-sample").text,
        "the sample sentence does not follow the switch",
    )
    screenshot("055_002_01_name", "Schritt 1: Name und Ton")
    _assert_everyday_words(profile, "step 1")

    profile.press("next")
    profile.part("step-2")
    assert profile.level("internal").is_selected(), "TC-055-002: the garden is the default"
    assert not profile.has("visibility-public"), "TC-055-002: the third level is behind more"
    assert not profile.has("photo-hint")
    profile.choose("unlisted")
    step = profile.part("step-2").text
    screenshot("055_002_02_level", "Schritt 2: Wer darf das sehen?")
    assert PHOTO_HINT in step
    assert "Den Link finden Suchmaschinen nicht." in step
    assert NEVER_SEEN in step
    assert OWN_ACTIONS in step, "F-44: what appears at once is said where the level is chosen"
    assert OWN_WORDS in step
    _assert_everyday_words(profile, "step 2")

    profile.to_preview()
    profile.wait_for_own_photo()
    assert name in profile.part("preview").text
    screenshot("055_002_03_preview", "Schritt 3: Vorschau mit dem eigenen Foto")
    _assert_everyday_words(profile, "step 3")

    profile.press("copy-link")
    profile.wait_for_level(UNLISTED)
    address = profile.address()
    assert "~" in address, "TC-055-002: this level needs a secret part in the link"
    screenshot("055_002_04_card", "Profil mit Link")
    assert profile.paste().endswith(f"/p/{address}"), "TC-055-002: the clipboard holds the link"
    profile.press("more")
    profile.part("delete")
    _assert_everyday_words(profile, "the profile with everything open")

    visitor.require_branch(visitor.open(address), visitor.BRANCH_CONTENT, "copied link")
    assert visitor.name() == name
    assert str(utc_today().year) in visitor.text(), "TC-055-002: since when it is here"
    screenshot("055_002_05_shared", "Was hinter dem Link zu sehen ist")


def test_tc_055_003_a_profile_for_the_garden_has_no_link(
    profile: PlantProfilePage, plant: Callable[..., tuple[str, str]], screenshot
) -> None:
    """TC-055-003 — with the default level the last step says "Speichern", and no link exists afterwards."""
    key, _ = plant()
    profile.require_branch(profile.open(key), "empty", "plant without a profile")
    profile.to_levels()
    assert not profile.has("photo-hint"), "TC-055-003: the hint is for levels above the garden"
    profile.to_preview()
    assert profile.part("publish").text.strip() == "Speichern"
    assert not profile.has("copy-link") and not profile.has("share")
    screenshot("055_003_01_save", "Schritt 3 ohne Link")
    profile.press("publish")
    profile.wait_for_level(INTERNAL)
    assert not profile.has("link"), "TC-055-003: nobody outside the garden has anything to open"
    screenshot("055_003_02_card", "Profil nur im Garten")


def test_tc_055_004_the_first_photo_leads_to_one_hint(
    profile: PlantProfilePage,
    gallery: PlantPhotoGalleryPage,
    plant: Callable[..., tuple[str, str]],
    screenshot,
) -> None:
    """TC-055-004 — shown with the plant's own photo after the first one, and never again after "Nicht jetzt".

    The hint needs public profiles: both backends of ``docker-compose.e2e.yml`` have them switched on.
    """
    key, name = plant()
    profile.open_info(key)
    profile.wait_for_hint_answer()
    assert profile.is_absent_within(profile.NUDGE, 3), "TC-055-004: nothing to show yet"

    _upload(gallery, key, 1)
    hint = profile.part("nudge")
    assert f"Gib {name} ein Profil und teil es mit Freunden." in hint.text
    profile.wait_for_element_visible(profile.COVER_IN_NUDGE)
    assert profile.fits_the_screen(), "TC-055-004: the hint must not need sideways scrolling"
    screenshot("055_004_01_hint", "Hinweis nach dem ersten Foto")
    profile.press("nudge-dismiss")
    profile.wait_gone("nudge")

    _upload(gallery, key, 2)
    profile.open_info(key)
    profile.wait_for_hint_answer()
    assert profile.is_absent_within(profile.NUDGE, 3), "TC-055-004: dismissed is dismissed"


def test_tc_055_010_renewing_the_link_in_the_tab(
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    screenshot,
) -> None:
    """TC-055-010 — a warning first; then only the new link opens the profile."""
    key, _, _ = shared_plant("unlisted")
    profile.require_branch(profile.open(key), profile.BRANCH_CONTENT, "plant with a profile")
    before = profile.address()
    profile.more("link-rotate")
    warning = profile.wait_for_element_visible(profile.CONFIRM_DIALOG).text
    assert "Der bisherige Link funktioniert dann nicht mehr" in warning
    screenshot("055_010_10_warning", "Warnung vor dem neuen Link")
    profile.confirm()
    profile.poll().until(lambda _d: profile.address() != before, "the link is still the old one")
    renewed = profile.address()
    visitor.require_branch(visitor.open(before), "not_found", "old link")
    visitor.require_branch(visitor.open(renewed), visitor.BRANCH_CONTENT, "new link")


def test_tc_055_011_hiding_a_profile_and_showing_it_again(
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    screenshot,
) -> None:
    """TC-055-011 — hidden, the link shows nothing; with the level chosen again it does."""
    key, _, _ = shared_plant("unlisted")
    profile.require_branch(profile.open(key), profile.BRANCH_CONTENT, "plant with a profile")
    address = profile.address()
    assert "jederzeit rückgängig" in profile.part("card").text
    profile.press("hide")
    profile.confirm()
    profile.wait_for_level(INTERNAL)
    screenshot("055_011_01_hidden", "Verborgenes Profil")
    visitor.require_branch(visitor.open(address), "not_found", "hidden profile")

    profile.require_branch(profile.open(key), profile.BRANCH_CONTENT, "plant with a profile")
    profile.change_level("unlisted")
    assert not profile.has("photo-hint"), "TC-055-011: the photo hint is for the first time"
    profile.save_level()
    profile.wait_for_level(UNLISTED)
    again = profile.address()
    visitor.require_branch(visitor.open(again), visitor.BRANCH_CONTENT, "profile shown again")


def test_tc_055_012_sharing_asks_once_how_the_link_may_look(
    profile: PlantProfilePage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    base_url: str,
    screenshot,
) -> None:
    """TC-055-012 — it asks until somebody allows it; without a share menu the link is copied; only after "Ja, ok" a messenger reads the name."""
    key, name, _ = shared_plant("unlisted")
    profile.require_branch(profile.open(key), profile.BRANCH_CONTENT, "plant with a profile")
    address = profile.address()
    assert name not in _without_javascript(base_url, address)[0], (
        "TC-055-012: nobody allowed that yet"
    )
    # The test is about the browser without the function; the Selenium Chrome has none on plain http either.
    profile.driver.execute_script(
        "Object.defineProperty(navigator, 'share', {value: undefined, configurable: true})"
    )
    profile.press("share")
    dialog = profile.part("messenger-dialog").text
    assert "So sieht der Link in WhatsApp aus — ok?" in dialog
    assert name in profile.part("messenger-card").text
    screenshot("055_012_01_messenger", "So sieht der Link im Messenger aus")
    _assert_everyday_words(profile, "the sharing dialog")
    assert profile.fits_the_screen()
    profile.press("messenger-yes")
    profile.wait_gone("messenger-dialog")
    assert profile.page_shows_text("Link kopiert")
    assert profile.paste().endswith(f"/p/{address}")
    assert name in _without_javascript(base_url, address)[0]
    profile.press("share")
    assert profile.is_absent_within(profile.MESSENGER_DIALOG, 2), "TC-055-012: allowed is allowed"


def test_tc_055_013_a_profile_everybody_can_find(
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    plant: Callable[..., tuple[str, str]],
    base_url: str,
    screenshot,
) -> None:
    """TC-055-013 — the third level explains itself, needs no secret part and keeps search engines out by default."""
    key, name = plant()
    profile.require_branch(profile.open(key), "empty", "plant without a profile")
    profile.to_levels()
    profile.choose("public")
    step = profile.part("step-2").text
    screenshot("055_013_01_public", "Für alle im Netz auffindbar")
    assert "Suchmaschinen finden das Profil erst, wenn du es unten erlaubst." in step
    assert "Das sehen andere: Name, Art, Sorte" in step
    assert PHOTO_HINT in step
    profile.to_preview()
    profile.press("copy-link")
    profile.wait_for_level(PUBLIC)
    address = profile.address()
    assert "~" not in address

    shell, robots = _without_javascript(base_url, address)
    assert name in shell
    assert "noindex" in robots, "TC-055-013: search engines stay out until somebody allows them"
    visitor.require_branch(visitor.open(address), visitor.BRANCH_CONTENT, "public profile")
    assert visitor.name() == name

    profile.require_branch(profile.open(key), profile.BRANCH_CONTENT, "plant with a profile")
    profile.change_level("unlisted")
    assert not profile.has("photo-hint"), "TC-055-013: the photo hint comes once"


def test_tc_055_017_an_old_address_leads_to_the_new_one(
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    screenshot,
) -> None:
    """TC-055-017 — the dialog says what happens to the old link, and that is what happens."""
    key, name, slug = shared_plant("public")
    profile.require_branch(profile.open(key), profile.BRANCH_CONTENT, "plant with a profile")
    profile.more("change-address")
    assert "noch etwa zwölf Monate" in profile.part("address-dialog").text
    screenshot("055_017_01_address", "Adresse ändern")
    wanted = f"{slug}-neu"
    profile.save_address(wanted)
    profile.wait_gone("address-dialog")
    profile.poll().until(lambda _d: profile.address() == wanted, "the link is still the old one")
    visitor.require_branch(visitor.open(slug), visitor.BRANCH_CONTENT, "old address")
    visitor.wait_for_address(wanted)
    assert visitor.name() == name


def test_tc_055_018_an_address_that_does_not_work_says_why(
    profile: PlantProfilePage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    base_url: str,
    e2e_seed_data: dict,
    screenshot,
) -> None:
    """TC-055-018 — too short, wrong characters, reserved, taken with three free ones, and changed too often."""
    _, _, taken = shared_plant("internal")
    key, _, slug = shared_plant("public")
    for number in range(3):
        _call(
            base_url,
            e2e_seed_data,
            "PUT",
            f"/plant-instances/{key}/identity/slug",
            {"public_slug": f"{slug}-{number}", "old_slug_mode": "redirect"},
        )
    profile.require_branch(profile.open(key), profile.BRANCH_CONTENT, "plant with a profile")
    current = profile.address()
    profile.more("change-address")
    for address, reason in (
        ("-mona", "Nur Kleinbuchstaben"),
        ("ab", "Zu kurz"),
        ("Mona!", "Nur Kleinbuchstaben"),
        ("inbox", "reserviert"),
    ):
        profile.save_address(address)
        profile.wait_for_address_error(reason)

    profile.save_address(f"{slug}-im-flur")
    profile.wait_for_address_error("schon dreimal in 30 Tagen geändert")
    screenshot("055_018_01_too-often", "Adresse zu oft geändert")
    profile.require_branch(profile.open(key), profile.BRANCH_CONTENT, "plant with a profile")
    assert profile.address() == current, "TC-055-018: nothing was saved"

    other, _, _ = shared_plant("public")
    profile.require_branch(profile.open(other), profile.BRANCH_CONTENT, "plant with a profile")
    profile.more("change-address")
    profile.save_address(taken)
    profile.wait_for_address_error("Diese Adresse ist schon vergeben")
    free = profile.suggestions()
    screenshot("055_018_02_taken", "Adresse vergeben, drei Vorschläge")
    assert len(free) == 3 and taken not in free
    _assert_everyday_words(profile, "the address dialog")


def test_tc_055_020_deleting_a_profile_needs_its_address(
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    browser: WebDriver,
    base_url: str,
    app_mode: str,
    e2e_seed_data: dict,
    screenshot,
) -> None:
    """TC-055-020 — the dialog offers to hide instead, waits for the address, and then the plant has no profile.

    Full mode asks who it is as well, so the case has an account of its own.
    """
    seed = own_account(browser, base_url, "profile") if app_mode == "full" else e2e_seed_data
    key, name = _plant(base_url, seed)
    slug = f"e2e-{unique_tag().lower()}"
    path = f"/plant-instances/{key}/identity"
    _call(base_url, seed, "POST", path, {"display_name": name, "public_slug": slug}, expect=201)
    _call(base_url, seed, "PUT", f"{path}/visibility", {"visibility": "public"})

    profile.require_branch(profile.open(key), profile.BRANCH_CONTENT, "plant with a profile")
    profile.more("delete")
    dialog = profile.part("delete-dialog").text
    assert "Die Pflanze, ihre Fotos und ihr Verlauf bleiben." in dialog
    assert "Was im Verlauf freigegeben ist, ist es danach nicht mehr." in dialog
    assert profile.part("delete-hide-instead").is_displayed()
    if app_mode == "full":
        profile.type_password(seed["password"])
    assert not profile.can_delete(), "TC-055-020: the address is missing"
    profile.type_address_to_delete(slug[:-1])
    assert not profile.can_delete(), "TC-055-020: that is another address"
    profile.type_address_to_delete(slug)
    profile.poll().until(lambda _d: profile.can_delete(), "the button stays disabled")
    screenshot("055_020_01_dialog", "Profil löschen")
    profile.press("delete-confirm")
    profile.part("empty-state")
    screenshot("055_020_02_deleted", "Wieder ohne Profil")
    visitor.require_branch(visitor.open(slug), "not_found", "deleted profile")

    status, body = tenant_request(
        base_url, seed, "POST", path, {"display_name": name, "public_slug": slug}
    )
    assert status == 409, f"TC-055-020: the address is blocked for 90 days, got {status}: {body!r}"


def test_tc_055_021_a_cannabis_plant_stays_in_the_garden(
    profile: PlantProfilePage, plant: Callable[..., tuple[str, str]], screenshot
) -> None:
    """TC-055-021 — the levels above the garden cannot be chosen, the reason is there, and saving works."""
    key, _ = plant("Cannabis sativa")
    profile.require_branch(profile.open(key), "empty", "plant without a profile")
    profile.to_levels()
    profile.press("more-options")
    reason = profile.part("level-restricted").text
    screenshot("055_021_01_restricted", "Cannabis: nur im Garten")
    assert not profile.level("unlisted").is_enabled()
    assert not profile.level("public").is_enabled()
    assert profile.level("internal").is_enabled()
    assert "Werbung für Cannabis ist in Deutschland verboten" in reason
    assert "Wenn das ein Irrtum ist, melde es" in reason
    profile.to_preview()
    profile.press("publish")
    profile.wait_for_level(INTERNAL)


def _water(base_url: str, seed: dict, plant_key: str) -> str:
    """Water the plant; the key of the event the timeline has for it."""
    _call(
        base_url,
        seed,
        "POST",
        "/watering-logs",
        {"plant_keys": [plant_key], "volume_liters": 0.5},
        expect=201,
    )
    page = _call(
        base_url, seed, "GET", f"/plant-instances/{plant_key}/timeline?event_types=watered"
    )
    assert len(page["items"]) == 1, f"one watering must be recorded, the API lists {page['items']}"
    return page["items"][0]["key"]


def test_tc_055_048_one_event_is_released_and_taken_back(
    visitor: PublicPlantPage,
    timeline: PlantTimelinePage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    base_url: str,
    e2e_seed_data: dict,
    screenshot,
) -> None:
    """TC-055-048 — the watering is on the page behind the link once it is released, and gone when taken back."""
    key, _name, slug = shared_plant("public")
    event = _water(base_url, e2e_seed_data, key)
    visitor.require_branch(visitor.open(slug), "content", "shared profile")
    assert visitor.events() == [], "TC-055-048: a watering does not appear by itself"

    timeline.open(key)
    timeline.wait_for_status(event, "Nicht gezeigt")
    timeline.choose_who_sees(event, "public")
    timeline.wait_for_status(event, "Auf dem Profil")
    screenshot("055_048_01_released", "Verlauf: Gießen ist auf dem Profil")
    visitor.open(slug)
    shown = visitor.events()
    screenshot("055_048_02_public", "Öffentliche Seite mit dem Ereignis")
    assert len(shown) == 1 and "Gegossen." in shown[0], f"TC-055-048: the page shows {shown}"
    assert "0,5" not in shown[0], "TC-055-048: the amount is never shown"

    timeline.open(key)
    timeline.choose_who_sees(event, "internal")
    timeline.wait_for_status(event, "Nicht gezeigt")
    visitor.open(slug)
    assert visitor.events() == [], "TC-055-048: the event was taken back"

    timeline.open(key)
    timeline.choose_who_sees(event, "public")
    timeline.wait_for_status(event, "Auf dem Profil")
    _call(
        base_url,
        e2e_seed_data,
        "PUT",
        f"/plant-instances/{key}/identity/visibility",
        {"visibility": "internal"},
    )
    timeline.open(key)
    timeline.wait_for_status(event, "Nicht gezeigt")
    assert "zurzeit sieht nur dein Garten das Profil" in timeline.item(event).text, (
        "TC-055-048: the choice stays, and the row says why nobody sees the event"
    )


def test_tc_055_049_own_photos_appear_at_once_until_that_is_switched_off(
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    gallery: PlantPhotoGalleryPage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    screenshot,
) -> None:
    """TC-055-049 — an own photo is on the shared profile at once, and not once the switch is off."""
    key, name, slug = shared_plant("public")
    _upload(gallery, key, 1)
    visitor.open(slug)
    shown = visitor.events()
    screenshot("055_049_01_own_photo", "Eigenes Foto steht sofort auf dem Profil")
    assert len(shown) == 1 and "Ein neues Foto." in shown[0], f"TC-055-049: the page shows {shown}"
    assert visitor.event_photo_texts() == [f"Foto von {name}, Basilikum"]

    profile.require_branch(profile.open(key), "content", "plant with a profile")
    profile.set_own_actions(False)
    _upload(gallery, key, 2)
    visitor.open(slug)
    assert visitor.events() == [], "TC-055-049: with the switch off a photo follows its rule"


def test_tc_055_049_a_rule_shows_a_kind_of_event_and_the_default_takes_it_back(
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    base_url: str,
    e2e_seed_data: dict,
    screenshot,
) -> None:
    """TC-055-049 — "Gleich erzählen" for watering shows it, in the preview too; the default hides it again."""
    key, name, slug = shared_plant("public")
    _water(base_url, e2e_seed_data, key)
    profile.require_branch(profile.open(key), "content", "plant with a profile")
    assert f"Was soll {name} erzählen?" in profile.text()
    assert "Einmal pro Woche" not in profile.text(), "TC-055-049: not offered before F-51"
    profile.answer("watering", "auto")
    profile.wait_for_preview_events(1)
    screenshot("055_049_02_rule", "Regel für das Gießen und die Vorschau")
    assert profile.fits_the_screen(), "TC-055-049: the questions must not scroll sideways"
    _assert_everyday_words(profile, "what the plant tells")
    visitor.open(slug)
    shown = visitor.events()
    assert len(shown) == 1 and "Gegossen." in shown[0], f"TC-055-049: the page shows {shown}"

    profile.open(key)
    profile.restore_default_rules()
    profile.wait_for_preview_events(0)
    visitor.open(slug)
    assert visitor.events() == []


def test_tc_055_049_a_title_with_an_address_is_asked_about_before_others_read_it(
    visitor: PublicPlantPage,
    timeline: PlantTimelinePage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    base_url: str,
    e2e_seed_data: dict,
    screenshot,
) -> None:
    """TC-055-049 — the title "Ostweg 3" is missing on the page until somebody confirms it for this event."""
    key, _name, slug = shared_plant("public")
    path = f"/plant-instances/{key}"
    rules = _call(base_url, e2e_seed_data, "GET", f"{path}/identity/policy")
    rules["rules"]["new_leaf"]["disclose"] = ["title"]
    _call(
        base_url,
        e2e_seed_data,
        "PUT",
        f"{path}/identity/policy",
        {
            "rules": rules["rules"],
            "show_own_actions_immediately": True,
            "base_revision": rules["revision"],
        },
    )
    _call(
        base_url,
        e2e_seed_data,
        "POST",
        f"{path}/diary",
        {
            "entry_type": "milestone",
            "milestone_kind": "new_leaf",
            "title": "Ostweg 3",
            "text": "Am Fenster.",
        },
        expect=201,
    )
    events = _call(base_url, e2e_seed_data, "GET", f"{path}/timeline?event_types=new_leaf")["items"]
    assert len(events) == 1, f"one new leaf must be recorded, the API lists {events}"
    visitor.open(slug)
    shown = visitor.events()
    assert len(shown) == 1 and "Ein neues Blatt." in shown[0], f"TC-055-049: the page shows {shown}"
    assert "Ostweg" not in shown[0], "TC-055-049: nobody confirmed the title yet"

    timeline.open(key)
    timeline.choose_who_sees(events[0]["key"], "public", confirms_texts=True)
    screenshot("055_049_03_title", "Titel mit Adresse bestätigt")
    visitor.open(slug)
    shown = visitor.events()
    assert len(shown) == 1 and "Ostweg 3" in shown[0], f"TC-055-049: the page shows {shown}"
    assert "Am Fenster" not in shown[0], "TC-055-049: the text of the diary is never shown"


def _another_photo(tmp_path: Path, number: int) -> str:
    """A picture of one colour that no other *number* has: the app encodes a photo anew before it sends it, so only
    another picture is another photo to the server."""
    side = 64
    row = b"\x00" + bytes((40 * number % 256, 120, 60)) * side
    chunks = (
        (b"IHDR", struct.pack(">2I5B", side, side, 8, 2, 0, 0, 0)),
        (b"IDAT", zlib.compress(row * side)),
        (b"IEND", b""),
    )
    path = tmp_path / f"photo-{number}.png"
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + b"".join(
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
            for kind, data in chunks
        )
    )
    return str(path)


def _dated_photos(
    gallery: PlantPhotoGalleryPage,
    base_url: str,
    seed: dict,
    plant_key: str,
    files: list[str],
    days: list[date],
) -> list[str]:
    """Put photos into the gallery and give each its day; the keys of their events in the same order.

    The gallery lists them newest first, and by the time of the upload as long as none has a day of its own.
    """
    gallery.open(plant_key)
    known: set[str] = set()
    attachments: list[str] = []
    path = f"/plant-instances/{plant_key}"
    for number, file in enumerate(files, start=1):
        gallery.open_upload_dialog()
        gallery.select_file(file)
        gallery.wait_for_upload_preview()
        gallery.confirm_upload()
        gallery.wait_for_photo_count(number)
        listed = _call(base_url, seed, "GET", f"{path}/photos")["photos"]
        new = {photo["attachment_id"] for photo in listed} - known
        assert len(new) == 1, f"one photo must be new, the API lists {listed}"
        known |= new
        attachments += new
    for attachment, day in zip(attachments, days, strict=True):
        _call(
            base_url,
            seed,
            "PATCH",
            f"{path}/photos/{attachment}",
            {"taken_on": day.isoformat()},
        )
    events = _call(base_url, seed, "GET", f"{path}/timeline?event_types=photo_added")["items"]
    by_day = {event["occurred_at"][:10]: event["key"] for event in events}
    assert sorted(by_day) == sorted(day.isoformat() for day in days), (
        f"every photo must have its event on its day, the API lists {events}"
    )
    return [by_day[day.isoformat()] for day in days]


def _pause(base_url: str, seed: dict, plant_key: str) -> None:
    _call(
        base_url,
        seed,
        "POST",
        f"/plant-instances/{plant_key}/identity/status",
        {"status": "paused"},
    )


def test_tc_055_007_a_photo_goes_to_the_profile_with_two_taps(
    browser: WebDriver,
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    base_url: str,
    e2e_seed_data: dict,
    screenshot,
) -> None:
    """TC-055-007 — camera, a look at the photo, "Zeigen": it is on the profile, described, without another question."""
    set_phone_viewport(browser)
    key, name, slug = shared_plant("unlisted")
    link = _call(base_url, e2e_seed_data, "GET", f"/plant-instances/{key}/identity/share-link")
    address = link["url"].rpartition("/p/")[2]
    profile.open_info(key)
    described = profile.take_photo(str(PHOTOS[0]))
    screenshot("055_007_01_look", "Vorschau mit Beschreibung vor dem Zeigen")
    assert f"Foto von {name}" in described, f"TC-055-007: the description is {described!r}"
    assert profile.fits_the_screen(), "TC-055-007: the preview must not scroll sideways"
    said = profile.show_photo("shown")
    screenshot("055_007_02_shown", "Das Foto steht auf dem Profil")
    assert "steht jetzt auch auf dem Profil" in said, f"TC-055-007: the page says {said!r}"
    assert profile.fits_the_screen(), "TC-055-007: the answer must not scroll sideways"
    _assert_everyday_words(profile, "the page of the plant")

    visitor.require_branch(visitor.open(address), "content", "shared profile")
    shown = visitor.events()
    assert len(shown) == 1 and "Ein neues Foto." in shown[0], f"TC-055-007: the page shows {shown}"
    assert visitor.event_photo_texts() == [f"Foto von {name}, Basilikum"]
    events = _call(base_url, e2e_seed_data, "GET", f"/plant-instances/{key}/timeline")["items"]
    photos = [event for event in events if event["event_type"] == "photo_added"]
    assert [event["origin"] for event in photos] == ["user"], (
        f"TC-055-007: one photo by a person must be in the history, the API lists {photos}"
    )


def test_tc_055_014_who_keeps_a_profile_sees_how_often_it_was_opened(
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    base_url: str,
    e2e_seed_data: dict,
    screenshot,
) -> None:
    """TC-055-014 — three visits are three views, in the tab only; a paused profile counts none."""
    key, _name, slug = shared_plant("public")
    for _ in range(3):
        visitor.require_branch(visitor.open(slug), "content", "shared profile")
    assert "angesehen" not in visitor.text(), "TC-055-014: visitors are not told the number"

    profile.require_branch(profile.open(key), "content", "plant with a profile")
    said = profile.wait_for_extra("view-count", "Dein Profil wurde 3-mal angesehen.")
    screenshot("055_014_01_views", "Aufrufzahl im Tab Profil")
    for sentence in (
        "Auch Besuche aus deinem Garten zählen mit",
        "Messengern zählt nicht",
        "Über die Besucher wird nichts gespeichert.",
    ):
        assert sentence in said, f"TC-055-014: {sentence!r} is missing in {said!r}"

    _pause(base_url, e2e_seed_data, key)
    visitor.require_branch(visitor.open(slug), "content", "paused profile, which stays readable")
    profile.require_branch(profile.open(key), "content", "paused profile in the garden")
    profile.wait_for_extra("view-count", "Dein Profil wurde 3-mal angesehen.")


def test_tc_055_015_the_last_whole_year_goes_on_the_profile_when_switched_on(
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    gallery: PlantPhotoGalleryPage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    base_url: str,
    e2e_seed_data: dict,
    tmp_path: Path,
    screenshot,
) -> None:
    """TC-055-015 — both years in the garden, and on the page only the last whole one, once that is switched on."""
    key, name, slug = shared_plant("public")
    path = f"/plant-instances/{key}"
    running = _call(base_url, e2e_seed_data, "GET", f"{path}/identity/year-review")["year"]
    last = running - 1
    _dated_photos(
        gallery,
        base_url,
        e2e_seed_data,
        key,
        [_another_photo(tmp_path, number) for number in (1, 2)],
        [date(last, 5, 4), date(last, 8, 9)],
    )
    for _ in range(3):
        _call(
            base_url,
            e2e_seed_data,
            "POST",
            "/watering-logs",
            {"plant_keys": [key], "volume_liters": 0.5},
            expect=201,
        )

    profile.require_branch(profile.open(key), "content", "plant with a profile")
    last_year = f"{name} hat {last} 2 Fotos gesammelt."
    said = profile.wait_for_extra("year-review", last_year)
    screenshot("055_015_01_years", "Jahresrückblick im Tab Profil")
    assert f"{name} wurde {running} 3× gegossen." in said, f"TC-055-015: the card says {said!r}"
    assert f"zeigt das Profil nur das letzte ganze Jahr, {last}" in said, (
        f"TC-055-015: the card does not say which year others see: {said!r}"
    )
    visitor.open(slug)
    assert not visitor.has_extras(), "TC-055-015: nothing of it is on the page before the switch"

    profile.open(key)
    profile.show_on_profile("year-review")
    visitor.open(slug)
    shown = visitor.year_review()
    screenshot("055_015_02_public", "Jahresrückblick auf dem Profil")
    assert last_year in shown, f"TC-055-015: the page says {shown!r}"
    assert str(running) not in shown, "TC-055-015: nothing about the running year"


def test_tc_055_016_then_and_now_shows_only_photos_of_the_profile(
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    timeline: PlantTimelinePage,
    gallery: PlantPhotoGalleryPage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    base_url: str,
    e2e_seed_data: dict,
    tmp_path: Path,
    screenshot,
) -> None:
    """TC-055-016 — the oldest and the newest photo on the profile, not the older one kept in the garden."""
    key, name, slug = shared_plant("public")
    year = utc_today().year
    kept, older, _newer = _dated_photos(
        gallery,
        base_url,
        e2e_seed_data,
        key,
        [_another_photo(tmp_path, number) for number in (1, 2, 3)],
        [date(year - 3, 6, 1), date(year - 2, 6, 1), date(year - 1, 6, 1)],
    )
    described = f"Foto von {name}, Basilikum"
    newest = (f"Nachher\n01.06.{year - 1}", described)
    timeline.open(key)
    assert timeline.compared_photos() == [(f"Vorher\n01.06.{year - 3}", described), newest]
    timeline.choose_who_sees(kept, "internal")
    timeline.wait_for_status(kept, "Nicht gezeigt")

    timeline.open(key)
    pair = [(f"Vorher\n01.06.{year - 2}", described), newest]
    assert timeline.compared_photos() == pair
    screenshot("055_016_01_history", "Vorher und nachher über dem Verlauf")
    visitor.open(slug)
    assert not visitor.has_extras(), "TC-055-016: no comparison on the page before the switch"

    profile.open(key)
    profile.show_on_profile("before-after")
    visitor.open(slug)
    assert visitor.compared_photos() == pair
    screenshot("055_016_02_public", "Vorher und nachher auf dem Profil")

    timeline.open(key)
    assert timeline.compared_photos() == pair
    timeline.choose_who_sees(older, "internal")
    timeline.wait_for_no_comparison()
    visitor.open(slug)
    assert not visitor.has_extras(), "TC-055-016: one photo alone is no comparison"


def test_tc_055_051_a_photo_for_the_profile_is_shown_even_if_others_wait(
    browser: WebDriver,
    profile: PlantProfilePage,
    visitor: PublicPlantPage,
    gallery: PlantPhotoGalleryPage,
    shared_plant: Callable[[str], tuple[str, str, str]],
    base_url: str,
    e2e_seed_data: dict,
    tmp_path: Path,
    screenshot,
) -> None:
    """TC-055-051 — "Zeigen" releases just this photo; on a paused profile the page says that nobody sees it."""
    set_phone_viewport(browser)
    key, _name, slug = shared_plant("public")
    profile.require_branch(profile.open(key), "content", "plant with a profile")
    profile.set_own_actions(False)
    _upload(gallery, key, 1)

    profile.open_info(key)
    profile.take_photo(_another_photo(tmp_path, 1))
    profile.show_photo("shown")
    screenshot("055_051_01_shown", "Nur dieses Foto steht auf dem Profil")
    visitor.open(slug)
    shown = visitor.events()
    assert len(shown) == 1 and "Ein neues Foto." in shown[0], (
        f"TC-055-051: only the photo of the button is on the page, it shows {shown}"
    )
    rules = _call(base_url, e2e_seed_data, "GET", f"/plant-instances/{key}/identity/policy")
    assert rules["show_own_actions_immediately"] is False, "TC-055-051: the setting stays off"

    _pause(base_url, e2e_seed_data, key)
    profile.open_info(key)
    profile.take_photo(_another_photo(tmp_path, 2))
    said = profile.show_photo("resting")
    screenshot("055_051_02_paused", "Pausiertes Profil: Das Foto ist nur in der Galerie")
    assert "in der Galerie" in said and "gerade nicht zu sehen" in said, (
        f"TC-055-051: the page says {said!r}"
    )
    gallery.open(key)
    gallery.wait_for_photo_count(3)
