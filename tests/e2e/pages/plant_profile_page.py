"""Page object for the "Profil" tab of a plant (REQ-055 §25.2-§25.4, §26, F-43 to F-45)."""

from __future__ import annotations

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webelement import WebElement

from .base_page import BasePage, Locator, SettledState


def _testid(name: str) -> Locator:
    return (By.CSS_SELECTOR, f"[data-testid='identity-{name}']")


class PlantProfilePage(BasePage):
    """Give a plant a profile, share it and take it back. Every locator is a ``data-testid``."""

    PATH_PREFIX = "/pflanzen/plant-instances"

    TAB = (By.CSS_SELECTOR, "[data-testid='plant-identity-tab']")
    EMPTY = _testid("empty-state")
    CARD = _testid("card")
    LEVEL_CHIP = _testid("level-chip")
    NUDGE = _testid("nudge")
    MESSENGER_DIALOG = _testid("messenger-dialog")
    SLUG_INPUT = _testid("slug-input")
    ADDRESS_ERROR = _testid("address-error")
    SUGGESTIONS = (By.CSS_SELECTOR, "[data-testid='identity-address-suggestions'] [role='button']")
    DELETE_ECHO = (By.CSS_SELECTOR, "[data-testid='identity-delete-confirm-input'] input")
    DELETE_PASSWORD = (
        By.CSS_SELECTOR,
        "[data-testid='identity-delete-dialog'] input[type='password']",
    )
    OWN_PHOTO = (By.CSS_SELECTOR, "img[data-testid='identity-preview-photo']")
    LINK_FIELD = (By.CSS_SELECTOR, "[data-testid='identity-link-url'] input")
    CONFIRM_DIALOG = (By.CSS_SELECTOR, "[data-testid='confirm-dialog']")
    CONFIRM = (By.CSS_SELECTOR, "[data-testid='confirm-dialog-confirm']")
    OWN_ACTIONS = (By.CSS_SELECTOR, "[data-testid='policy-own-actions'] input")
    RULES_SAVED = (By.CSS_SELECTOR, "[data-testid='policy-saving']")
    MORE_RULES = (By.CSS_SELECTOR, "[data-testid='policy-more']")
    DEFAULT_RULES = (By.CSS_SELECTOR, "[data-testid='policy-reset']")
    PREVIEW_EVENTS = (
        By.CSS_SELECTOR,
        "[data-testid='identity-preview'] [data-testid^='public-event-']",
    )
    PREVIEW_EVENTS_EMPTY = (
        By.CSS_SELECTOR,
        "[data-testid='identity-preview'] [data-testid='public-events-empty']",
    )
    CAMERA = (By.CSS_SELECTOR, "[data-testid='photo-to-profile-camera']")
    PHOTO_BUTTON = (By.CSS_SELECTOR, "[data-testid='photo-to-profile']")
    PHOTO_DIALOG = (By.CSS_SELECTOR, "[data-testid='plant-photo-upload-dialog']")
    PHOTO_LOOK = (By.CSS_SELECTOR, "[data-testid='plant-photo-upload-preview']")
    PHOTO_TEXT = (By.CSS_SELECTOR, "[data-testid='photo-alt-text']")
    PHOTO_SHOW = (By.CSS_SELECTOR, "[data-testid='plant-photo-upload-confirm']")
    PHOTO_PLACE = (By.CSS_SELECTOR, "[data-testid='photo-on-profile']")
    DETAIL_PAGE = (By.CSS_SELECTOR, "[data-testid='plant-instance-detail-page']")
    COVER_IN_NUDGE = (
        By.CSS_SELECTOR,
        "[data-testid='identity-nudge'] img[data-testid='plant-cover-image']",
    )

    def open(self, plant_key: str) -> SettledState:
        """Deep-link to the tab (``#identity``). Settles on the profile or on "empty"; the test says which one it needs."""
        # The same document with another fragment only would not be loaded again.
        self.driver.get("about:blank")
        self.navigate(f"{self.PATH_PREFIX}/{plant_key}#identity")
        return self.wait_for_page_settled(self.CARD, "plant profile", extra={"empty": self.EMPTY})

    def open_info(self, plant_key: str) -> None:
        """The page of the plant on its first tab."""
        self.driver.get("about:blank")
        self.navigate(f"{self.PATH_PREFIX}/{plant_key}")
        self.wait_for_content(self.DETAIL_PAGE, "plant detail page")

    def wait_for_hint_answer(self) -> None:
        """The server said whether the hint is due. Before that, no hint on the page means nothing."""
        self.poll().until(
            lambda d: d.execute_script(
                "return performance.getEntriesByType('resource')"
                ".some((e) => e.name.endsWith('/identity/nudge') && e.responseEnd > 0);"
            ),
            "nobody asked whether the hint is due",
        )

    def part(self, name: str) -> WebElement:
        """The visible element ``identity-<name>``."""
        return self.wait_for_element_visible(_testid(name))

    def has(self, name: str) -> bool:
        """Whether ``identity-<name>`` is there right now; wait for the state of the page before."""
        return bool(self.driver.find_elements(*_testid(name)))

    def press(self, name: str) -> None:
        locator = _testid(name)
        self.scroll_and_click(self.wait_for_element_clickable(locator), locator=locator)

    def wait_gone(self, name: str) -> None:
        self.wait_for_element_hidden(_testid(name))

    def text(self) -> str:
        """What the page shows, open dialogs included."""
        return self.get_body_text()

    def fits_the_screen(self) -> bool:
        """No sideways scrolling."""
        return bool(
            self.driver.execute_script(
                "const e = document.scrollingElement; return e.scrollWidth <= e.clientWidth;"
            )
        )

    # -- The three steps -------------------------------------------------------

    def to_levels(self) -> None:
        """From the empty tab over the confirmed name to "Wer darf das sehen?"."""
        self.press("create")
        self.part("step-1")
        self.press("next")
        self.part("step-2")

    def level(self, level: str) -> WebElement:
        """The radio of one level."""
        return self.wait_for_element(
            (By.CSS_SELECTOR, f"[data-testid='identity-visibility-{level}'] input[type='radio']")
        )

    def choose(self, level: str) -> None:
        if level == "public" and self.has("more-options"):
            self.press("more-options")
        self.press(f"visibility-{level}")
        self.poll().until(lambda _d: self.level(level).is_selected(), f"{level} is not chosen")

    def to_preview(self) -> None:
        self.press("next")
        self.part("step-3")
        self.part("preview")

    def wait_for_own_photo(self) -> None:
        """The photo itself has been decoded, not its placeholder."""
        self.poll(20).until(
            lambda d: d.execute_script(
                "const i = document.querySelector(arguments[0]); return !!i && i.naturalWidth > 0;",
                self.OWN_PHOTO[1],
            ),
            "the preview does not show the plant's own photo",
        )

    # -- The profile -----------------------------------------------------------

    def wait_for_level(self, text: str) -> None:
        self.poll().until(
            lambda _d: self.part("level-chip").text.strip() == text,
            f"the profile does not say {text!r}",
        )

    def change_level(self, level: str) -> None:
        self.press("change-level")
        self.part("level-dialog")
        self.choose(level)

    def save_level(self) -> None:
        self.press("level-save")
        self.wait_gone("level-dialog")

    def confirm(self) -> None:
        """Answer the question that is open with yes."""
        self.scroll_and_click(self.wait_for_element_clickable(self.CONFIRM), locator=self.CONFIRM)
        self.wait_for_element_hidden(self.CONFIRM_DIALOG)

    def address(self) -> str:
        """The link of the profile without the part in front of ``/p/``; the field is empty while it is fetched."""
        self.poll().until(
            lambda _d: self.wait_for_element_visible(self.LINK_FIELD).get_attribute("value"),
            "the link does not appear",
        )
        field = self.wait_for_element_visible(self.LINK_FIELD)
        return (field.get_attribute("value") or "").rpartition("/p/")[2]

    def more(self, action: str) -> None:
        """Open "Mehr" if it is closed, and choose *action*."""
        if not self.has(action):
            self.press("more")
        self.press(action)

    def save_address(self, address: str) -> None:
        self.clear_and_fill(self.wait_for_element_visible(self.SLUG_INPUT), address)
        self.press("address-save")

    def wait_for_address_error(self, text: str) -> None:
        self.poll().until(
            lambda d: any(text in e.text for e in d.find_elements(*self.ADDRESS_ERROR)),
            f"the address field does not say {text!r}",
        )

    def suggestions(self) -> list[str]:
        return [chip.text for chip in self.driver.find_elements(*self.SUGGESTIONS)]

    def type_address_to_delete(self, address: str) -> None:
        self.clear_and_fill(self.wait_for_element_visible(self.DELETE_ECHO), address)

    def type_password(self, password: str) -> None:
        self.wait_for_element_visible(self.DELETE_PASSWORD).send_keys(password)

    def can_delete(self) -> bool:
        return self.part("delete-confirm").is_enabled()

    def paste(self) -> str:
        """What is on the clipboard, pasted with the keyboard: the page may not read it without https."""
        self.driver.execute_script(
            "const f = document.createElement('textarea'); f.id = 'e2e-paste';"
            "f.style.cssText = 'position:fixed;top:0;left:0;z-index:99999'; document.body.append(f); f.focus();"
        )
        field = self.wait_for_element_visible((By.ID, "e2e-paste"))
        field.send_keys(Keys.CONTROL, "v")
        pasted = field.get_attribute("value") or ""
        self.driver.execute_script("arguments[0].remove()", field)
        return pasted

    # -- What the profile tells ------------------------------------------------

    def _wait_until_rules_are_saved(self) -> None:
        self.poll().until(
            lambda _d: self.wait_for_element(self.RULES_SAVED).text.strip() == "Gespeichert.",
            "the rules were not saved",
        )

    def set_own_actions(self, is_on: bool) -> None:
        """Whether own photos and milestones appear at once. Every change is saved by itself."""
        switch = self.wait_for_element(self.OWN_ACTIONS)
        if switch.is_selected() == is_on:
            return
        self.scroll_and_click(switch, locator=self.OWN_ACTIONS)
        self._wait_until_rules_are_saved()

    def answer(self, question: str, mode: str) -> None:
        """Answer one of the three questions with ``none``, ``review`` or ``auto``."""
        locator = (
            By.CSS_SELECTOR,
            f"[data-testid='policy-simple-{question}'] [data-testid='policy-mode-{mode}']",
        )
        self.scroll_and_click(self.wait_for_element_clickable(locator), locator=locator)
        self._wait_until_rules_are_saved()

    def restore_default_rules(self) -> None:
        for locator in (self.MORE_RULES, self.DEFAULT_RULES):
            self.scroll_and_click(self.wait_for_element_clickable(locator), locator=locator)
        self.confirm()
        self._wait_until_rules_are_saved()

    def wait_for_preview_events(self, count: int) -> None:
        if count == 0:
            self.wait_for_element_visible(self.PREVIEW_EVENTS_EMPTY)
            return
        self.poll().until(
            lambda d: len(d.find_elements(*self.PREVIEW_EVENTS)) == count,
            f"the preview does not show {count} events",
        )

    # -- Views, the year in numbers, then and now, a photo for the profile (F-45) --

    def wait_for_extra(self, name: str, text: str) -> str:
        """Until the card ``identity-<name>`` says *text*; everything it says."""
        self.poll().until(
            lambda _d: text in self.part(name).text, f"identity-{name} does not say {text!r}"
        )
        return self.part(name).text

    def show_on_profile(self, name: str) -> None:
        """Turn on "Auf dem Profil zeigen" in the card ``identity-<name>`` and wait until it is stored."""
        locator = (
            By.CSS_SELECTOR,
            f"[data-testid='identity-{name}'] [data-testid='extra-on-profile'] input",
        )
        self.scroll_and_click(self.wait_for_element(locator), locator=locator)
        self.poll().until(
            lambda d: (
                d.find_element(*locator).is_selected() and d.find_element(*locator).is_enabled()
            ),
            f"identity-{name} does not go on the profile",
        )

    def take_photo(self, file_path: str) -> str:
        """What the camera gives after a tap on "Foto zum Profil"; the description the photo will have."""
        self.wait_for_element_clickable(self.PHOTO_BUTTON)
        self.wait_for_element(self.CAMERA).send_keys(file_path)
        self.wait_for_element_visible(self.PHOTO_LOOK)
        return self.wait_for_element_visible(self.PHOTO_TEXT).text

    def show_photo(self, place: str) -> str:
        """Tap "Zeigen" and wait until the page says that the photo is *place*; all it says."""
        self.scroll_and_click(
            self.wait_for_element_clickable(self.PHOTO_SHOW), locator=self.PHOTO_SHOW
        )
        self.wait_for_element_hidden(self.PHOTO_DIALOG, timeout=25)
        self.poll().until(
            lambda _d: (
                self.wait_for_element_visible(self.PHOTO_PLACE).get_attribute("data-place") == place
            ),
            f"the page does not say that the photo is {place!r}",
        )
        return self.wait_for_element_visible(self.PHOTO_PLACE).text
