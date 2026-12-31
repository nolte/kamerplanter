"""Shared helpers for the self-provisioning core-lifecycle journeys (issue #589).

The core-lifecycle journeys (TC-001-079..081, TC-003-046..048, TC-004-089..091,
TC-006-076..077, TC-022-087..088) must never skip at runtime for lack of seed
data — every journey provisions its own preconditions through the real UI.

These helpers centralise the "create a plant instance via the
PlantInstanceCreateDialog" step so each journey can arrange a fresh plant and
then act/assert on it. Creation goes through the actual create dialog (not the
backend API) so the arrange step itself exercises the production UI, matching
the browser-user perspective mandated by NFR-008a.

Beyond provisioning, the module also owns the small pieces of *result
normalisation* and *domain vocabulary* that more than one journey needs (date
parsing, the German watering i18n labels). Those are deliberately not page
objects: they touch no driver, no selector and no wait — they only turn a
rendered string into a comparable value, or name a domain option a page object
resolves for itself.
"""

from __future__ import annotations

import json as _json
import time
import urllib.error as _urlerror
import urllib.request as _urlrequest
from datetime import date, timedelta
from urllib.parse import urlsplit

from selenium.common.exceptions import (
    ElementClickInterceptedException,
    ElementNotInteractableException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)

from .pages.base_page import DE_DATE_RE
from .pages.pflege_dashboard_page import PflegeDashboardPage
from .pages.plant_instance_detail_page import PlantInstanceDetailPage
from .pages.plant_instance_list_page import PlantInstanceListPage
from .pages.task_queue_page import TaskQueuePage

# ── Watering domain vocabulary (REQ-004) ─────────────────────────────────────
# German i18n labels (``enums.applicationMethod.drench``,
# ``enums.waterSource.tap``) shared by every watering journey. They are domain
# vocabulary, not selectors — a page object resolves them against the rendered
# options — which is why they live here rather than in any single test module.
DRENCH_OPTION_LABEL = "Gießen"  # dialog option prefix (full: "Gießen (Gießkanne/manuell)")
DRENCH_METHOD_LABEL = "Gießen (Gießkanne/manuell)"  # rendered table cell text
TAP_LABEL = "Leitungswasser"

# Symbolic day tokens a scenario may use instead of a literal date, expressed as
# an offset in days from the browser's own "today".
_DAY_TOKEN_OFFSETS = {"today": 0, "yesterday": -1, "tomorrow": 1}


def parse_de_date(text: str | None) -> tuple[int, int, int] | None:
    """Normalise a German ``d.m.Y`` date out of *text* into ``(day, month, year)``.

    Two different frontend formatters render these cells (``formatDateTime``
    emits '2-digit' parts, ``toLocaleString()`` emits numeric ones), so the
    comparison has to happen on parsed values rather than on the raw strings.
    Returns ``None`` when *text* holds no German date at all.

    This is result normalisation, not user-interface plumbing, which is why it
    belongs to the shared journey support rather than to a page object. The
    pattern itself is :data:`pages.base_page.DE_DATE_RE`, the same one
    ``BasePage.get_browser_today`` uses, so the parse and the reference value can
    never diverge.
    """
    match = DE_DATE_RE.search(text or "")
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def resolve_day_token(token: str, today: tuple[int, int, int]) -> tuple[int, int, int]:
    """Resolve a scenario's day *token* against the browser's *today*.

    Accepts the symbolic tokens ``today``/``yesterday``/``tomorrow`` and a
    literal German ``d.m.Y`` date. Keeping the vocabulary this small is
    deliberate: it is what a declarative scenario needs to state *which* day it
    expects without hard-coding one, and nothing more.

    Args:
        token: The day as written in the scenario, e.g. ``"today"``.
        today: The browser's current ``(day, month, year)``, from
            ``BasePage.get_browser_today``.

    Returns:
        The resolved ``(day, month, year)``.

    Raises:
        ValueError: If *token* is neither a known symbolic token nor a German
            ``d.m.Y`` date — a silent fallback would turn a scenario typo into a
            passing test.
    """
    key = token.strip().lower()
    offset = _DAY_TOKEN_OFFSETS.get(key)
    if offset is not None:
        anchor = date(today[2], today[1], today[0]) + timedelta(days=offset)
        return anchor.day, anchor.month, anchor.year
    literal = parse_de_date(token)
    if literal is None:
        raise ValueError(
            f"Unknown day token {token!r}: expected one of "
            f"{sorted(_DAY_TOKEN_OFFSETS)} or a German d.m.Y date"
        )
    return literal


def unique_suffix() -> str:
    """Return a short, run-unique numeric suffix.

    Uses millisecond wall-clock time so repeated runs against the same
    persistent tenant never collide on instance ids (the seed DB survives
    between sessions — idempotency requirement).
    """
    return f"{int(time.time() * 1000) % 1_000_000:06d}"


def provision_plant(
    list_page: PlantInstanceListPage,
    *,
    id_prefix: str,
    plant_name: str | None = None,
    phase_index: int | None = None,
    species_query: str = "a",
) -> tuple[str, str]:
    """Create a plant instance through the create dialog and return ``(key, instance_id)``.

    Selects the first species matching *species_query* from the autocomplete,
    optionally sets a display name and a start phase (``phase_index`` into the
    current-phase select — e.g. ``-2`` for a late 'Ist-Stand' start), assigns a
    unique instance id derived from *id_prefix*, submits, then locates the new
    row by searching for the unique instance id and navigates to its detail
    page. The browser is left on the plant detail page.

    Raising (never skipping) on failure is deliberate: the journey's whole point
    is that the core path always runs.
    """
    instance_id = f"{id_prefix}-{unique_suffix()}"

    list_page.open()
    list_page.click_create()
    list_page.select_species(species_query)
    if plant_name is not None:
        list_page.fill_plant_name(plant_name)
    if phase_index is not None:
        list_page.select_current_phase_by_index(phase_index)
    list_page.set_instance_id(instance_id)
    list_page.submit_create_form()
    # The create dialog's own disappearance, not the weak skeleton wait: the MUI
    # Dialog fades out over ~200 ms while `onCreated` refetches the list, and its
    # backdrop still covers the search box underneath. Typing into it there
    # raised `ElementNotInteractableException` on the `full` profile of run
    # 31113673507 (#835).
    list_page.wait_for_create_dialog_closed()

    # Locate exactly this plant by its unique instance id. Both waits below are
    # load-bearing and neither may be replaced by `wait_for_loading_complete()`,
    # which stood here and proved nothing: the filter is client-side, so no
    # skeleton ever mounts and the wait returned while the table still showed
    # the previous, unfiltered rows. `get_row_count()` then counted *those*, and
    # `click_row(0)` captured the globally-first plant — a stranger's record.
    # That single gap produced 19 of the 34 `--profile light` failures of run
    # 31113673507; the driver-level implicit wait had been hiding it by delaying
    # every lookup long enough for the 300 ms debounce to land first (#835).
    list_page.search(instance_id)
    list_page.wait_for_search_applied(instance_id, what="plant instance list")
    list_page.wait_for_row_identity(
        0,
        PlantInstanceListPage.INSTANCE_ID_COLUMN_ID,
        instance_id,
        rows_locator=PlantInstanceListPage.TABLE_ROWS,
        what=f"self-provisioned plant instance '{instance_id}'",
    )

    # Await a URL that is *different* from the one being left, not merely one
    # matching the detail route. `wait_for_url_contains` would be satisfied at
    # once whenever a previous test left the browser on some plant's detail page,
    # and the key read back would be that plant's — silently provisioning one
    # plant and returning another's identity (#835).
    before = list_page.driver.current_url
    list_page.click_row(0)
    url = list_page.wait_for_url_change(before, "/pflanzen/plant-instances/")
    # Path only. The list's search term survives the navigation as `?q=…`, so
    # splitting the raw URL yielded keys like `53490?q=JOURNEY-004X-936182`,
    # which the backend then 404'd on. Before #835 this was invisible: the
    # post-condition returned the URL being *left*, which carried no query.
    key = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]

    # Confirm the page we landed on is the plant we just created, before any
    # journey builds 60 lines of assertions on `key`. Every wrong-plant failure
    # #835 uncovered surfaced far downstream — as a chip pointing at a stranger,
    # or a 404 on a care profile — where the real cause was unrecognisable. This
    # is the cheap place to notice, and it fails loudly.
    #
    # Read out of the *destination page's own card*, not out of `page_shows_text`
    # (whole-body scan), which is a check the page being **left** can satisfy:
    # React Router updates `location` before it commits the new route, so for a
    # few frames the URL is the detail one while the DOM is still the filtered
    # list — which contains the instance id by construction. That is how
    # TC-004-092 passed this guard on run 31113673507 and then asserted a chip
    # href against a foreign key (found 249415, expected 103741). Same guard,
    # same loud failure, now keyed on a signal only the destination can produce.
    detail = PlantInstanceDetailPage(list_page.driver, list_page.base_url)
    detail.wait_for_content(PlantInstanceDetailPage.PAGE, f"plant instance detail for key {key!r}")
    shown = detail.get_plant_info_card().text
    if instance_id not in shown:
        raise AssertionError(
            f"Self-provisioning landed on {url!r} (key={key!r}), whose plant-info "
            f"card reads {shown!r} and does not show '{instance_id}'. The row "
            f"click opened a different plant — do not trust this key."
        )
    return key, instance_id


def create_care_task(
    task_queue: TaskQueuePage,
    instance_id: str,
    task_name: str,
    *,
    category: str = "care_reminder",
    priority: str = "high",
) -> str:
    """Create a care task for plant *instance_id* via the queue dialog and return its key.

    Drives the real TaskCreateDialog (category ``care_reminder``, due today,
    high priority, plant selected by its unique instance id), submits, then
    locates the new card in the queue by its unique *task_name*.

    Raising (never skipping) on a missing card is deliberate: a self-provisioning
    test must always establish its own precondition.

    .. warning::

       The ``due today`` + ``priority="high"`` combination is **load-bearing for
       another test's stability**, not cosmetic. A due-today task lands in the
       queue's ``today`` urgency group, which renders at (or very near) the head
       of the shared ``mein-garten`` queue. Any test that grabs "the first task"
       and then *mutates* it therefore mutates whatever task this helper created
       last. That was the cause of the cross-test interference tracked in
       **issue #791**: ``test_req006_task_queue.py::TestTaskQueueQuickActions``
       started, completed and skipped ``get_task_keys()[0]``, so TC-REQ-022-038
       found its own task already ``in_progress``. Those three tests now
       self-provision, but the coupling itself still exists for any future
       queue-head mutator, and changing these defaults, the due date, or the
       queue's ordering shifts it: re-check #791 and the queue-head consumers
       (``get_task_keys()``, ``get_first_task_card()``) before you do.
    """
    # Fill (but do not yet submit) the create dialog. Under heavy parallel load
    # (xdist) the queue behind the dialog can render slowly enough to delay a
    # dialog field beyond its wait, or intercept a click; retry the whole
    # dialog several times before giving up. Each attempt re-navigates
    # (task_queue.open), which dismisses any half-open dialog from a previous
    # failed attempt.
    #
    # Submitting is deliberately *not* inside this retry (issue #1728): once
    # the submit click has been dispatched, the backend may already be
    # processing (or have processed) a create, and retrying the whole dialog
    # again would resubmit and risk a duplicate task. The retry below only
    # ever covers arrange steps that ran before any submit was clicked.
    last_exc: Exception | None = None
    for _attempt in range(4):
        try:
            task_queue.open()
            task_queue.click_create_task()
            # Confirm the dialog is actually interactive (its first field is
            # present) before driving the remaining fields — the MUI Dialog can
            # be in the DOM/visible while its form is still mounting under load.
            task_queue.wait_for_element_visible(task_queue.FORM_NAME)
            task_queue.fill_task_name(task_name)
            task_queue.select_task_category(category)
            task_queue.set_due_date_today()
            task_queue.select_task_priority(priority)
            if not task_queue.select_task_plant_by_text(instance_id):
                raise AssertionError(
                    f"Self-provisioning failed: plant '{instance_id}' offered no "
                    f"option in the task-create plant autocomplete"
                )
            break
        except (
            TimeoutException,
            ElementClickInterceptedException,
            ElementNotInteractableException,
            StaleElementReferenceException,
        ) as exc:
            last_exc = exc
            time.sleep(1.5)
    else:
        raise AssertionError(
            f"Self-provisioning failed: could not drive the task-create dialog "
            f"for '{task_name}' after 4 attempts (before submit): {last_exc}"
        )

    # Submit exactly once and confirm it, never retry it. The dialog's only
    # real success signal is that it closes: ``TaskCreateDialog.onSubmit``
    # keeps it mounted and open while ``taskApi.createTask`` is in flight and
    # closes it (via ``onCreated``) only after a 2xx. The previous version
    # used ``wait_for_loading_complete()`` here, which waits for a
    # ``loading-skeleton`` the dialog never renders and so returns at once —
    # the lookup loop below then called ``task_queue.open()``, a navigation
    # that aborted the still-in-flight ``POST /tasks`` (nginx 499), leaving
    # whether the backend persisted the task to chance (#1728). A timeout here
    # is therefore a hard failure, not a retry: resubmitting an unconfirmed
    # create risks a duplicate task.
    task_queue.submit_task_form()
    try:
        task_queue.wait_for_create_dialog_closed(timeout=15)
    except TimeoutException as exc:
        diagnostic = task_queue.get_create_dialog_diagnostic_text()
        detail = (
            f" Dialog/snackbar text: {diagnostic!r}."
            if diagnostic
            else " No error text was visible."
        )
        raise AssertionError(
            f"Self-provisioning failed: care task '{task_name}' create was not "
            f"confirmed -- the task-create dialog stayed open for 15s after "
            f"submit instead of closing (which only happens once the create "
            f"POST resolves 2xx).{detail}"
        ) from exc

    # The queue refetches after the mutation; poll a few reloads so a slow
    # refetch does not read the list before the new card is materialised.
    #
    # **Scoped to the plant before scanning.** The docstring above explains that
    # a due-today/high task lands at or near the head of the queue — which is why
    # the scan used to find it. That head is shared: light mode runs all four
    # xdist workers against one tenant, and every worker's self-provisioned
    # due-today task competes for the same first screenful. As a run fills the
    # queue up, "near the head" stops being near enough, and the lookup fails
    # while the task exists — which is how the 2026-08-16 matrix failed here
    # ("did not appear in the queue after creation").
    #
    # ``filter_by_plant`` is the existing answer, and its own docstring states
    # the property: it "makes card lookups robust regardless of how many
    # unrelated tasks exist in the tenant". The instance id is unique per
    # provisioned plant, so the filtered queue holds only this test's cards.
    deadline = time.time() + 15.0
    # `filter_by_plant` returns whether it actually selected an option, and that
    # return value decides what a failure here means — so it is recorded rather
    # than discarded. Without it the message below claimed the queue had been
    # "filtered to plant X" whether or not the filter ever took, which sends the
    # reader after a create that in fact succeeded: an unfiltered scan reads the
    # head of a queue four xdist workers share, and misses a task that exists.
    # The two cases need different fixes, so the message has to tell them apart.
    filter_took = False
    while time.time() < deadline:
        task_queue.open()
        # Falling back to the unfiltered scan rather than failing: the plant may
        # not be in the filter's autocomplete yet on the first pass, and an
        # unfiltered look is what this did before — never worse than the old
        # behaviour, only better once the filter takes.
        filter_took |= task_queue.filter_by_plant(instance_id)
        key = task_queue.find_task_key_by_name(task_name)
        if key is not None:
            return key
        time.sleep(1.0)
    # What this message may claim is bounded by what the loop above measured
    # (#1485). The previous wording concluded from ``filter_took`` alone that the
    # create step was at fault — an inference, and an unsound one: the
    # plant filter was a client-side narrowing of a response the server caps at
    # 200 rows (#1484), so a taken filter did not mean the plant's cards had ever
    # been in the payload. The scope is a server-side query parameter now, but
    # the message still states only what it read: whether the filter took, and
    # what a read taken at this moment sees. Naming the place to look is the
    # reader's job, and it needs these numbers to do it.
    try:
        # Taken *here*, after the deadline — not carried out of the loop. It is a
        # fresh navigation-free read, and ``get_task_keys`` waits for the queue's
        # content itself, so what it returns describes the queue at diagnosis
        # time and not the state of the pass that last failed to find the card.
        # Saying which read this is matters: the two differ exactly when the card
        # arrives late, which is the case the reader is here to judge.
        seen_keys = task_queue.get_task_keys()
        shown = seen_keys[:10]
        more = "" if len(seen_keys) <= len(shown) else f" (first {len(shown)} of {len(seen_keys)})"
        observed = (
            f"a read taken after the deadline saw {len(seen_keys)} task card(s), keys {shown}{more}"
        )
    except WebDriverException as exc:
        observed = f"the cards could not be read after the deadline ({type(exc).__name__})"
    scope = (
        f"the queue was scoped to plant '{instance_id}' server-side on at least one pass"
        if filter_took
        else "the plant filter never took (its autocomplete offered no option for "
        "this instance id), so every scan read the unscoped queue, which the "
        "server answers with at most 200 rows"
    )
    raise AssertionError(
        f"Self-provisioning failed: care task '{task_name}' did not appear in the "
        f"queue within 15s after creation, for plant '{instance_id}'. "
        f"{scope}; {observed}."
    )


def _api_request(
    url: str,
    method: str,
    token: str | None = None,
    data: dict | None = None,
    *,
    timeout: float = 15,
) -> tuple[int, dict]:
    """Minimal JSON HTTP helper mirroring conftest's ``_api_helpers`` (optional Bearer).

    Kept self-contained (no conftest import) so the journey helpers stay a leaf
    module; the shape matches the seed fixture's urllib usage. *timeout* is the
    socket timeout in seconds; an arrangement that sends a large body (the plan
    import of WP 9.6) or lets the server work through a whole tenant raises it.
    """
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = _json.dumps(data).encode() if data is not None else None
    req = _urlrequest.Request(url, data=body, headers=headers, method=method)
    try:
        with _urlrequest.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, (_json.loads(raw) if raw else {})
    except _urlerror.HTTPError as exc:
        try:
            return exc.code, _json.loads(exc.read())
        except Exception:
            return exc.code, {}


def provision_watering_care_task(base_url: str, seed: dict, plant_key: str) -> None:
    """Self-provision the TC-004-092 precondition on the backend for *plant_key*.

    Ensures the plant has a **persisted care profile with**
    ``auto_create_watering_task`` **and exactly one pending** ``— watering``
    **task** in its task history — the mandatory precondition for the
    WateringLog→task coupling (``advance_watering_task_after_log``) to complete
    the open watering task and schedule the follow-up. Without an open task that
    coupling is a no-op and the watering only shows in the two log views (the
    Guard called out in the spec).

    Three steps, each idempotent:

    1. ``GET /care-reminders/plants/{key}/profile`` — a **read**. It used to be a
       get-or-*create* that persisted the default profile, and this docstring said
       so; #1422 took the write out (a read that writes was the defect, and the
       tenant dashboard was doing it for every plant of the tenant). Kept because a
       non-200 here still says the plant or the route is wrong, before the write
       step muddies the message.
    2. ``PATCH …/profile`` — sets ``auto_create_watering_task`` explicitly **and,
       since #1422, is the step that actually persists the profile**
       (``update_profile`` is a write path, so it passes ``may_create=True``). Its
       status is therefore checked: an unchecked failure here left the generator
       with no profile and surfaced two steps later as a card that never appears.
    3. ``POST /t/{slug}/tasks/generate-care-reminders`` — materialise exactly one
       pending ``— watering`` task for the plant (runs the daily producer eagerly
       in-process).

    Raising (never skipping) on failure is deliberate: the test's whole point is
    that the cross-view path always runs (NFR-008a self-provisioning).

    Every failure message carries the **response body**. ``_api_request`` already
    parses it; the messages used to drop it, so the 2026-09-12/14 nightlies
    reported bare ``status=500`` and the cause could only be recovered by
    downloading the run's backend log. The body carries the ``error_id`` that
    indexes straight into that log.
    """
    # Fresh token: the session-seed JWT expires after 15 min — long before a
    # late-scheduled test runs (led to 401 self-provisioning failures here).
    from .conftest import _fresh_access_token

    token = _fresh_access_token(seed, base_url)
    slug = seed.get("tenant_slug", "mein-garten")
    api = base_url.rstrip("/") + "/api/v1"

    status, body = _api_request(f"{api}/care-reminders/plants/{plant_key}/profile", "GET", token)
    if status not in (200, 201):
        raise AssertionError(
            f"Self-provisioning failed: could not read the care profile of "
            f"'{plant_key}' (status={status}), body={body!r}"
        )

    patch_status, patch_body = _api_request(
        f"{api}/care-reminders/plants/{plant_key}/profile",
        "PATCH",
        token,
        {"auto_create_watering_task": True},
    )
    if patch_status not in (200, 201):
        raise AssertionError(
            f"Self-provisioning failed: could not persist the care profile of "
            f"'{plant_key}' (status={patch_status}), body={patch_body!r}"
        )

    # The run covers every plant of the tenant, and late in a run all four workers' plants are due at once:
    # 393 reminders took 8 s on one runner and 18 s on a busy one. 60 s is where nginx gives up.
    gen_status, gen_body = _api_request(
        f"{api}/t/{slug}/tasks/generate-care-reminders", "POST", token, {}, timeout=60
    )
    if gen_status not in (200, 201):
        raise AssertionError(
            f"Self-provisioning failed: generate-care-reminders returned "
            f"status={gen_status} for tenant '{slug}', body={gen_body!r}"
        )


def provision_plant_with_live_watering_card(
    plant_creator: PlantInstanceListPage,
    pflege: PflegeDashboardPage,
    *,
    id_prefix: str,
    attempts: int = 3,
) -> tuple[str, str]:
    """Create a plant that currently shows a **live** watering card; return ``(key, id)``.

    The card, not a task: every caller goes on to click ``care-confirm-…`` or
    ``care-edit-profile-…``, and those affordances exist only on the care form of
    the merged queue. So this cannot be relaxed into "reminder in any form".

    A single create-then-wait is not enough, and the reason is a race that was
    measured rather than guessed (light profile, e2e-nightly 31921610750 and
    31914595277). Every link is verifiable in the source:

    1. Opening ``/pflege`` calls ``get_care_dashboard``, which calls
       ``get_or_create_profile`` per rendered plant — and that **persists** a
       default profile with ``auto_create_watering_task`` on and watering due
       today (``care_reminder_service.py``).
    2. ``POST /t/{slug}/tasks/generate-care-reminders`` then runs
       ``generate_due_care_reminders.apply()`` with no tenant argument, over
       ``get_all_profiles()`` — every profile in the installation
       (``tasks/tenant_router.py``, ``tasks/care_tasks.py``).
    3. So any worker running that setup step materialises a pending
       ``care_reminder`` task for *this* plant too.
    4. ``TaskQueuePage.tsx`` then skips the live card for a plant+type that has a
       pending care task, to avoid showing the same reminder twice.

    The card is not late, in other words — it has been converted. Waiting longer
    cannot help, which is why the budget is spent on a **fresh plant** instead of
    a longer timeout. That also keeps the retry honest: each round provisions a
    new plant with a new profile, so the sample is genuinely decorrelated from
    the interfering event rather than re-observing the same lost race.

    Light mode is where this bites, because all xdist workers share one tenant
    there; scoping the endpoint to its tenant would not change that.
    """
    last_key = ""
    for _attempt in range(attempts):
        last_key, instance_id = provision_plant(plant_creator, id_prefix=id_prefix)
        if wait_for_watering_card(pflege, last_key):
            return last_key, instance_id

    raise AssertionError(
        f"Self-provisioning failed: no live watering care card appeared for any of "
        f"{attempts} freshly created plants (last key '{last_key}'). Either the care "
        f"dashboard stopped auto-generating a due watering entry, or a concurrent "
        f"`generate-care-reminders` converted the card into a task on every attempt."
    )


def wait_for_watering_card(
    pflege: PflegeDashboardPage,
    plant_key: str,
    timeout: float = 15.0,
) -> bool:
    """Wait for the plant's live watering care card to render on ``/pflege``.

    A freshly provisioned plant gets an auto care profile whose watering entry
    is due today, so the merged care dashboard renders the
    ``care-card-care-{plant_key}-watering`` card on its own — no explicit
    "Generate reminders" click (which would materialise a task and deduplicate
    the live card away). Returns True once the card appears within *timeout*.

    One navigation and one continuous poll, replacing a loop that re-navigated
    and then sampled a raw reader on every attempt. That loop looked robust and
    was inert: every sample landed in the same just-navigated, not-yet-rendered
    window, so all fifteen of them observed the same nothing. A caller-side
    retry buys nothing when each attempt re-creates the condition it is retrying
    against — the sample has to be decorrelated from the navigation, which is
    what a poll does and a sample loop does not (#835).
    """
    pflege.open()
    return pflege.wait_for_care_card(plant_key, "watering", timeout=int(timeout))
