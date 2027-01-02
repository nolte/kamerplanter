"""Shared full-mode auth-session helpers.

``driver.delete_all_cookies()`` only clears cookies visible on the *current
page's* path. The HttpOnly refresh cookie is scoped to ``path=/api/v1/auth``
(see ``conftest.ensure_authenticated``) and therefore survives, letting
``AuthProvider`` silently resurrect the session mid-test: auth pages redirect
to the dashboard while the test is still filling the form, and expected error
alerts never render. Clearing via CDP removes every cookie regardless of
path/domain. localStorage is deliberately left untouched — it carries the
language and module-visibility seeds set by the browser fixture.
"""

from __future__ import annotations

import time
import uuid

from selenium.webdriver.remote.webdriver import WebDriver

from ._journey_helpers import _api_request
from ._offline_helpers import cdp
from .pages.offline_page import AccountMenu


def clear_auth_session(driver: WebDriver) -> None:
    """Remove ALL browser cookies (path-independent), killing the session."""
    try:
        driver.execute_cdp_cmd("Network.clearBrowserCookies", {})
    except Exception:
        # Non-chromium fallback: best effort for the current page's path.
        driver.delete_all_cookies()


def ensure_logged_out(driver: WebDriver, base_url: str) -> None:
    """Durably clear auth state and land on the login page."""
    clear_auth_session(driver)
    driver.get(f"{base_url}/login")


def own_account(browser: WebDriver, base_url: str, purpose: str) -> dict:
    """A freshly registered account, signed in in *browser*; a seed dict for the API helpers (full mode).

    For every case that changes the account itself (its name, its password, its sessions): all parallel workers
    share the demo account, so a change of it reaches their tests too.
    """
    from .conftest import _browser_login

    email = f"e2e-{purpose}-{uuid.uuid4().hex[:10]}@example.com"
    password = "E2eOwnAccount-12345!"
    root = base_url.rstrip("/")
    status, body = _api_request(
        f"{root}/api/v1/auth/register",
        "POST",
        None,
        {"email": email, "password": password, "display_name": f"E2E {purpose}"},
    )
    assert status == 201, f"Self-provisioning failed: register answered {status}: {body!r}"
    status, login = _api_request(
        f"{root}/api/v1/auth/login", "POST", None, {"email": email, "password": password}
    )
    assert status == 200 and login.get("access_token"), f"login answered {status}: {login!r}"
    token = login["access_token"]
    status, tenants = _api_request(f"{root}/api/v1/tenants", "GET", token)
    assert status == 200 and isinstance(tenants, list) and tenants, f"tenants: {status} {tenants!r}"
    slug = tenants[0]["slug"]
    status, body = _api_request(f"{root}/api/v1/t/{slug}/onboarding/skip", "POST", token, {})
    assert status in (200, 204), (
        f"Self-provisioning failed: onboarding/skip answered {status}: {body!r}"
    )
    # Every cookie, whatever its path: the demo session's refresh cookie is scoped to /api/v1/auth, which
    # WebDriver's delete_all_cookies does not reach from another page - and ``execute_cdp_cmd`` does not exist on
    # the Grid's Remote driver. Left behind, the app would refresh into the demo session and the case would change
    # the account every parallel worker provisions with.
    cdp(browser, "Network.clearBrowserCookies")
    _browser_login(browser, base_url, email, password)
    signed_in = AccountMenu(browser, base_url).signed_in_email()
    assert signed_in == email, f"the browser should be signed in as {email!r}, it is {signed_in!r}"
    return {
        "access_token": token,
        "tenant_slug": slug,
        "email": email,
        "password": password,
        "_fresh_token": (token, time.time()),
    }
