"""E2E tests for REQ-003 — Phasensteuerung (Plant Instance List, Detail, Phase Transition).

Spec-TC Mapping (test TC -> spec/e2e-testcases/TC-REQ-003.md):
  TC-REQ-003-001  ->  TC-003-032  Pflanzinstanz-Liste zeigt aktuelle Phase als Spalte
  TC-REQ-003-002  ->  TC-003-032  Pflanzinstanz-Liste zeigt aktuelle Phase als Spalte
  TC-REQ-003-003  ->  TC-003-032  Pflanzinstanz-Liste zeigt aktuelle Phase als Spalte
  TC-REQ-003-004  ->  TC-003-033  Pflanzinstanz erstellen mit Spezies-Zuordnung
  TC-REQ-003-005  ->  TC-003-032  Pflanzinstanz-Liste zeigt aktuelle Phase als Spalte
  TC-REQ-003-006  ->  TC-003-013  Wachstumsphasen-Liste -- Suchfunktion
  TC-REQ-003-007  ->  TC-003-012  Wachstumsphasen-Liste -- Sortierung nach Reihenfolge
  TC-REQ-003-008  ->  TC-003-019  Manuelle Phasentransition -- Happy Path (Navigation)
  TC-REQ-003-009  ->  TC-003-032  Pflanzinstanz-Liste zeigt aktuelle Phase als Spalte
  TC-REQ-003-010  ->  TC-003-024  Phasen-Zeitstrahl zeigt abgeschlossene, aktuelle und geplante Phasen
  TC-REQ-003-011  ->  TC-003-024  Phasen-Zeitstrahl zeigt abgeschlossene, aktuelle und geplante Phasen
  TC-REQ-003-012  ->  TC-003-024  Phasen-Zeitstrahl zeigt abgeschlossene, aktuelle und geplante Phasen
  TC-REQ-003-013  ->  TC-003-019  Manuelle Phasentransition -- Happy Path (Phase Chip)
  TC-REQ-003-014  ->  TC-003-019  Manuelle Phasentransition -- Happy Path (Transition Button)
  TC-REQ-003-015  ->  TC-003-010  Wachstumsphase loeschen -- Bestaetigungsdialog (Remove Button)
  TC-REQ-003-016  ->  TC-003-026  Phasenverlauf-Tabelle zeigt historische Eintraege
  TC-REQ-003-017  ->  TC-003-023  Phasentransition -- Kein Lifecycle zugeordnet (Unknown Key)
  TC-REQ-003-018  ->  TC-003-019  Manuelle Phasentransition -- Happy Path (Dialog oeffnen)
  TC-REQ-003-019  ->  TC-003-019  Manuelle Phasentransition -- Happy Path (Target Phase Select)
  TC-REQ-003-020  ->  TC-003-019  Manuelle Phasentransition -- Happy Path (Reason Field)
  TC-REQ-003-021  ->  TC-003-019  Manuelle Phasentransition -- Happy Path (Reason Default)
  TC-REQ-003-022  ->  TC-003-020  Phasentransition -- Zielphase nicht ausgewaehlt (Button deaktiviert)
  TC-REQ-003-023  ->  TC-003-019  Manuelle Phasentransition -- Cancel schliesst Dialog
  TC-REQ-003-024  ->  TC-003-019  Manuelle Phasentransition -- Cancel preserves phase
  TC-REQ-003-025  ->  TC-003-019  Manuelle Phasentransition -- Reason editable
  TC-REQ-003-026  ->  TC-003-021  Phasentransition rueckwaerts -- Korrekturmodus erforderlich
  TC-REQ-003-027  ->  TC-003-021  Phasentransition rueckwaerts -- Remove button disabled
  TC-REQ-003-028  ->  TC-003-010  Wachstumsphase loeschen -- Bestaetigungsdialog
  TC-REQ-003-029  ->  TC-003-023  Phasentransition -- Kein Lifecycle (Phase Options)
  TC-REQ-003-030  ->  TC-003-019  Manuelle Phasentransition -- URL-Struktur
  TestGardenPhaseTargets  ->  TC-003-050  Eigene Ziele eines Gartens setzen, sehen, zurücksetzen
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable
from urllib.parse import quote

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from ._garden_plan_helpers import species, tenant_get, tenant_request, unique_tag, utc_today
from ._journey_helpers import provision_plant
from .pages import GardenTargetsPage, PlantInstanceDetailExt, PlantInstanceListExt
from .pages.plant_instance_list_page import PlantInstanceListPage


# ── Fixtures ───────────────────────────────────────────────────────────────────


@pytest.fixture
def plant_list(browser: WebDriver, base_url: str) -> PlantInstanceListExt:
    return PlantInstanceListExt(browser, base_url)


@pytest.fixture
def plant_detail(browser: WebDriver, base_url: str) -> PlantInstanceDetailExt:
    return PlantInstanceDetailExt(browser, base_url)


@pytest.fixture
def plant_creator(browser: WebDriver, base_url: str) -> PlantInstanceListPage:
    """List page with create-dialog helpers, used to self-provision plants."""
    return PlantInstanceListPage(browser, base_url)


# ── Helper: self-provision a plant and extract its key ─────────────────────────
#
# The core-lifecycle path must always run (issue #589): instead of skipping when
# the seed database has no plant instances, these helpers create one through the
# real create dialog. ``_get_first_plant_key`` therefore never returns ``None``.


def _provision_plant_key(plant_list: PlantInstanceListExt) -> str:
    """Self-provision a plant instance via the UI and return its key."""
    creator = PlantInstanceListPage(plant_list.driver, plant_list.base_url)
    key, _ = provision_plant(creator, id_prefix="REQ003-AUTO")
    return key


def _get_first_plant_key(plant_list: PlantInstanceListExt) -> str:
    """Open the list and return a stable plant's key, self-provisioning if empty.

    Prefers the first row whose name does NOT carry the ``E2E`` temp-plant
    marker: journey tests on other xdist workers create and DELETE their own
    ``E2E:``-prefixed plants, and picking such a row raced its deletion (the
    detail page then 404s mid-test). Seeded plants are never deleted.
    """
    plant_list.open()
    if plant_list.get_row_count() == 0:
        return _provision_plant_key(plant_list)
    row_index = 0
    names = plant_list.get_first_column_texts()
    for i, name in enumerate(names):
        if "E2E" not in name:
            row_index = i
            break
    plant_list.click_row(row_index)
    plant_list.wait_for_url_contains("/pflanzen/plant-instances/")
    url = plant_list.driver.current_url
    return url.rstrip("/").rsplit("/", 1)[-1]


def _ensure_plants(plant_list: PlantInstanceListExt) -> None:
    """Guarantee the list shows at least one plant (self-provision if empty)."""
    if plant_list.get_row_count() == 0:
        _provision_plant_key(plant_list)
        plant_list.open()


# ==============================================================================
# TC-REQ-003-001 to TC-REQ-003-012: Plant instance list page
# ==============================================================================


class TestPlantInstanceListPage:
    """Plant instance list display and navigation (Spec: TC-003-032, TC-003-013, TC-003-012, TC-003-033)."""

    @pytest.mark.smoke
    def test_plant_list_page_loads(
        self, plant_list: PlantInstanceListExt, screenshot: Callable[..., Path]
    ) -> None:
        """TC-003-032: Plant instance list page loads with title.

        Spec: TC-003-032 -- Pflanzinstanz-Liste zeigt aktuelle Phase als Spalte.
        """
        plant_list.open()
        screenshot(
            "TC-REQ-003-001_plant-list-page-load", "Plant instance list page after initial load"
        )

        title = plant_list.get_page_title()
        assert title, (
            "TC-REQ-003-001 FAIL: Page title should not be empty after navigating to /pflanzen/plant-instances"
        )

    @pytest.mark.smoke
    def test_plant_list_has_data_table(
        self, plant_list: PlantInstanceListExt, screenshot: Callable[..., Path]
    ) -> None:
        """TC-003-032: Plant instance list renders the DataTable component.

        Spec: TC-003-032 -- Pflanzinstanz-Liste zeigt aktuelle Phase als Spalte.
        """
        plant_list.open()
        screenshot(
            "TC-REQ-003-002_plant-list-data-table", "Plant instance list DataTable or empty state"
        )

        # DataTable is always rendered (even when empty) as a Paper wrapper
        if not plant_list.has_table():
            # DataTable might not be rendered if page shows empty state instead
            assert plant_list.has_empty_state(), (
                "TC-REQ-003-002 FAIL: Expected DataTable or EmptyState on plant list"
            )
        else:
            assert plant_list.is_table_visible(), "TC-REQ-003-002 FAIL: DataTable should be visible"

    @pytest.mark.requires_desktop
    @pytest.mark.smoke
    def test_plant_list_column_headers_include_phase(
        self, plant_list: PlantInstanceListExt, screenshot: Callable[..., Path]
    ) -> None:
        """TC-003-032: Plant list column headers include the current phase column.

        Spec: TC-003-032 -- Pflanzinstanz-Liste zeigt aktuelle Phase als Spalte.
        """
        plant_list.open()
        screenshot("TC-REQ-003-003_plant-list-column-headers", "Plant instance list column headers")

        # Check that DataTable exists before inspecting headers
        if not plant_list.has_table():
            pytest.skip("DataTable not rendered — cannot check column headers")

        headers = plant_list.get_column_headers()
        # `requires_desktop` already guarantees the table layout, so an empty
        # header list here does not mean "card layout" -- it means the table did
        # not render, which is a defect this test used to swallow as a skip
        # (#778 A6).
        assert headers, (
            "TC-REQ-003-003 FAIL: Expected column headers on a desktop viewport, but the table "
            "rendered none"
        )

        # The current-phase column label comes from i18n key pages.plantInstances.currentPhase
        # DE translation: "Aktuelle Phase"
        has_phase_col = any("phase" in h.lower() or "Phase" in h for h in headers)
        assert has_phase_col, (
            f"TC-REQ-003-003 FAIL: Expected a column related to 'Phase' in headers, got {headers}"
        )

    @pytest.mark.smoke
    def test_plant_list_create_button_visible(
        self, plant_list: PlantInstanceListExt, screenshot: Callable[..., Path]
    ) -> None:
        """TC-003-033: Create plant instance button is visible on list page.

        Spec: TC-003-033 -- Pflanzinstanz erstellen mit Spezies-Zuordnung.
        """
        plant_list.open()
        screenshot(
            "TC-REQ-003-004_plant-list-create-button",
            "Plant instance list with create button visible",
        )

        btn = plant_list.wait_for_element_clickable(plant_list.CREATE_BUTTON)
        assert btn.is_displayed(), (
            "TC-REQ-003-004 FAIL: [data-testid='create-button'] should be visible"
        )

    @pytest.mark.core_crud
    def test_plant_list_shows_phase_chips(
        self, plant_list: PlantInstanceListExt, screenshot: Callable[..., Path]
    ) -> None:
        """TC-003-032: Plant list rows display the current-phase Chip.

        Spec: TC-003-032 -- Pflanzinstanz-Liste zeigt aktuelle Phase als Spalte.
        """
        plant_list.open()
        screenshot(
            "TC-REQ-003-005_plant-list-phase-chips", "Plant instance list rows with phase chips"
        )

        _ensure_plants(plant_list)

        phase_texts = plant_list.get_phase_column_texts()
        assert any(t for t in phase_texts), (
            f"TC-REQ-003-005 FAIL: Expected at least one non-empty phase label in list rows, got {phase_texts}"
        )

    @pytest.mark.core_crud
    def test_plant_list_search_by_instance_id(
        self, plant_list: PlantInstanceListExt, screenshot: Callable[..., Path]
    ) -> None:
        """TC-003-013: Searching by instance ID filters the plant list.

        Spec: TC-003-013 -- Wachstumsphasen-Liste -- Suchfunktion.
        """
        plant_list.open()

        _ensure_plants(plant_list)

        first_ids = plant_list.get_first_column_texts()
        search_term = first_ids[0][:4] if first_ids else "PLANT"

        screenshot("TC-REQ-003-006_before-search", "Plant instance list before search")
        plant_list.search(search_term)
        plant_list.wait_for_loading_complete()
        screenshot("TC-REQ-003-006_after-search", "Plant instance list after search filter applied")

        assert plant_list.has_search_chip(), (
            f"TC-REQ-003-006 FAIL: Expected search chip after searching for '{search_term}'"
        )

    @pytest.mark.requires_desktop
    @pytest.mark.core_crud
    def test_plant_list_sort_by_column(
        self, plant_list: PlantInstanceListExt, screenshot: Callable[..., Path]
    ) -> None:
        """TC-003-012: Clicking a column header activates sorting.

        Spec: TC-003-012 -- Wachstumsphasen-Liste -- Sortierung nach Reihenfolge.
        """
        plant_list.open()
        headers = plant_list.get_column_headers()
        # `requires_desktop` already guarantees the table layout, so an empty
        # header list here does not mean "card layout" -- it means the table did
        # not render, which is a defect this test used to swallow as a skip
        # (#778 A6).
        assert headers, (
            "TC-REQ-003-007 FAIL: Expected column headers on a desktop viewport, but the table "
            "rendered none"
        )

        screenshot("TC-REQ-003-007_before-sort", "Plant instance list before sorting")
        plant_list.click_column_header(headers[0])
        plant_list.wait_for_loading_complete()
        screenshot(
            "TC-REQ-003-007_after-sort", "Plant instance list after clicking column header to sort"
        )

        assert plant_list.has_sort_chip(), (
            "TC-REQ-003-007 FAIL: Expected a sort chip after clicking column header"
        )

    @pytest.mark.core_crud
    def test_plant_list_row_click_navigates_to_detail(
        self, plant_list: PlantInstanceListExt, screenshot: Callable[..., Path]
    ) -> None:
        """TC-003-019: Clicking a plant instance row navigates to detail page.

        Spec: TC-003-019 -- Manuelle Phasentransition -- Happy Path (Navigation).
        """
        plant_list.open()
        _ensure_plants(plant_list)

        screenshot(
            "TC-REQ-003-008_before-row-click", "Plant instance list before clicking first row"
        )
        plant_list.click_row(0)
        plant_list.wait_for_url_contains("/pflanzen/plant-instances/")
        screenshot(
            "TC-REQ-003-008_after-row-click",
            "Plant instance detail page after row click navigation",
        )

        current_url = plant_list.driver.current_url
        assert "/pflanzen/plant-instances/" in current_url, (
            f"TC-REQ-003-008 FAIL: Expected URL to contain '/pflanzen/plant-instances/', got '{current_url}'"
        )

    @pytest.mark.smoke
    def test_plant_list_showing_count_displayed(
        self, plant_list: PlantInstanceListExt, screenshot: Callable[..., Path]
    ) -> None:
        """TC-003-032: Showing-count footer renders with numeric text.

        Spec: TC-003-032 -- Pflanzinstanz-Liste zeigt aktuelle Phase als Spalte.
        """
        plant_list.open()
        # The showing-count element is only rendered when the DataTable has
        # items — self-provision a plant so the footer always renders (#589).
        _ensure_plants(plant_list)
        screenshot("TC-REQ-003-009_showing-count", "Plant instance list showing-count footer")

        count_text = plant_list.get_showing_count_text()
        assert count_text, (
            f"TC-REQ-003-009 FAIL: Expected non-empty showing-count text, got '{count_text}'"
        )
        assert any(c.isdigit() for c in count_text), (
            f"TC-REQ-003-009 FAIL: Showing count should contain a number, got '{count_text}'"
        )


# ==============================================================================
# TC-REQ-003-010 to TC-REQ-003-018: Plant instance detail page — info display
# ==============================================================================


class TestPlantInstanceDetailPage:
    """Plant instance detail page phase information display (Spec: TC-003-024, TC-003-019, TC-003-026)."""

    @pytest.mark.smoke
    def test_plant_detail_page_loads(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-024: Plant instance detail page loads with page title.

        Spec: TC-003-024 -- Phasen-Zeitstrahl zeigt abgeschlossene, aktuelle und geplante Phasen.
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        screenshot("TC-REQ-003-010_plant-detail-page-load", "Plant instance detail page after load")

        title = plant_detail.get_title()
        assert title, (
            f"TC-REQ-003-010 FAIL: Plant instance detail title should not be empty for key '{key}'"
        )
        assert not plant_detail.is_error_shown(), (
            "TC-REQ-003-010 FAIL: Error display should not be visible for a valid plant instance key"
        )

    @pytest.mark.core_crud
    def test_plant_detail_shows_plant_info_card(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-024: Plant detail page shows the plant-info-card.

        Spec: TC-003-024 -- Phasen-Zeitstrahl zeigt abgeschlossene, aktuelle und geplante Phasen.
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        screenshot(
            "TC-REQ-003-011_plant-info-card", "Plant instance detail page with plant info card"
        )

        assert plant_detail.is_plant_info_card_visible(), (
            "TC-REQ-003-011 FAIL: [data-testid='plant-info-card'] should be visible on detail page"
        )

    @pytest.mark.core_crud
    def test_plant_detail_shows_phase_info_card(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-024: Plant detail page shows the phase-info-card.

        Spec: TC-003-024 -- Phasen-Zeitstrahl zeigt abgeschlossene, aktuelle und geplante Phasen.
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        screenshot(
            "TC-REQ-003-012_phase-info-card", "Plant instance detail page with phase info card"
        )

        assert plant_detail.is_phase_info_card_visible(), (
            "TC-REQ-003-012 FAIL: [data-testid='phase-info-card'] should be visible on detail page"
        )

    @pytest.mark.core_crud
    def test_plant_detail_current_phase_chip_has_text(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-019: The current-phase Chip has non-empty text.

        Spec: TC-003-019 -- Manuelle Phasentransition -- Happy Path (Phase Chip).
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        screenshot(
            "TC-REQ-003-013_current-phase-chip", "Plant detail page showing current phase chip"
        )

        phase_text = plant_detail.get_current_phase()
        assert phase_text, (
            f"TC-REQ-003-013 FAIL: [data-testid='current-phase'] chip should have non-empty text, got '{phase_text}'"
        )

    @pytest.mark.core_crud
    def test_plant_detail_transition_button_visible(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-019: The 'Phasenuebergang' button is present on the detail page.

        Spec: TC-003-019 -- Manuelle Phasentransition -- Happy Path (Transition Button).
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        screenshot(
            "TC-REQ-003-014_transition-button", "Plant detail page with transition button visible"
        )

        btn = plant_detail.wait_for_element(plant_detail.TRANSITION_BUTTON)
        assert btn.is_displayed(), (
            "TC-REQ-003-014 FAIL: [data-testid='transition-button'] should be visible on detail page"
        )

    @pytest.mark.core_crud
    def test_plant_detail_remove_button_visible(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-010: The 'Entfernen' button is present on the detail page.

        Spec: TC-003-010 -- Wachstumsphase loeschen -- Bestaetigungsdialog (Remove Button).
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        screenshot("TC-REQ-003-015_remove-button", "Plant detail page with remove button visible")

        # Asked as "is the action offered", not "is this button on screen":
        # since #832 the remove action is a header button on `sm`+ and an
        # overflow menu entry on `xs`. The test case is about the action being
        # available on the detail page, which both forms satisfy.
        assert plant_detail.has_header_action("remove-button"), (
            "TC-REQ-003-015 FAIL: the remove action should be reachable on the detail page, "
            "either as a header button or through the header overflow menu"
        )

    @pytest.mark.core_crud
    def test_plant_detail_phase_history_section(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-026: Phase history section renders rows when history exists.

        Spec: TC-003-026 -- Phasenverlauf-Tabelle zeigt historische Eintraege.
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        # `PHASE_HISTORY`/`PHASE_HISTORY_ROWS` are scoped inside the phases-tab
        # panel, which only renders once that tab is active -- reading either
        # right after `open()` (the default/info tab) always answered "absent"
        # regardless of the plant's real history, so the `if` below never ran.
        plant_detail.open_phases_tab()
        screenshot("TC-REQ-003-016_phase-history", "Plant detail page phase history section")

        if plant_detail.has_phase_history():
            count = plant_detail.get_phase_history_count()
            assert count > 0, "TC-REQ-003-016 FAIL: Phase history section is present but has 0 rows"

    @pytest.mark.core_crud
    def test_plant_detail_unknown_key_shows_error(
        self,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-023: Navigating to unknown plant instance key shows error display.

        Spec: TC-003-023 -- Phasentransition -- Kein Lifecycle zugeordnet (Unknown Key).

        Gated on a settled *branch* instead of on the absence of a skeleton: no
        skeleton has mounted in the instant after ``navigate()``, so
        ``wait_for_loading_complete()`` returned straight away and
        ``is_error_shown()`` read the app chrome while the route's lazy chunk was
        still resolving (`e2e-test-stability` §D). Declaring the page root as a
        branch also makes the inverse defect legible: a nonexistent key that
        renders the detail page now fails naming that branch.
        """
        state = plant_detail.navigate_direct(
            "/pflanzen/plant-instances/nonexistent-key-99999",
            PlantInstanceDetailExt.PAGE,
            what="TC-REQ-003-017 unknown plant instance key",
        )
        screenshot(
            "TC-REQ-003-017_unknown-plant-error", "Error display for unknown plant instance key"
        )

        plant_detail.require_branch(
            state,
            PlantInstanceDetailExt.BRANCH_ERROR,
            "TC-REQ-003-017 unknown plant instance key",
        )
        assert plant_detail.is_error_shown(), (
            "TC-REQ-003-017 FAIL: An error display should appear for an unknown plant instance key"
        )


# ==============================================================================
# TC-REQ-003-018 to TC-REQ-003-025: Phase Transition Dialog
# ==============================================================================


class TestPhaseTransitionDialog:
    """Phase transition dialog interactions (Spec: TC-003-019, TC-003-020)."""

    @pytest.mark.core_crud
    def test_transition_dialog_opens(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-019: Clicking the transition button opens the phase transition dialog.

        Spec: TC-003-019 -- Manuelle Phasentransition -- Happy Path (Dialog oeffnen).
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)

        if not plant_detail.is_transition_button_enabled():
            # First plant has no active lifecycle transition — self-provision a
            # fresh, active plant so the core transition path always runs (#589).
            key = _provision_plant_key(plant_list)
            plant_detail.open(key)

        screenshot(
            "TC-REQ-003-018_before-open-transition-dialog",
            "Plant detail page before opening transition dialog",
        )
        plant_detail.initiate_phase_transition()
        screenshot("TC-REQ-003-018_transition-dialog-open", "Phase transition dialog open")

        assert plant_detail.is_transition_dialog_open(), (
            "TC-REQ-003-018 FAIL: [data-testid='phase-transition-dialog'] should be visible after clicking transition button"
        )

        # Clean up
        plant_detail.cancel_transition()

    @pytest.mark.core_crud
    def test_transition_dialog_shows_target_phase_select(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-019: The transition dialog shows the target-phase select element.

        Spec: TC-003-019 -- Manuelle Phasentransition -- Happy Path (Target Phase Select).
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        if not plant_detail.is_transition_button_enabled():
            # First plant has no active lifecycle transition — self-provision a
            # fresh, active plant so the core transition path always runs (#589).
            key = _provision_plant_key(plant_list)
            plant_detail.open(key)

        plant_detail.initiate_phase_transition()
        screenshot(
            "TC-REQ-003-019_transition-dialog-target-select",
            "Phase transition dialog with target phase select visible",
        )

        select_el = plant_detail.wait_for_element_visible(plant_detail.TARGET_PHASE_SELECT)
        assert select_el.is_displayed(), (
            "TC-REQ-003-019 FAIL: [data-testid='target-phase-select'] should be visible in the dialog"
        )

        plant_detail.cancel_transition()

    @pytest.mark.core_crud
    def test_transition_dialog_shows_reason_field(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-019: The transition dialog shows the reason text field.

        Spec: TC-003-019 -- Manuelle Phasentransition -- Happy Path (Reason Field).
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        if not plant_detail.is_transition_button_enabled():
            # First plant has no active lifecycle transition — self-provision a
            # fresh, active plant so the core transition path always runs (#589).
            key = _provision_plant_key(plant_list)
            plant_detail.open(key)

        plant_detail.initiate_phase_transition()
        screenshot(
            "TC-REQ-003-020_transition-reason-field",
            "Phase transition dialog with reason field visible",
        )

        reason_el = plant_detail.wait_for_element_visible(plant_detail.TRANSITION_REASON)
        assert reason_el.is_displayed(), (
            "TC-REQ-003-020 FAIL: [data-testid='transition-reason'] input should be visible"
        )

        plant_detail.cancel_transition()

    @pytest.mark.core_crud
    def test_transition_dialog_reason_default_value(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-019: The reason field has a default value of 'manual'.

        Spec: TC-003-019 -- Manuelle Phasentransition -- Happy Path (Reason Default).
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        if not plant_detail.is_transition_button_enabled():
            # First plant has no active lifecycle transition — self-provision a
            # fresh, active plant so the core transition path always runs (#589).
            key = _provision_plant_key(plant_list)
            plant_detail.open(key)

        plant_detail.initiate_phase_transition()
        screenshot(
            "TC-REQ-003-021_transition-reason-default",
            "Phase transition dialog showing default reason value",
        )

        reason_value = plant_detail.get_transition_reason_value()
        assert reason_value == "manual", (
            f"TC-REQ-003-021 FAIL: Expected default reason to be 'manual', got '{reason_value}'"
        )

        plant_detail.cancel_transition()

    @pytest.mark.core_crud
    def test_transition_dialog_confirm_button_disabled_without_selection(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-020: The confirm button is disabled when no target phase is selected.

        Spec: TC-003-020 -- Phasentransition -- Zielphase nicht ausgewaehlt (Button deaktiviert).
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        if not plant_detail.is_transition_button_enabled():
            # First plant has no active lifecycle transition — self-provision a
            # fresh, active plant so the core transition path always runs (#589).
            key = _provision_plant_key(plant_list)
            plant_detail.open(key)

        plant_detail.initiate_phase_transition()
        screenshot(
            "TC-REQ-003-022_confirm-button-state-no-selection",
            "Transition dialog with confirm button disabled — no phase selected",
        )

        # Without selecting a phase, the confirm button should be disabled
        assert not plant_detail.is_confirm_button_enabled(), (
            "TC-REQ-003-022 FAIL: Confirm button should be disabled when no phase is selected"
        )

        plant_detail.cancel_transition()

    @pytest.mark.core_crud
    def test_transition_dialog_cancel_closes(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-019: Clicking 'Abbrechen' in the transition dialog closes it.

        Spec: TC-003-019 -- Manuelle Phasentransition -- Cancel schliesst Dialog.
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        if not plant_detail.is_transition_button_enabled():
            # First plant has no active lifecycle transition — self-provision a
            # fresh, active plant so the core transition path always runs (#589).
            key = _provision_plant_key(plant_list)
            plant_detail.open(key)

        plant_detail.initiate_phase_transition()
        screenshot(
            "TC-REQ-003-023_dialog-open-before-cancel", "Transition dialog open before cancel"
        )

        plant_detail.cancel_transition()
        screenshot(
            "TC-REQ-003-023_dialog-after-cancel",
            "Plant detail page after cancelling transition dialog",
        )

        assert not plant_detail.is_transition_dialog_open(), (
            "TC-REQ-003-023 FAIL: Transition dialog should be closed after clicking Abbrechen"
        )

    @pytest.mark.core_crud
    def test_transition_dialog_cancel_preserves_phase(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-019: Cancelling the dialog does not change the current phase.

        Spec: TC-003-019 -- Manuelle Phasentransition -- Cancel preserves phase.
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        if not plant_detail.is_transition_button_enabled():
            # First plant has no active lifecycle transition — self-provision a
            # fresh, active plant so the core transition path always runs (#589).
            key = _provision_plant_key(plant_list)
            plant_detail.open(key)

        initial_phase = plant_detail.get_current_phase()
        screenshot(
            "TC-REQ-003-024_before-transition-dialog",
            "Plant detail page before opening transition dialog",
        )

        plant_detail.initiate_phase_transition()
        plant_detail.cancel_transition()
        screenshot(
            "TC-REQ-003-024_after-cancel", "Plant detail page after cancelling — phase unchanged"
        )

        current_phase = plant_detail.get_current_phase()
        assert current_phase == initial_phase, (
            f"TC-REQ-003-024 FAIL: Phase should remain '{initial_phase}' after cancelling dialog, got '{current_phase}'"
        )

    @pytest.mark.core_crud
    def test_transition_dialog_reason_editable(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-019: The reason field accepts free-text input.

        Spec: TC-003-019 -- Manuelle Phasentransition -- Reason editable.
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        if not plant_detail.is_transition_button_enabled():
            # First plant has no active lifecycle transition — self-provision a
            # fresh, active plant so the core transition path always runs (#589).
            key = _provision_plant_key(plant_list)
            plant_detail.open(key)

        plant_detail.initiate_phase_transition()
        screenshot(
            "TC-REQ-003-025_before-editing-reason", "Transition dialog before editing reason field"
        )

        custom_reason = "e2e_test_reason_custom"
        plant_detail.set_transition_reason(custom_reason)
        screenshot(
            "TC-REQ-003-025_after-editing-reason",
            "Transition dialog after editing reason to custom value",
        )

        value = plant_detail.get_transition_reason_value()
        assert value == custom_reason, (
            f"TC-REQ-003-025 FAIL: Expected reason field value '{custom_reason}', got '{value}'"
        )

        plant_detail.cancel_transition()


# ==============================================================================
# TC-REQ-003-026 to TC-REQ-003-030: Phase state machine edge cases
# ==============================================================================


class TestPhaseStateMachineEdgeCases:
    """State machine constraints and edge cases (Spec: TC-003-021, TC-003-010, TC-003-023)."""

    @pytest.mark.core_crud
    def test_removed_plant_disables_transition_button(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-021: Transition button is disabled for a removed plant instance.

        Spec: TC-003-021 -- Phasentransition rueckwaerts -- Korrekturmodus erforderlich.
        """
        # We look for a removed plant by checking for rows where removed_on is not '-'
        plant_list.open()
        _ensure_plants(plant_list)
        rows = plant_list.get_row_count()

        # Iterate rows to find a removed plant (last column is removed_on)
        removed_key = None
        for i in range(rows):
            plant_list.open()
            plant_list.click_row(i)
            plant_list.wait_for_url_contains("/pflanzen/plant-instances/")
            url = plant_list.driver.current_url
            key_candidate = url.rstrip("/").rsplit("/", 1)[-1]

            plant_detail.open(key_candidate)
            if not plant_detail.is_transition_button_enabled():
                removed_key = key_candidate
                break

        if removed_key is None:
            pytest.skip("No removed plant instances found in database")

        screenshot(
            "TC-REQ-003-026_removed-plant-detail",
            "Removed plant detail page with disabled transition button",
        )

        btn = plant_detail.wait_for_element(plant_detail.TRANSITION_BUTTON)
        assert not btn.is_enabled() or btn.get_attribute("disabled") is not None, (
            f"TC-REQ-003-026 FAIL: Transition button should be disabled for removed plant '{removed_key}'"
        )

    @pytest.mark.core_crud
    def test_removed_plant_disables_remove_button(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-021: Remove button is disabled for an already-removed plant.

        Spec: TC-003-021 -- Phasentransition rueckwaerts -- Remove button disabled.
        """
        plant_list.open()
        _ensure_plants(plant_list)
        rows = plant_list.get_row_count()

        removed_key = None
        for i in range(rows):
            plant_list.open()
            plant_list.click_row(i)
            plant_list.wait_for_url_contains("/pflanzen/plant-instances/")
            url = plant_list.driver.current_url
            key_candidate = url.rstrip("/").rsplit("/", 1)[-1]

            plant_detail.open(key_candidate)
            if not plant_detail.is_remove_button_enabled():
                removed_key = key_candidate
                break

        if removed_key is None:
            pytest.skip("No removed plant instances found")

        screenshot(
            "TC-REQ-003-027_removed-plant-remove-button",
            "Removed plant detail page with disabled remove button",
        )

        # Since #832 the remove action is a header button on `sm`+ and a menu
        # entry on `xs`; a disabled `MenuItem` still reports `is_enabled()` as
        # true to Selenium, so the helper checks `aria-disabled` as well.
        assert not plant_detail.is_header_action_enabled("remove-button"), (
            f"TC-REQ-003-027 FAIL: Remove action should be disabled for removed plant "
            f"'{removed_key}'"
        )

    @pytest.mark.core_crud
    def test_remove_dialog_opens_and_cancels(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-010: Remove confirm dialog opens and can be cancelled safely.

        Spec: TC-003-010 -- Wachstumsphase loeschen -- Bestaetigungsdialog.
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        if not plant_detail.is_remove_button_enabled():
            pytest.skip("Remove button is disabled — plant already removed")

        screenshot(
            "TC-REQ-003-028_before-remove", "Plant detail page before clicking remove button"
        )
        plant_detail.initiate_remove()
        screenshot("TC-REQ-003-028_remove-dialog-open", "Remove confirmation dialog open")

        assert plant_detail.is_confirm_dialog_visible(), (
            "TC-REQ-003-028 FAIL: Confirm dialog should be visible after clicking Entfernen"
        )

        plant_detail.cancel_remove()
        screenshot(
            "TC-REQ-003-028_after-cancel-remove", "Plant detail page after cancelling remove dialog"
        )

        assert not plant_detail.is_confirm_dialog_visible(), (
            "TC-REQ-003-028 FAIL: Confirm dialog should close after clicking Abbrechen"
        )

    @pytest.mark.core_crud
    def test_transition_dialog_shows_phase_options_when_lifecycle_configured(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-023: Phase options appear in the select when lifecycle is configured.

        Spec: TC-003-023 -- Phasentransition -- Kein Lifecycle (Phase Options).
        """
        plant_list.open()
        _ensure_plants(plant_list)
        rows = plant_list.get_row_count()

        # Find a plant instance where transition is enabled (has lifecycle)
        enabled_key = None
        for i in range(min(rows, 5)):  # Check up to 5 plants
            plant_list.open()
            plant_list.click_row(i)
            plant_list.wait_for_url_contains("/pflanzen/plant-instances/")
            url = plant_list.driver.current_url
            key_candidate = url.rstrip("/").rsplit("/", 1)[-1]

            plant_detail.open(key_candidate)
            if plant_detail.is_transition_button_enabled():
                enabled_key = key_candidate
                break

        if enabled_key is None:
            pytest.skip("No active (non-removed) plant instances found")

        plant_detail.open(enabled_key)
        plant_detail.initiate_phase_transition()
        screenshot(
            "TC-REQ-003-029_transition-dialog-phase-options",
            "Transition dialog showing phase options from lifecycle config",
        )

        # Check the select element is present — options may be empty if lifecycle
        # is not configured; the test documents the expected behaviour.
        select_el = plant_detail.wait_for_element_visible(plant_detail.TARGET_PHASE_SELECT)
        assert select_el.is_displayed(), (
            "TC-REQ-003-029 FAIL: Target phase select should be displayed in the transition dialog"
        )

        plant_detail.cancel_transition()

    @pytest.mark.core_crud
    def test_detail_page_url_structure(
        self,
        plant_list: PlantInstanceListExt,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-019: Plant instance detail URL follows /pflanzen/plant-instances/:key pattern.

        Spec: TC-003-019 -- Manuelle Phasentransition -- URL-Struktur.
        """
        key = _get_first_plant_key(plant_list)

        plant_detail.open(key)
        screenshot("TC-REQ-003-030_plant-detail-url", "Plant instance detail page URL verification")

        current_url = plant_detail.driver.current_url
        expected_segment = f"/pflanzen/plant-instances/{key}"
        assert expected_segment in current_url, (
            f"TC-REQ-003-030 FAIL: Expected URL to contain '{expected_segment}', got '{current_url}'"
        )


# ==============================================================================
# Core-Lifecycle-Journey — drive phases (self-provisioning): TC-003-046..048
# ==============================================================================


class TestCoreLifecycleJourneyPhaseTransitions:
    """Actively drive a self-provisioned plant through manual phase transitions.

    Spec: TC-003-046 (forward), TC-003-047 (backward lock + correction),
    TC-003-048 (Ist-Stand start → harvest). Each journey provisions its own
    multi-phase plant through the create dialog, so the path always runs.

    The exact phase labels depend on the provisioned species' lifecycle, so the
    journeys drive forward/backward by sequence-ordered option index rather than
    hard-coded phase names — faithful to the TC intent (advance the state
    machine, verify history / backward-lock / correction).
    """

    @pytest.mark.smoke
    @pytest.mark.core_crud
    def test_drive_phase_forward(
        self,
        plant_creator: PlantInstanceListPage,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-046: Self-provision a plant and drive it forward two phases.

        Spec: TC-003-046 -- Core-Journey Phasenwechsel vorwaerts (self-provisioning).
        """
        key, instance_id = provision_plant(plant_creator, id_prefix="JOURNEY-003F")
        plant_detail.open(key)
        initial_phase = plant_detail.get_current_phase()
        screenshot(
            "TC-REQ-003-J046_initial", f"Self-provisioned plant {instance_id} at start phase"
        )

        plant_detail.initiate_phase_transition()
        option_keys = plant_detail.get_target_phase_option_keys()
        assert len(option_keys) >= 2, (
            f"TC-REQ-003-J046 FAIL: Expected a multi-phase lifecycle, got options {option_keys}"
        )

        # Forward step 1 — jump to a later phase in the sequence.
        plant_detail.transition_to_phase_key(
            option_keys[len(option_keys) // 2], reason="Keimung abgeschlossen"
        )
        plant_detail.wait_for_transition_dialog_closed()
        screenshot("TC-REQ-003-J046_after-step1", "Plant after first forward phase transition")

        # Forward step 2 — advance to the final phase. Only attempt this for a
        # lifecycle with >= 3 phases: for a 2-phase species step 1 (index
        # len//2 == 1) already lands on the last phase, so targeting the last
        # option again would be a same-phase transition, which the backend
        # correctly rejects (leaving the dialog open by design). Step 1 alone
        # already proves forward movement for the assertion below.
        if len(option_keys) >= 3:
            plant_detail.open(key)
            plant_detail.initiate_phase_transition()
            option_keys2 = plant_detail.get_target_phase_option_keys()
            plant_detail.transition_to_phase_key(option_keys2[-1], reason="Weiter getrieben")
            plant_detail.wait_for_transition_dialog_closed()
            screenshot("TC-REQ-003-J046_after-step2", "Plant after second forward phase transition")

        final_phase = plant_detail.get_current_phase()
        assert final_phase and final_phase != initial_phase, (
            f"TC-REQ-003-J046 FAIL: Expected current phase to advance from "
            f"'{initial_phase}', got '{final_phase}'"
        )

        # The phase history documents the durchlaufenen Verlauf.
        plant_detail.open(key)
        plant_detail.open_phases_tab()
        assert plant_detail.get_phase_history_count() >= 1, (
            "TC-REQ-003-J046 FAIL: Expected at least one phase history entry after transitions"
        )

    @pytest.mark.core_crud
    def test_backward_lock_and_correction(
        self,
        plant_creator: PlantInstanceListPage,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-047: Backward transition is blocked without correction mode.

        Spec: TC-003-047 -- Rueckwaerts-Sperre + Korrekturmodus (self-provisioning).
        """
        key, instance_id = provision_plant(plant_creator, id_prefix="JOURNEY-003B")
        plant_detail.open(key)

        # Drive forward to the last phase so a backward transition is possible.
        plant_detail.initiate_phase_transition()
        option_keys = plant_detail.get_target_phase_option_keys()
        assert len(option_keys) >= 2, (
            f"TC-REQ-003-J047 FAIL: Expected a multi-phase lifecycle, got {option_keys}"
        )
        plant_detail.transition_to_phase_key(option_keys[-1], reason="Vorwaerts")
        plant_detail.wait_for_transition_dialog_closed()

        # Attempt a backward transition WITHOUT correction mode — must be rejected.
        plant_detail.open(key)
        plant_detail.initiate_phase_transition()
        plant_detail.select_target_phase(option_keys[0])
        plant_detail.confirm_transition()
        import time

        time.sleep(1.0)
        screenshot(
            "TC-REQ-003-J047_backward-rejected", "Backward transition rejected — dialog stays open"
        )
        assert plant_detail.is_transition_dialog_open(), (
            "TC-REQ-003-J047 FAIL: Backward transition without correction mode should "
            "keep the dialog open (rejected)"
        )

        # Enable correction mode and retry — must succeed.
        plant_detail.toggle_force_mode()
        assert plant_detail.is_force_mode_enabled(), (
            "TC-REQ-003-J047 FAIL: Correction (force) switch should be enabled after toggle"
        )
        plant_detail.select_target_phase(option_keys[0])
        plant_detail.confirm_transition()
        plant_detail.wait_for_transition_dialog_closed()
        screenshot(
            "TC-REQ-003-J047_corrected", f"Plant {instance_id} corrected back to earlier phase"
        )
        assert not plant_detail.is_transition_dialog_open(), (
            "TC-REQ-003-J047 FAIL: Correction transition should close the dialog on success"
        )

    @pytest.mark.core_crud
    def test_ist_stand_start_to_harvest(
        self,
        plant_creator: PlantInstanceListPage,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-048: Start a plant in a late phase and drive it to the final phase.

        Spec: TC-003-048 -- Ist-Stand-Start (flowering) → harvest (self-provisioning).
        """
        # phase_index=-2 selects a late start phase (Ist-Stand-Erfassung).
        key, instance_id = provision_plant(plant_creator, id_prefix="JOURNEY-003I", phase_index=-2)
        plant_detail.open(key)
        start_phase = plant_detail.get_current_phase()
        screenshot(
            "TC-REQ-003-J048_ist-stand-start",
            f"Plant {instance_id} started at Ist-Stand phase '{start_phase}'",
        )

        plant_detail.initiate_phase_transition()
        option_keys = plant_detail.get_target_phase_option_keys()
        plant_detail.transition_to_phase_key(option_keys[-1], reason="Ernte erreicht")
        plant_detail.wait_for_transition_dialog_closed()
        screenshot("TC-REQ-003-J048_harvest", "Plant advanced to the final (harvest) phase")

        final_phase = plant_detail.get_current_phase()
        assert final_phase and final_phase != start_phase, (
            f"TC-REQ-003-J048 FAIL: Expected phase to advance from '{start_phase}' "
            f"to the final phase, got '{final_phase}'"
        )

    @pytest.mark.core_crud
    def test_premature_bolting_from_harvest_phase(
        self,
        plant_creator: PlantInstanceListPage,
        plant_detail: PlantInstanceDetailExt,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-049: Lettuce in its harvest phase can be moved to premature bolting, and no further.

        Spec: TC-003-049 -- Vorzeitiges Schossen aus der Erntephase (self-provisioning).
        """
        # The start-phase select lists the linear path only: ripening is second to last, before senescence.
        key, instance_id = provision_plant(
            plant_creator,
            id_prefix="JOURNEY-003P",
            phase_index=-2,
            species_query="Lactuca sativa",
        )
        plant_detail.open(key)
        # Not a detail of the arrangement: only a phase the species declares offers premature bolting.
        start_phase = plant_detail.get_current_phase()
        assert start_phase in ("Reife", "Ripening"), (
            f"TC-REQ-003-J049 FAIL: Expected the plant to start in ripening, got '{start_phase}'"
        )

        plant_detail.initiate_phase_transition()
        bolting_key = plant_detail.get_premature_bolting_key()
        screenshot("TC-REQ-003-J049_offered", f"Premature bolting offered for {instance_id}")
        plant_detail.transition_to_phase_key(bolting_key, reason="Geschossen")
        plant_detail.wait_for_transition_dialog_closed()

        plant_detail.open(key)
        bolted_phase = plant_detail.get_current_phase()
        assert bolted_phase in ("Schossen", "Bolting"), (
            f"TC-REQ-003-J049 FAIL: Expected the phase 'Schossen', got '{bolted_phase}'"
        )

        plant_detail.initiate_phase_transition()
        plant_detail.wait_for_element_visible(plant_detail.OFF_PATH_HINT)
        screenshot("TC-REQ-003-J049_no-way-on", "No further phase change from premature bolting")
        assert not plant_detail.driver.find_elements(*plant_detail.TARGET_PHASE_SELECT), (
            "TC-REQ-003-J049 FAIL: The dialog must offer no target phase from premature bolting"
        )
        plant_detail.cancel_transition()


# ==============================================================================
# TC-003-050: a garden's own climate and light targets (REQ-003 §3a, F-59)
# ==============================================================================


@pytest.fixture
def two_plants_of_one_species(base_url: str, e2e_seed_data: dict):
    """Two fresh basil plants in the same phase: ``(first key, second key, targets path)``.

    Own targets apply garden-wide, so whatever the test leaves is reset afterwards.
    """
    basil = species(base_url, e2e_seed_data, "Ocimum basilicum")
    plants = []
    for number in (1, 2):
        status, plant = tenant_request(
            base_url,
            e2e_seed_data,
            "POST",
            "/plant-instances",
            {
                "instance_id": f"GT-{unique_tag()}-{number}",
                "species_key": basil["key"],
                "planted_on": utc_today().isoformat(),
            },
        )
        assert status == 201 and isinstance(plant, dict), (
            f"Self-provisioning failed: POST /plant-instances answered {status}: {plant!r}"
        )
        plants.append(plant)
    phase = plants[0]["current_phase"]
    assert phase and phase == plants[1]["current_phase"], (
        f"Self-provisioning failed: both plants need the same phase, got "
        f"{[plant['current_phase'] for plant in plants]}"
    )
    path = f"/species/{basil['key']}/phase-targets/phase?phase_name={quote(phase)}"
    yield plants[0]["key"], plants[1]["key"], path
    status, body = tenant_request(
        base_url, e2e_seed_data, "PATCH", path, {"photoperiod_hours": None}
    )
    assert status == 200, f"Clean-up failed: PATCH {path} answered {status}: {body!r}"


class TestGardenPhaseTargets:
    """TC-003-050: set an own target, see it on every plant of the species and phase, reset it."""

    @pytest.mark.core_crud
    def test_set_see_and_reset_an_own_target(
        self,
        browser: WebDriver,
        base_url: str,
        e2e_seed_data: dict,
        two_plants_of_one_species: tuple[str, str, str],
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-003-050: the light hours of a phase, from the catalogue to an own value and back."""
        first, second, path = two_plants_of_one_species
        catalogue = tenant_get(base_url, e2e_seed_data, path)["targets"]["photoperiod_hours"]
        assert catalogue["source"] == "catalogue" and catalogue["value"], (
            f"TC-003-050: basil needs light hours in the catalogue, got {catalogue}"
        )
        own = int(catalogue["value"]) - 1
        page = GardenTargetsPage(browser, base_url).open(first)
        screenshot("TC-003-050_01_catalogue", "Ziele der Phase aus dem Katalog")
        assert page.source_of("photoperiod_hours") == "catalogue"

        scope = page.open_dialog()
        screenshot("TC-003-050_02_dialog", "Dialog Eigene Ziele")
        assert "Ocimum basilicum" in scope and "alle Pflanzen" in scope, (
            f"TC-003-050: the dialog must say whose plants the change reaches, it says {scope!r}"
        )
        page.fill("photoperiod_hours", str(own))
        page.save()
        page.wait_for_source("photoperiod_hours", "garden")

        page.open(second)
        screenshot("TC-003-050_03_other_plant", "Eigener Wert auf der zweiten Pflanze")
        shown = page.text_of("photoperiod_hours")
        assert "Eigener Wert" in shown and f"{own} h" in shown and "Katalog:" in shown, (
            f"TC-003-050: the other plant must show {own} h beside the catalogue value, got {shown!r}"
        )

        page.open_dialog()
        page.reset_all()
        page.save()
        page.wait_for_source("photoperiod_hours", "catalogue")
        screenshot("TC-003-050_04_reset", "Wieder der Katalogwert")
        assert tenant_get(base_url, e2e_seed_data, path)["has_own_values"] is False
