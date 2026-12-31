# Calendar

The calendar shows all planned and past activities in one central view: tasks, phase transitions, watering forecasts, Integrated Pest Management (IPM) appointments, harvests, and tank maintenance — as a month grid, list, phase timeline, sowing calendar, or season overview. Events can be subscribed to as an iCal feed in external calendar apps.

---

## Prerequisites

- At least one active plant or planting run
- For external calendar integration: a calendar feed must be set up

---

## Opening the Calendar

Click **Calendar** in the navigation — on a phone, in the bar along the bottom edge. The view opens in month view by default.

---

## The Five Views

Switch between five views using the tabs at the top of the calendar:

| Tab | Description |
|-----|-------------|
| **Month View** | Month grid with up to three events per day; additional ones are collapsed into a "+N" indicator |
| **List View** | Tabular list of all filtered events in the current month, sortable |
| **Phase Timeline** | Bar chart of phase transitions per planting run/plant for the current month |
| **Sowing Calendar** | Week-precise outdoor growing calendar spanning the whole year |
| **Season Overview** | A 12-month tile grid showing sowing, harvest, and bloom counts per month |

The chosen view is part of the address (for example `/kalender#list`): a bookmark, a page reload and the way back from an event open the same view again. `/kalender` without a suffix opens the month view. <!-- Issue #3018 -->

!!! note "No week or day view"
    Kamerplanter does not currently offer a dedicated week or day view. For a narrow time range, the list view works best.

---

## Event Categories and Color Coding

Each of the eleven event categories has its own colour for quick visual orientation. Use the filter chips above the calendar to show or hide individual categories:

| Category | Description |
|----------|-------------|
| Training | High-/low-stress training (HST/LST) measures |
| Pruning | Trimming, defoliation |
| Transplanting | Repotting appointments |
| Feeding | Fertilization events |
| IPM / Pest Control | IPM inspections and treatments |
| Harvest | Planned and completed harvests |
| Maintenance | General care tasks |
| Phase Transitions | Planned or completed phase changes |
| Tank Maintenance | Water changes, calibrations |
| Watering Forecast | Precomputed watering dates from active watering schedules |
| Custom | Free/custom events |

<!-- Source: src/frontend/src/pages/kalender/CalendarPage.tsx (ALL_CATEGORIES) -->

---

## Filtering Events

In the month, list, and phase timeline views, two filters are available:

- **Category**: Click a category chip to show or hide it. Multiple categories can be combined.
- **Plant / Run**: The filter tree on the right (from tablet width) lists all planting runs with their plants, each with a checkbox.

For the sowing calendar and season overview, a **site** filter is available instead.

!!! note "No priority or status filters"
    A filter by priority or by status (open/completed/overdue) does not exist in the calendar. You will find these filters in the [Task overview](tasks.md) instead.

---

## Viewing Events

Click a single event in the month view to open a detail popover with title, category, date, and description. For watering forecast events, the popover additionally shows target EC, target pH, and the fertilizers to mix; use **Mark as watered** to confirm the watering directly from the popover.

Click a day with multiple events to see all of that day's events in a day popover — phase transitions are grouped by planting run.

Use **View details** to jump from an event to its associated task or plant.

!!! note "No direct completion or creation in the calendar"
    The calendar itself does not offer a "mark as complete" button for regular tasks (that only applies to watering forecast events), nor a quick-creation dialog for new tasks. Both are done in the [Task overview](tasks.md).

---

## Phase Timeline

The phase timeline shows one row per planting run and standalone plant, with coloured bars per growth phase for the currently displayed month. Bars are rendered differently depending on their status (completed / current / projected). Use the **Filter runs** and **Filter plants** controls to hide individual groups.

Projected bars follow the phase sequence of the species with its own durations, see [Growth Phases](growth-phases.md). They assume that you change every phase on its date.

---

## Sowing Calendar (Outdoor)

For outdoor gardeners, Kamerplanter provides a week-precise sowing calendar spanning the entire calendar year.

### Layout

Each row shows a species with its cultivation bars across 52 weeks:

| Bar | Meaning |
|-----|---------|
| Indoor Sowing | Sowing indoors (before the last frost) |
| Outdoor Planting | Direct sowing or planting out into the bed |
| Growth | Period between sowing/planting out and harvest/bloom, filled automatically from gaps |
| Harvest | Harvest window |
| Flowering | Bloom window (used instead of Harvest for ornamentals) |

Use the category chips (e.g. Vegetable, Herb, Balcony Plant, Bulb / Tuber) to filter the displayed species. Use the star icon to mark favourites — the **Favorites only** option hides the rest. Use the magnifying-glass icon to open the species detail page. A dashed line marks the **Ice Saints** (default: 15 May), and a highlighted stripe marks the current week.

<!-- Source: src/backend/app/domain/engines/sowing_calendar_engine.py -->

!!! tip "Priority rules for date calculation"
    - If explicit **direct-sow months** are set for a species, they take priority over the "days after last frost" calculation.
    - **Frost-sensitive** species go outside on the day after the Ice Saints at the earliest, and not before the last frost. If the species needs a gap after the last frost, it is added. This also applies to fixed direct-sow months, which then only decide the end.
    - If the direct-sow months end before that day, there is no planting-out bar. A note above the calendar names the species concerned.
    - In a **greenhouse, indoors, in a grow tent, and on a windowsill**, frost does not hold back sowing. Without a stored last frost, the calendar uses 1 May there. Species without a frost sensitivity, sowings from July onwards, and sites in the southern hemisphere also follow the stored months alone.
    - The **Sow Now** filter in the species list applies the same rule but does not know your site: it always uses 15 May, not your frost dates.
    - **Growth** bars are automatically inserted into the gap between sowing/planting and harvest/bloom, unless explicit growth months are set.

### Choosing Year and Site

Use the year navigation at the top of the calendar to switch the displayed calendar year; use the site filter to restrict the view to one site.

!!! info "Frost dates of your site"
    You enter the last frost and the Ice Saints [on the site](locations-substrates.md#entering-frost-dates). If a date is missing, the calendar uses 15 May and marks it as **(assumed)**; the hint below takes you to the site. Without a selected site, 15 May applies as well.

---

## Season Overview

The season overview shows a tile grid with all twelve months of the selected year. Each tile shows the number of sowing, harvest, and bloom events from the sowing calendar for that month; the current month is highlighted. Clicking a tile jumps to the month view for that month.

!!! note "Task count not yet populated"
    The tile also shows a "Tasks" field — this is currently always 0, as the underlying per-month task aggregation is not yet wired up.

---

## Exporting the Calendar to External Apps (iCal)

You can subscribe to your Kamerplanter calendar in external calendar apps. This gives you reminders on your phone even when the Kamerplanter app is not open.

!!! note "Read-only — no two-way sync"
    The iCal feed is read-only. Changes made in Google Calendar or Apple Calendar are not synced back to Kamerplanter. New tasks are always created in Kamerplanter.

### Step 1: Create a Calendar Feed

1. Open the **iCal Feeds** section at the bottom of the calendar.
2. Click **Create Feed**.
3. Give the feed a name (e.g. "My Main Calendar"). The feed adopts your currently enabled category filters at the time of creation.

### Step 2: Save the Subscription URL

After saving, Kamerplanter shows you the feed's subscription URL in a dialog of its own. Click **Copy URL** and add it to your calendar app right away (step 3). If your browser does not allow copying, Kamerplanter tells you so — then select the URL in the field and copy it yourself. A click beside the dialog does not close it; only **Close** (or the Escape key) discards the URL.

!!! warning "You see the URL only once"
    The subscription URL contains a secret token. Kamerplanter stores only an irreversible fingerprint (hash) of it — so nobody who reads the database or a backup can fetch your feeds. That is why Kamerplanter cannot show you the URL again once you close the dialog. If you lost it, regenerate the token (see below): you then get a new URL.

### Step 3: Subscribe in the External Calendar

=== "Google Calendar"

    1. Open Google Calendar on a desktop browser.
    2. Under "Other calendars" on the left, click the plus icon.
    3. Select **From URL**.
    4. Paste the subscription URL.
    5. Click **Add Calendar**.

=== "Apple Calendar (macOS)"

    1. Open Apple Calendar.
    2. Click **File → New Calendar Subscription**.
    3. Paste the subscription URL.
    4. Click **Subscribe**.

=== "Thunderbird (Lightning)"

    1. Open Thunderbird.
    2. In the Calendar tab click **New Calendar**.
    3. Select **On the Network**.
    4. Select **iCalendar (ICS)** and paste the URL.
    5. Click **Next** and enter a name.

=== "Android (Standard Calendar)"

    1. Install an app such as **ICSx5** from the Play Store.
    2. Add the subscription URL as a new subscription.

### Regenerating the Feed Token

Every feed has a secret token embedded in its URL. Use **Regenerate Token** (the arrow icon next to the feed) to generate a new token and, with it, a new subscription URL. Kamerplanter asks first and then shows you the new URL — as on creation — exactly once.

This is also the way to go if you lost a feed's URL: the feed list no longer shows a URL, because Kamerplanter does not store it.

The feed list shows only your own feeds, and only those can you open, change or regenerate — another member's feed can be touched by nobody but that member and the garden's lead. As the lead you see every feed of the garden through the technical API (`GET …/calendar/feeds?scope=all`); the UI does not offer this overall list yet.

A feed reads the garden with its member's rights. When the member leaves the garden or is removed, Kamerplanter deletes their feeds in that garden, and the subscription URLs stop working at once. The same holds while their account or the garden is deactivated.

!!! warning "The old link stops working immediately"
    As soon as you regenerate the token, the previous subscription URL no longer works — the external app shows an error instead of new events. Update the URL in every app where you subscribed to the feed. Use this if you lost or accidentally shared a feed link. You don't need to end a former member's access yourself — their feeds end with their membership.

### Deleting a Feed

Feeds can be deleted at any time under **iCal Feeds**. When deleted, the feed link becomes invalid — it must be removed from the external app as well.

!!! warning "Note for operators: the subscription URL can end up in ingress logs"
    Kamerplanter writes the subscription URL's token into none of its own log lines. An ingress or reverse proxy in front of it (e.g. Traefik) logs the full URL including `?token=…`, though, when its access log is on. Whoever can read those logs can fetch the feeds with them. Turn the access log off for the path `/api/v1/calendar/feeds/`, mask the query string, or treat the logs like credentials. Kamerplanter builds the subscription URL from `APP_BASE_URL` — set it to the public `https://` address in production.

!!! info "Expiry only via the API"
    Kamerplanter internally supports an optional expiry date for feeds — once expired, the feed endpoint returns an error (HTTP 410 "Gone") instead of events. An expiry date cannot currently be set through the UI, only via the technical API.

---

## Frequently Asked Questions

??? question "Why do I see a task in the calendar that I already ticked off?"
    Completed tasks continue to appear in the calendar. Hide them using the status filter in the [Task overview](tasks.md).

??? question "Can I add recurring events?"
    Yes — directly when creating a task, via the **Recurrence** field (daily/weekly/biweekly/monthly), visible from the "Intermediate" experience level onward. In addition, active care profiles automatically generate recurring watering and fertilizing reminders. Both sources appear in the calendar. More: [Tasks](tasks.md).

??? question "How often does the iCal feed update?"
    The iCal feed is generated in real time on every request from the external app. The refresh frequency depends on the external calendar app — Google Calendar refreshes approximately every 24 hours, Apple Calendar every 12 hours.

??? question "Can I split the calendar across multiple people in the garden?"
    Yes. You can create multiple feeds with different category filters and share the respective URL with different people.

---

## See Also

- [Tasks](tasks.md)
- [Care Reminders](care-reminders.md)
- [Dashboard](dashboard.md)
- [Planting Runs](planting-runs.md)
