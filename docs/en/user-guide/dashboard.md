# Dashboard

!!! info "Partially implemented"
    The **care dashboard** (pending tasks, tank status) and **widget personalization** (choosing, arranging, and resizing widgets) are implemented. **Advanced analytics** (yield trends, sensor heatmaps, time-series charts) are planned but not yet built. <!-- REQ-009 -->

The dashboard is the home screen of Kamerplanter. It gives you a quick overview of your plants, upcoming tasks, active warnings, and key metrics — all at a glance without having to navigate through individual sections. You can fully [build your own selection of widgets](dashboard-personalization.md).

---

## Prerequisites

- At least one plant or an active planting run

---

## Opening the Dashboard

The dashboard opens automatically after logging in. You can reach it at any time via the Kamerplanter logo or the **Dashboard** navigation entry.

---

## Using Panels as Navigation Shortcuts {#using-panels-as-navigation-shortcuts}

Most panels are more than a read-only overview: click or tap a panel outside of [edit mode](dashboard-personalization.md) to jump straight to the matching detail or list view. A small arrow (chevron) on the right edge shows you which panels are navigable.

<!-- Quelle: src/frontend/src/config/dashboardWidgetCatalog.ts (field navigateTo) -->

| Panel | Takes you to |
|-------|----------------|
| Tasks today · Care reminders | [Tasks](tasks.md) |
| Plant overview · Plant tiles | [Plant Management](plant-management.md) |
| Tank status | [Tank Management](tanks.md) |
| Winter protection | [Overwintering](overwintering.md) |
| Plant-protection alerts | [Pest Management](pest-management.md) |
| Harvest forecast | [Harvest Management](harvest.md) |
| Next events | [Calendar](calendar.md) |
| Phase timeline | [Phase Control](growth-phases.md) |
| Setup progress | [Onboarding Wizard](onboarding.md) |

Two panels are a deliberate exception: **Quick actions** is itself already a tile overview with its own destinations, and **Weather forecast** remains a pure information display without its own destination.

!!! tip "Disabled in edit mode"
    While you're adjusting your dashboard in [edit mode](dashboard-personalization.md), all panels and their individual entries are temporarily not clickable — so you can move, resize, and configure them undisturbed.

A panel only links you to places you're actually allowed to navigate to: if the [module](module-visibility.md) belonging to a panel is hidden, the associated widget doesn't appear on your dashboard in the first place. On smartphones, the entire panel (or, for widgets with individual entries, each single row or tile) is your tap target (at least 48x48 pixels); on desktop you can also reach every navigable destination by keyboard (Tab key) and open it with Enter.

### Jumping Directly to a Single Entry

Some widgets go one step further than plain panel navigation: they display individual entries and link each one directly to its own detail page.

- **Plant tiles** (tile grid): Here, the whole tile doesn't link to a single destination — name, species, location, and the phase chip are each their own link to the matching detail page. See "Plant Tiles" further below for details.
- **Next events**: Tap or click a single row to go directly to the task.
- **Tank status**: Every row leads to its tank, see [Tank Quick Overview](#tank-overview).
- **Tasks today**, **Care reminders** and **Plant overview**: Here the name leads to the task or the plant. You can also finish tasks and care right in the widget, see [Finish care and tasks directly](#care-widgets).

For these widgets, clicking the panel's empty area no longer opens a list — instead, a dedicated arrow icon at the top of the widget header ("open list") still takes you to the matching overview page, while each row or tile takes you straight to the individual entry.

---

## Dashboard Sections at a Glance

### Finish Care and Tasks Directly {#care-widgets}

Three widgets show you what is due right now, and each can be set up on its own: <!-- REQ-009 §1.8 -->

- **Tasks today** lists tasks that are due today or overdue, with the plant or location. **"Done"** ticks a task off. Watering from a nutrient plan is listed with the name of its planting run, at every location where its plants stand.
- **Care reminders** shows watering, fertilizing and repotting with a photo and the due date. **"Done"** records the care, **"Later"** postpones it by one day.
- **Plant overview** counts your plants per phase or per location and names the plants with an overdue task or overdue care.

Overdue entries are marked with a color and an icon. Care only appears under care reminders, never a second time among the tasks. What is due is decided by the same calculation as in the task list and on the plant page.

!!! note "Watering postponed because of rain"
    If Kamerplanter has [postponed a watering because of rain](care-reminders.md#giess-erinnerung-nach-regen), it is not in the widget until its new date. You find the reason and **Bring back** in the task list.

If somebody else has already done the care, the widget tells you and reloads the list. Nothing is recorded twice. With read-only rights (viewer role) you see the same details, but no buttons.

How to set a widget to a location, a type of care or a period is described under [Setting up widgets](dashboard-personalization.md#setting-up-widgets).

### Plant Tiles

The **Plant tiles** widget shows every active plant of yours as its own card.

The card's title is the plant's speaking name: if you've given it its own name, the card shows that; otherwise it shows the species' common name, with the cultivar name added when one is set. The internal instance number (e.g. "No. 7432") is additionally shown small as a reference — never on its own as the sole title.

Alongside name, species and current growth phase, every card now also shows the **location** — in both card formats, compact and detailed — and, if available, the next due date. Plants with an open task or care reminder are additionally flagged clearly: a coloured border, a warning icon and the text badge "Open task" show you this even if you can't distinguish colours. <!-- REQ-009 -->

The filter bar above the cards lets you narrow the overview down — by **phase**, **location**, or whether an **open task** is present. Multiple filters can be combined; an empty result shows you a matching notice.

The toggle next to it lets you choose the card format:

- **Detailed** — larger cards adding species, cultivar, location and next due date on top of name and phase
- **Compact** — more, narrower cards with name, species, location, phase and the task indicator

Your choice is stored in your browser and persists across reloads.

Every piece of information on the card is its own link to the matching detail page — the card itself is no longer a single, card-wide link:

- **Name** → the plant's detail page
- **Species** → the species' detail page in [Master Data](plant-management.md)
- **Location** → the [location's](locations-substrates.md) detail page
- **Phase chip** → the detail page of the matching [phase definition](growth-phases.md), provided the current phase can be resolved unambiguously; if it can't, the card shows the phase chip without a link

The due date in the detailed view is informational only and not a link.

### Upcoming Tasks

The task block shows the next due tasks sorted by urgency:

- Overdue tasks appear in red at the top
- Tasks due today appear in orange
- Tasks for the next 7 days appear in the default color

Click a task to open it or mark it directly as complete.

!!! tip "Quick tick-off in the dashboard"
    For simple tasks such as "Watering confirmed" you can click the checkmark icon directly on the dashboard widget without opening the task.

### Warnings and Notices

The warning block shows active messages that need attention:

- **Red (critical)**: Harvest blocked by pre-harvest interval, sensor failed, tank empty
- **Orange (warning)**: Overdue tasks, EC outside target range, probe calibration due
- **Blue (info)**: Recommendations, notices about upcoming phase transitions

Click a warning to go directly to the affected area.

### Tank Quick Overview {#tank-overview}

The **Tank status** widget shows every tank of your garden at a glance:

- **Fill level** in percent with the time of the reading. If you recorded litres, they are shown next to it with a time of their own. Without a reading it says "No reading".
- **"Low"** when the latest fill level in percent is below the tank's threshold (usually 20 %).
- **Next maintenance** with its type and date. Anything overdue is highlighted; what you have never done is called "never performed".

Tanks that need your attention come first. If you have many tanks, set the widget to [**Show only tanks that need attention**](dashboard-personalization.md#setting-up-widgets): you then only see low tanks and those with overdue or never performed maintenance. The widget shows at most 10 tanks; the rest are on the tank page. You do not need smart home for this, fill levels entered by hand are enough. You find pH and EC values at the [tank](tanks.md) itself.

### Weather Forecast and Frost Early-Warning {#weather-forecast-and-frost-early-warning}

If you've set up a [weather source](weather-sources.md) for one of your outdoor or greenhouse sites, the **Weather forecast** widget shows its daily forecast: minimum and maximum temperature per day, each with the [provenance label](weather-sources.md#understanding-weather-data-provenance) of the underlying source (e.g. Open-Meteo, DWD, or your Home Assistant weather station). If you manage several sites, the widget shows the first site with stored GPS coordinates and a configured source; the site name is shown alongside it.

If a frost night is expected for that site within the forecast window, a prominently highlighted **frost early-warning** also appears, with the expected date and the predicted minimum temperature — before the temperature has actually dropped. Kamerplanter also actively informs you about the same frost night via [notification](notifications.md#frost-early-warning).

!!! tip "Early warning instead of a reaction"
    This early warning complements the existing, reactive frost signal, which is based on a currently measured temperature (e.g. from a sensor or Home Assistant) — it additionally protects you from noticing an upcoming frost night only once it's already too late to take protective measures.

Without a configured weather source, without stored GPS coordinates for the site, or as long as your operator hasn't enabled the weather forecast feature, the widget instead shows a hint with a link to the site setup.

---

## Care Reminders Dashboard

Alongside the main dashboard there is a dedicated **Care View** that groups your plants by urgency of the next care action:

- **Immediate**: Plants whose care interval expires today or has already passed
- **Today**: Plants that need attention today
- **This Week**: Plants with care needs in the next 7 days
- **No Need**: Plants with no planned care action in the near future

This view is especially useful for people with many houseplants who want to see quickly which plant needs water or fertilizer today.

---

## Dashboard Adaptation by Experience Level

The dashboard adapts to your experience level (configurable under **Settings → Display & behaviour → Experience level**):

**Beginner:**
- Simplified view focusing on care tasks
- No technical metrics (EC, VPD)
- Friendly phrasing ("Your tomatoes need water")

**Intermediate:**
- All care tasks plus tank status
- EC and pH as numbers (without deep analysis)
- Harvest forecasts

**Expert:**
- Full metrics view
- Additional panels: Tank status, Phase timeline
- Yield trends and comparisons

!!! tip "Show all fields"
    At any experience level you can toggle **"Show All Fields"** (top right on the dashboard) to temporarily switch to the full view without permanently changing your experience level.

---

## Frequently Asked Questions

??? question "Why do I see no sensor data on the dashboard?"
    Sensor data appears on the dashboard only when at least one sensor is configured and active. If you have no smart home integration, use manual measurements — these appear on the dashboard too, labelled "Manual".

??? question "Can I customize the dashboard or rearrange widgets?"
    Yes. You can create several dashboards and views, and in **Edit** mode directly on the dashboard you can add widgets, arrange them via drag-and-drop (or via keyboard-operable menus), and resize them. On a phone you edit the widgets in the settings. See [Personalizing Your Dashboard](dashboard-personalization.md) for details.

??? question "Why do some plants not appear on the dashboard?"
    The dashboard shows only **active** plants (not completed, not removed). Plants in a completed planting run no longer appear. If an active plant is missing, check that it is in the correct tenant.

??? question "Why can't I click a panel?"
    Either your dashboard is currently in [edit mode](dashboard-personalization.md) — where all panels are temporarily inactive so you can move or resize them undisturbed — or the panel is one of the two deliberate exceptions without their own destination: **Quick actions** and **Weather forecast**.

---

## See Also

- [Personalizing Your Dashboard](dashboard-personalization.md) — choose, arrange, and configure widgets
- [Modules & Features](module-visibility.md) — controls which panels (and thus destinations) are visible at all
- [Tasks](tasks.md)
- [Calendar](calendar.md)
- [Tank Management](tanks.md)
- [Sensors](sensors.md)
- [Weather Sources per Location](weather-sources.md) — set up the source for the "Weather forecast" widget
- [Notifications](notifications.md#frost-early-warning) — frost early-warning as an active notification
