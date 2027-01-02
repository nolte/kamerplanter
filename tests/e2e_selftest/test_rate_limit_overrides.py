"""Every per-IP rate limit that gates a route is a decision for this harness.

The E2E stack violates the assumption every one of these limits is sized for.
They are keyed on the **client IP**, and in production one address is roughly one
human. Here four xdist workers drive four browsers through a single Selenium
node, so the backend sees the whole suite as one very busy client.

That is not hypothetical. Measured on the 2026-08-15 nightly (`e2e-nightly` run
31859469145, profile `full`): 4 137 calls to `POST /api/v1/auth/refresh`, **289
refused with 429**, against a 60/minute budget whose *median* load was 34/minute.
The refusals came from bursts — four browsers navigating together exhaust a
minute's budget in seconds. A refused refresh drops the browser to logged-out, and
every later `page.open()` times out waiting for a page it never reaches: 119
failures, every one a `TimeoutException`, evenly spread over the four workers
(30/30/30/29), and only in the three profiles that authenticate.

`RATE_LIMIT_AUTH` had already been raised for the login path, for exactly this
reason. The refresh path — the busier of the two, since `AuthProvider` dispatches
one refresh per app bootstrap and an E2E suite bootstraps on every page open — was
missed, and nothing noticed for as long as it stayed just under the budget.

So this file makes the omission impossible rather than unlikely: a new
rate-limited route must be classified once, here, as either raised for the harness
or deliberately left at production level. The list below is the record of those
decisions, not a description of the status quo.
"""

from __future__ import annotations

import pathlib
import re

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_COMPOSE = _ROOT / "docker-compose.e2e.yml"
_API_ROOT = _ROOT / "src" / "backend" / "app" / "api" / "v1"

#: Limits deliberately left at their production value, with the reason.
#:
#: A limit belongs here only when the suite's traffic on that route is genuinely
#: human-scale. "We have not tripped it yet" is not a reason — that was true of
#: the refresh budget until the suite grew past it.
_LEFT_AT_PRODUCTION: dict[str, str] = {
    "rate_limit_identity_slug_suggestions": (
        "REQ-055 F-39: no page asks for proposed addresses; the address dialog of F-43 shows the three that come with "
        "the answer 'taken'. The budget is counted per account, not per address."
    ),
    "rate_limit_identity_changes": (
        "REQ-055 F-40: 120 an hour and account. One run creates or changes a profile about 40 times: two to five calls "
        "for each of twelve profiles in test_req055_plant_profile.py (F-43) and two or three for each of four in "
        "test_req055_public_profile.py (F-42). That leaves room for every case to run again."
    ),
    "rate_limit_display_name_changes": (
        "REQ-055 F-44: ten new display names a day and account; a save with the same name does not count. In one run only "
        "test_update_display_name (test_req023_account_settings.py) saves a new one, once."
    ),
    "rate_limit_identity_slug_taken": (
        "REQ-055 F-39: 30 an hour and account, for the answer 'address taken' and for profiles without a wished "
        "address. In one run of test_req055_plant_profile.py that is four profiles made in the tab and two taken "
        "addresses; every other profile names a fresh address."
    ),
    "rate_limit_profile_report_slug": (
        "REQ-055 F-42: 20 reports a day about one address. TC-055-046 reports a profile of its own once per run."
    ),
    "rate_limit_profile_report_global": (
        "REQ-055 F-42: 200 reports a day in the installation. TC-055-046 sends one per run."
    ),
    "social_public_rate_limit_global": (
        "REQ-055 F-42: 1200 reads of public pages a minute, twice what the harness allows its one sender."
    ),
    "social_public_media_rate_limit_global": (
        "REQ-055 F-44: 6000 pictures a minute, as many as the harness allows its one sender."
    ),
    "rate_limit_calendar_feed": (
        "No E2E test fetches a feed.ics URL (#2226): test_req015_calendar.py only reads the "
        "issued URL text, the browser never requests it. Calendar clients poll a subscription "
        "every 15 minutes or slower, and the per-minute budget is the anonymous-tier bound of "
        "REQ-015 CF-004 on an unauthenticated route; raising it here would test nothing the "
        "suite uses."
    ),
    "rate_limit_calendar_feed_per_token": (
        "The per-token bucket of the same feed.ics route (#2226 review SEC-005); no E2E test "
        "fetches a feed.ics URL, so no request ever reaches it."
    ),
    "rate_limit_device_pairing_redeem": (
        "One redemption per pairing test, a handful per run (#1118). Nowhere near a "
        "per-minute budget, and the limit is a brute-force defence whose behaviour "
        "the pairing tests themselves assert — raising it here would blunt the very "
        "thing they measure."
    ),
    "rate_limit_zone_log_watering": (
        "No E2E test logs a zone watering round yet (POST /irrigation-zones/{key}/log-watering, REQ-053 "
        "WP 7.3); the zone panel that calls it is WP 7.6/7.7. One round per grower and minute at most is "
        "human-scale, so raising it here would test nothing the suite uses."
    ),
    "rate_limit_zone_rain_skipped": (
        "The 'rain - skipped' action of the watering-round dialog (POST /irrigation-zones/{key}/rain-skipped, "
        "REQ-053 WP 9.13) is pressed once per round: TC-053-047 (WP 9.16) presses it once per run. A grower "
        "who skips a round because it rained does that a few times a season, never in a burst, so raising it "
        "here would test nothing the suite uses."
    ),
    "rate_limit_care_events_export": (
        "No E2E test downloads the care-log CSV (grep over tests/e2e finds no call to "
        "GET /care-events?format=csv and no click on the history export button, REQ-053 WP 8.4); the "
        "export is one deliberate click per file, never on a bootstrap or navigation path, and the "
        "JSON list of the same route is not counted against this budget (exempt_when), so the suite's "
        "history reads cannot exhaust it. If a journey ever downloads the file repeatedly, this entry "
        "is wrong and the limit needs raising."
    ),
    "rate_limit_email_change": (
        "A couple of change requests per run; the flow is not on any journey path."
    ),
    "rate_limit_email_change_confirm": ("Same volume as the request half it follows."),
    "rate_limit_invitation_email": (
        "One e-mail invitation per run (TC-024-022 in test_req024_tenant_settings.py), per account; "
        "the budget is per account and minute (#2162 review W-1) and is a mail-relay defence, so "
        "raising it here would test nothing the suite uses."
    ),
    "rate_limit_export_download": (
        "No E2E test downloads an Art. 15 export bundle (grep over tests/e2e finds no "
        "call to the download route, #1666), and a user downloads their own bundle "
        "a handful of times at most. The hourly budget is a scraping defence on a "
        "full personal-data copy; raising it here would test nothing the suite uses."
    ),
    "rate_limit_resend_verification": (
        "No E2E test calls the resend-verification route (grep over tests/e2e finds no "
        "reference, #2037); it is reached only from the login refusal of an unverified "
        "account or its own page, one deliberate request per recovery. The hourly budget "
        "is a mail-flood defence per address and client; raising it here would test "
        "nothing the suite uses."
    ),
    "rate_limit_tenant_import": (
        "One E2E case uploads a tenant archive: TC-023-087 (test_req056_tenant_import_refusal.py, "
        "F-57) sends one request per run, against the seeded platform admin's budget of ten an hour. "
        "The same budget covers the confirmation, the start and the generation of care plans, which "
        "no E2E test calls. An upload is a deliberate action, never on a bootstrap or navigation "
        "path, so the suite's load does not scale with page opens. If further journeys upload an "
        "archive, this entry is wrong and the limit needs raising."
    ),
    "rate_limit_bed_template_import": (
        "One E2E case imports a bed-template file: TC-053-092 (test_req053_wave9_export.py, #2756) "
        "sends exactly three requests per run - the dry run that refuses the taken name, the "
        "recheck with the proposed name and the confirm - against its tenant's budget of ten a "
        "minute, and no other test imports a template. The import is a deliberate file upload from "
        "the template panel, never on a bootstrap or navigation path, so the suite's load does not "
        "scale with page opens. If a second journey imports a template, this entry is wrong and the "
        "limit needs raising."
    ),
    "rate_limit_timeline_backfill": (
        "No E2E test starts a backfill (grep over tests/e2e finds no call to .../timeline/backfill and no "
        "click on 'Früheres nachtragen', F-26). TC-055-006 opens the history tab, which only reads; the run the "
        "first look queues is started by the server and not counted here. Per tenant and hour: a journey that "
        "starts backfills in the shared garden makes this entry wrong."
    ),
    "rate_limit_timeline_backfill_requests": (
        "The per-account bound of the same route, previews included (F-26). A preview follows a deliberate click, "
        "never opening the tab, so page opens of the suite do not reach it. What the tab 'Profil' asks for a plant "
        "without a profile (F-43) counts here too: six times in a run of test_req055_plant_profile.py, 30 a minute."
    ),
    "rate_limit_notification_test": (
        "Reachable only by an explicit click on the notification-settings tab — one "
        "deliberate send per channel a user is configuring. It is not on any bootstrap "
        "or navigation path, which is the property that made the refresh budget fail: "
        "that one fired once per `page.open()` and so scaled with the suite. This one "
        "scales with the number of tests that deliberately test a channel, and the "
        "budget is hourly rather than per-minute, so a burst of four workers cannot "
        "exhaust it the way a per-minute budget is exhausted in seconds. If a journey "
        "ever routes through here, this entry is wrong and the limit needs raising."
    ),
}


def _limits_gating_a_route() -> set[str]:
    """Every ``settings.rate_limit_*`` and ``settings.social_public_*rate_limit*`` a route decorator applies, or a router counts by hand.

    By hand (``limits.parse``, ``_count`` of ``public_plants/limits.py``) counts what a decorator cannot: only one kind
    of answer, or one address for all senders together.

    Read from the routers rather than from ``settings``: a setting nothing
    decorates cannot refuse a request, and listing those would pad the inventory
    with entries no decision is needed about.
    """
    found: set[str] = set()
    for path in _API_ROOT.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(
            r"(?:@limiter\.(?:shared_)?limit|\b_count|\bparse(?:_rate_limit)?)\(\s*settings\.((?:social_public_(?:media_)?)?rate_limit[a-z_]*)",
            text,
        ):
            found.add(match.group(1))
    return found


#: A ``RATE_LIMIT_*`` or ``SOCIAL_PUBLIC_*RATE_LIMIT*`` assignment in the compose file's environment block.
#: Anchored at the start of the line (after indentation) so a commented-out
#: override — the exact thing this guard must not accept as present — does not
#: match.
_OVERRIDE = re.compile(r"^\s*((?:SOCIAL_PUBLIC_(?:MEDIA_)?)?RATE_LIMIT[A-Z_]*)\s*:", re.MULTILINE)


def _harness_overrides() -> set[str]:
    """The ``RATE_LIMIT_*`` env keys the E2E compose sets, as setting names.

    Read as text rather than parsed as YAML on purpose: this file runs inside the
    ``e2e-selftest`` pre-commit hook, whose isolated environment installs only
    Selenium and pytest. That minimal env is deliberate — the hook's own comment
    explains that installing a different Selenium would verify the page-object
    proxy against a version the suite never runs on — so a guard that needed
    PyYAML would either grow that env for one check or, as it did on the first
    attempt, pass locally and fail in CI with ``No module named 'yaml'``.

    Text matching is sufficient here: the question is whether a key is *set*, and
    the pattern rejects a commented-out line, which is the one shape that would
    make a missing override look present.
    """
    return {
        match.group(1).lower() for match in _OVERRIDE.finditer(_COMPOSE.read_text(encoding="utf-8"))
    }


def test_the_scan_finds_something() -> None:
    """Loud when it finds nothing.

    A rename of the decorator or a move of the routers would leave every
    assertion below comparing empty sets — the vacuous-pass shape, in a file
    written to close one.
    """
    assert _limits_gating_a_route(), (
        f"no `@limiter.limit(settings.rate_limit_*)` found under {_API_ROOT}. Either the "
        "routes lost their limits or this check stopped being able to see them."
    )


@pytest.mark.parametrize("limit", sorted(_limits_gating_a_route()))
def test_every_rate_limited_route_is_classified(limit: str) -> None:
    """Raised for the harness, or listed as deliberately left alone."""
    overridden = limit in _harness_overrides()
    excused = limit in _LEFT_AT_PRODUCTION

    assert overridden or excused, (
        f"`settings.{limit}` gates a route but this harness neither raises it nor records "
        f"why it is left at the production value.\n\n"
        f"These budgets are per client IP and assume one address is roughly one human. This "
        f"suite drives four browsers through one Selenium node, so it is one client. If the "
        f"route is busy, add `{limit.upper()}` to the backend environment in "
        f"docker-compose.e2e.yml; if it is not, add it to _LEFT_AT_PRODUCTION with the reason.\n\n"
        f"Leaving it unclassified is how the refresh budget was missed until it produced 119 "
        f"failures in one nightly."
    )


@pytest.mark.parametrize("limit", sorted(_LEFT_AT_PRODUCTION))
def test_an_excused_limit_still_gates_a_route(limit: str) -> None:
    """The excuse list must not outlive its entries.

    A limit whose route was deleted leaves a rationale that reads as a live
    decision and is no longer about anything — and the next reader trusts it.
    """
    assert limit in _limits_gating_a_route(), (
        f"`{limit}` is recorded as deliberately unraised but no longer gates any route. "
        "Remove it from _LEFT_AT_PRODUCTION."
    )


def test_a_limit_is_not_both_raised_and_excused() -> None:
    """Two answers to one question, and only one of them is doing anything."""
    both = sorted(set(_LEFT_AT_PRODUCTION) & _harness_overrides())

    assert both == [], (
        f"{both} are raised in docker-compose.e2e.yml *and* listed as left at production. "
        "The compose value wins, so the rationale is misleading — drop one."
    )
