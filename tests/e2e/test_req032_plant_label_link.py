"""E2E tests for REQ-032 §2.7 — the address in the QR code of a plant label (#3518).

Spec-TC Mapping (test TC -> spec/e2e-testcases/TC-REQ-032.md):
  TC-032-050  Etikett aus dem gewählten Garten öffnet die Pflanze
  TC-032-051  Etikett aus einem anderen eigenen Garten fragt vor dem Wechsel
  TC-032-052  Fremder und unbekannter Garten geben dieselbe Antwort

What only the deployed stack shows: that the web server hands ``/t/…`` to the web interface instead of the API, and that
the switch survives the real reload. Every test registers its own gardeners, so nothing is shared with another test.
Gardens need accounts, hence full mode only.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from .pages.garden_link_page import GardenLinkPage
from .pages.plant_instance_detail_page import PlantInstanceDetailPage
from .test_req024_cross_tenant_probe import (
    _ACTIVE_TENANT_STORAGE_KEY,
    Gardener,
    _call,
    _create_plant,
    _expect,
    _provision_gardener,
    _sign_in,
)

pytestmark = pytest.mark.requires_auth


@pytest.fixture
def label(browser: WebDriver, base_url: str) -> GardenLinkPage:
    return GardenLinkPage(browser, base_url)


@pytest.fixture
def anna(base_url: str) -> Gardener:
    return _provision_gardener(base_url, "Anna")


def _active_slug(page: GardenLinkPage) -> str | None:
    return page.driver.execute_script(
        "return window.localStorage.getItem(arguments[0]);", _ACTIVE_TENANT_STORAGE_KEY
    )


class TestPlantLabelLink:
    def test_label_of_the_selected_garden_opens_the_plant(
        self, label: GardenLinkPage, anna: Gardener, screenshot: Callable[..., Path]
    ) -> None:
        """TC-032-050: Etikett aus dem gewählten Garten öffnet die Pflanze."""
        name = f"Annas Basilikum {uuid4().hex[:8]}"
        plant = _create_plant(anna, name)
        _sign_in(label, anna)

        label.scan(anna.slug, plant["key"], GardenLinkPage.BRANCH_CONTENT, "TC-032-050")
        screenshot("TC-032-050_plant-opened", "The label opened the page of the plant")

        assert label.driver.current_url.endswith(
            f"{PlantInstanceDetailPage.PATH_PREFIX}/{plant['key']}"
        ), f"TC-032-050 FAIL: the label led to {label.driver.current_url}"
        assert name in label.driver.page_source

    def test_label_of_another_own_garden_asks_before_it_switches(
        self, label: GardenLinkPage, anna: Gardener, screenshot: Callable[..., Path]
    ) -> None:
        """TC-032-051: Etikett aus einem anderen eigenen Garten fragt vor dem Wechsel."""
        garden_name = f"E2E Gemeinschaft {uuid4().hex[:8]}"
        status, payload = _call(
            "POST", f"{anna.api}/tenants", token=anna.token, body={"name": garden_name}
        )
        club = replace(anna, slug=_expect(status, payload, 201, "found a second garden")["slug"])
        plant = _create_plant(club, f"Tomate {uuid4().hex[:8]}")
        _sign_in(label, anna)

        label.scan(club.slug, plant["key"], GardenLinkPage.BRANCH_ASKS, "TC-032-051")
        screenshot("TC-032-051_question", "The app names the garden and asks")
        assert garden_name in label.switch_question()
        assert _active_slug(label) == anna.slug, "TC-032-051 FAIL: switched without an answer"

        label.confirm_switch()
        screenshot("TC-032-051_plant-opened", "The plant is open in the other garden")
        assert _active_slug(label) == club.slug

    def test_foreign_and_unknown_garden_give_the_same_answer(
        self,
        label: GardenLinkPage,
        base_url: str,
        anna: Gardener,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-032-052: Fremder und unbekannter Garten geben dieselbe Antwort."""
        bernd = _provision_gardener(base_url, "Bernd")
        plant = _create_plant(bernd, f"Bernds Tomate {uuid4().hex[:8]}")
        _sign_in(label, anna)

        label.scan(bernd.slug, plant["key"], GardenLinkPage.BRANCH_UNKNOWN, "TC-032-052 foreign")
        foreign = label.unknown_garden_text()
        screenshot("TC-032-052_foreign-garden", "A garden Anna does not belong to")
        label.scan(
            f"e2e-{uuid4().hex[:12]}",
            plant["key"],
            GardenLinkPage.BRANCH_UNKNOWN,
            "TC-032-052 unknown",
        )

        assert foreign == label.unknown_garden_text()
        assert _active_slug(label) == anna.slug
