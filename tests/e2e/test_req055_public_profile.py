"""E2E tests for REQ-055 §23.6 and §9.5 — the public page of a plant profile (F-42).

Spec-TC Mapping (test TC -> spec/e2e-testcases/TC-REQ-055.md):
  TC-055-009  ->  TC-055-009  Link öffnet das Profil — ohne Link „nicht gefunden"
  TC-055-010  ->  TC-055-010  „Link neu erzeugen" — alter Link ist ungültig
                  partial: through the API; with the dialog of the tab in test_req055_plant_profile.py
  TC-055-046  ->  TC-055-046  „Problem melden" auf dem öffentlichen Profil
  TC-055-047  ->  TC-055-047  Betreiber sperrt ein Profil und hebt die Sperre auf

The profiles are created through the API; the tab that does it in the app is tested in test_req055_plant_profile.py. The visitor has no session: in full
mode the browser is signed out first. Report form and moderation run in light mode only: the full stack has no mail
adapter that delivers, so its pages carry no report link, and its step-up is covered by the integration suite.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from ._auth_helpers import ensure_logged_out
from ._garden_plan_helpers import species, tenant_request, unique_tag, utc_today
from .pages.platform_admin_page import PlatformAdminPage
from .pages.public_plant_page import PublicPlantPage


@dataclass
class SharedProfile:
    key: str
    plant_key: str
    name: str
    slug: str
    #: What people pass on, ``slug`` or ``slug~secret``.
    address: str


@pytest.fixture
def call(base_url: str, e2e_seed_data: dict) -> Callable[..., dict]:
    def _call(method: str, path: str, data: dict | None = None, *, expect: int = 200) -> dict:
        status, body = tenant_request(base_url, e2e_seed_data, method, path, data)
        assert status == expect and isinstance(body, dict), (
            f"{method} {path} answered {status}: {body!r}"
        )
        return body

    return _call


def _address(call: Callable[..., dict], plant_key: str) -> str:
    return call("GET", f"/plant-instances/{plant_key}/identity/share-link")["url"].rpartition(
        "/p/"
    )[2]


@pytest.fixture
def share(
    base_url: str, e2e_seed_data: dict, call: Callable[..., dict]
) -> Callable[[str], SharedProfile]:
    """A fresh plant with a profile of the given level."""

    def _share(visibility: str) -> SharedProfile:
        tag = unique_tag().lower()
        name = f"Basil {tag}"
        plant = call(
            "POST",
            "/plant-instances",
            {
                "instance_id": f"PP-{tag}",
                "species_key": species(base_url, e2e_seed_data, "Ocimum basilicum")["key"],
                "plant_name": f"Interner Name {tag}",
                "planted_on": utc_today().isoformat(),
            },
            expect=201,
        )
        identity = call(
            "POST",
            f"/plant-instances/{plant['key']}/identity",
            {
                "display_name": name,
                "public_slug": f"e2e-{tag}",
                "bio": "Wohnt am Fenster.",
                "links": [{"label": "Pflegeblog", "url": "https://plants.example/basil"}],
            },
            expect=201,
        )
        call(
            "PUT",
            f"/plant-instances/{plant['key']}/identity/visibility",
            {"visibility": visibility},
        )
        return SharedProfile(
            identity["key"],
            plant["key"],
            name,
            identity["public_slug"],
            _address(call, plant["key"]),
        )

    return _share


@pytest.fixture
def visitor(browser: WebDriver, base_url: str, app_mode: str) -> PublicPlantPage:
    """Somebody without an account. Light mode has none."""
    if app_mode == "full":
        ensure_logged_out(browser, base_url)
    return PublicPlantPage(browser, base_url)


def test_tc_055_009_only_the_whole_link_opens_the_profile(
    visitor: PublicPlantPage, share: Callable[[str], SharedProfile], screenshot
) -> None:
    """TC-055-009 — with its secret part the address shows the profile; without it, it looks like one nobody has."""
    mona = share("unlisted")
    assert mona.address.startswith(f"{mona.slug}~"), (
        "TC-055-009: this level needs a secret part in the link"
    )

    visitor.require_branch(visitor.open(mona.address), visitor.BRANCH_CONTENT, "shared profile")
    visitor.wait_for_address(mona.address)
    screenshot("055_009_01_profile", "Öffentliches Profil ohne Anmeldung")
    assert visitor.name() == mona.name
    assert "Interner Name" not in visitor.text(), (
        "TC-055-009: the garden's own name of the plant must not appear"
    )
    assert not visitor.has_app_navigation(), (
        "TC-055-009: the page must come without the navigation of the app"
    )
    assert visitor.link_relations() == ["noopener noreferrer nofollow ugc"]

    visitor.require_branch(visitor.open(mona.slug), "not_found", "address without its secret part")
    without_secret = visitor.text()
    screenshot("055_009_02_without-secret", "Adresse ohne den geheimen Teil")
    visitor.require_branch(visitor.open("gibt-es-nicht"), "not_found", "address nobody has")
    screenshot("055_009_03_unknown", "Nie vergebene Adresse")
    assert visitor.text() == without_secret, "TC-055-009: both pages must look the same"


def test_tc_055_010_a_renewed_link_ends_the_old_one(
    visitor: PublicPlantPage,
    share: Callable[[str], SharedProfile],
    call: Callable[..., dict],
    screenshot,
) -> None:
    """TC-055-010 — after the link was renewed, the old one shows nothing and the new one the profile."""
    mona = share("unlisted")
    call("POST", f"/plant-instances/{mona.plant_key}/identity/link/rotate")
    renewed = _address(call, mona.plant_key)
    assert renewed != mona.address

    visitor.require_branch(visitor.open(mona.address), "not_found", "old link")
    screenshot("055_010_01_old-link", "Alter Link nach dem Erneuern")
    visitor.require_branch(visitor.open(renewed), visitor.BRANCH_CONTENT, "renewed link")
    screenshot("055_010_02_new-link", "Neuer Link")


def test_tc_055_046_a_visitor_reports_a_profile(
    visitor: PublicPlantPage, share: Callable[[str], SharedProfile], app_mode: str, screenshot
) -> None:
    """TC-055-046 — the form takes a reason and a text and says that the report is on its way."""
    if app_mode != "light":
        pytest.skip("the full stack delivers no mail, so its pages carry no report link")
    mona = share("public")
    visitor.require_branch(visitor.open(mona.address), visitor.BRANCH_CONTENT, "public profile")
    visitor.report("spam", "Wirbt für einen Shop.")
    screenshot("055_046_01_form", "Formular Problem melden")
    visitor.send_report()
    screenshot("055_046_02_sent", "Meldung ist unterwegs")


def test_tc_055_047_the_operator_blocks_a_profile(
    visitor: PublicPlantPage,
    share: Callable[[str], SharedProfile],
    browser: WebDriver,
    base_url: str,
    app_mode: str,
    screenshot,
) -> None:
    """TC-055-047 — a blocked profile looks like one that does not exist; after the release it is back."""
    if app_mode != "light":
        pytest.skip("full mode asks for a step-up, which the integration suite covers")
    mona = share("public")
    hub = PlatformAdminPage(browser, base_url)
    hub.open()
    hub.find_profile(f"{base_url}/p/{mona.address}")
    screenshot("055_047_01_found", "Profil in der Plattform-Verwaltung gefunden")
    hub.moderate_profile(mona.key, "block", "personal_data")
    visitor.require_branch(visitor.open(mona.address), "not_found", "blocked profile")
    screenshot("055_047_02_blocked", "Gesperrtes Profil")

    hub.open()
    hub.moderate_profile(mona.key, "release", "mistake")
    visitor.require_branch(visitor.open(mona.address), visitor.BRANCH_CONTENT, "released profile")
    screenshot("055_047_03_released", "Profil nach dem Aufheben der Sperre")
