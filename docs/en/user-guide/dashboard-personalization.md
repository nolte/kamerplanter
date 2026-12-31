<!-- Quelle: src/frontend/src/config/dashboardWidgetCatalog.ts, src/frontend/src/pages/DashboardPage.tsx, src/frontend/src/pages/auth/DashboardSettingsTab.tsx, src/frontend/src/i18n/locales/en/translation.json -->

# Personalizing Your Dashboard

You build your own [dashboard](dashboard.md): create a dashboard or a view of its own for each area you want to keep an eye on, choose widgets from a catalog, arrange them via drag-and-drop, resize them, and configure individual widgets — exactly to your own needs. <!-- REQ-045 -->

---

## Prerequisites

- You are signed in (or using [Light Mode](light-mode.md) on a local device).
- At least one widget must be available to you — some widgets require an enabled [module](module-visibility.md).

---

## Where You Change What

| What | On a computer or tablet (from 600 pixels wide) | On a phone (below 600 pixels) |
|------|------|------|
| Manage dashboards and views | On the dashboard, **"Dashboard"** and **"View"** menus | On the dashboard, the same menus |
| Add, remove, configure, arrange and resize widgets | On the dashboard, in [edit mode](#edit-mode) | In the settings, via the gear icon **"Manage widgets"** |

The very first time you visit the dashboard, a one-time notice tells you that you can personalize your dashboard. You can dismiss it via the close icon — it will not reappear afterwards.

---

## Several Dashboards and Views {#several-dashboards}

You can create up to 10 dashboards per garden, for example one for the living room and one for the greenhouse. Each dashboard has up to 10 views, shown as tabs as soon as there is more than one.

### Switch and bookmark

- If you have several dashboards, choose the **dashboard** at the top of the page.
- Switch between the views of a dashboard with the **tabs** below it.
- Every view has its own address. You can bookmark it, and your browser's back button leads to the previous view.

If you open the dashboard without an address of its own, for example from the sidebar, you see the first view of your default dashboard.

!!! note "The address leads nowhere?"
    Dashboards belong to a garden. If a dashboard was deleted, or your bookmark belongs to another garden, you see the "Not found" page. Kamerplanter does not switch the garden by itself: select it at the top and open the bookmark again.

### Create, rename, sort, delete

Next to the selection are the **"Dashboard"** and **"View"** menus. Both work on every screen size and entirely with the keyboard:

- **New dashboard** / **New view** — enter a name and choose what it starts with: **The default** (a copy of the widgets that match your experience level) or **Empty**. A new dashboard can also start with a [template](#templates).
- **Rename** and **Duplicate**
- **Make default** (dashboards only) — this dashboard then opens first.
- **Move up** / **Move down** (dashboards) and **Move left** / **Move right** (views) — changes the order in the selection or in the tabs.
- **Reset** — restores the default of your experience level after a confirmation. For a dashboard with several views, the other views are deleted; the confirmation tells you how many.
- **Delete** — after a confirmation. The last dashboard and the last view can only be reset. If you delete your default dashboard, the first remaining one becomes the default.

Once the limit of 10 is reached, the reason is shown right at the menu entry. While you are editing widgets, both menus are locked.

### Starting With a Template {#templates}

For five typical cases you do not have to collect the widgets yourself. When creating a dashboard, choose under **Templates**:

| Template | What you see |
|----------|--------------|
| Houseplants | Care for the next 7 days, plant tiles, plants by location, tasks, tip of the day |
| Balcony | Weather, watering in the next 3 days, winter protection, plant tiles, tasks |
| Vegetable garden | Tasks including overdue ones, weather, plants by phase, plant tiles, care for the next 7 days, winter protection |
| Greenhouse | Plants by phase, plant tiles, care for the next 3 days, tasks, weather, winter protection |
| Hydroponics | [Tank status](dashboard.md#tank-overview), tasks, fertilizing in the next 7 days, plants by phase, plant tiles |

The dashboard is all yours afterwards: you can rename, rebuild and delete it. You see its widgets whatever your experience level is.

If a widget cannot be shown right now, for example because you have [hidden its module](module-visibility.md) or AI is not switched on, Kamerplanter leaves it out. The dialog tells you which widgets are missing and why before you create the dashboard. If you want them after all, make them available first:

- **Module hidden:** show it again under [module visibility](module-visibility.md).
- **AI not switched on:** you cannot change this yourself. Who switches it on is described under [AI Assistant](ai-assistant.md#how-the-ai-assistant-is-structured-three-stage-toggle). In Light Mode these widgets do not exist.

As long as Kamerplanter does not know yet which widgets you have, you cannot choose a template. If that cannot be loaded, the dialog says so and offers the button **"Retry"**.

---

## Managing Widgets on a Phone {#settings}

Below 600 pixels wide, you edit the widgets in the settings.

### Step 1: Open the section

Tap the gear icon **"Manage widgets"** on the dashboard. The section edits the view you came from and names it. If you open it via **Settings → Display & behaviour → Dashboard**, you edit the view you opened last on this device.

From 600 pixels wide, only the **"Edit dashboards"** link is shown here, because you edit everything directly on the dashboard there.

### Step 2: Add a widget

The available widgets are grouped by category (see [Widget Catalog](#widget-catalog) below). Tap **"Add"** next to a widget. If it is already in the view, it says "On the dashboard" there. Adding the same widget a second time is only possible on a wider screen.

Unavailable widgets appear greyed out with a lock icon and a reason, for example "Module hidden" or "Not available in Light mode". Such a widget can only be added once the underlying condition is met (e.g. once the associated module is shown again).

### Step 3: Remove, arrange and resize

In the **"Arrange & size"** section you see the widgets of the view as a list. Each has buttons for:

- **Remove** — takes exactly this widget out of the view
- **Move up** / **Move down** — moves the widget in the order
- **Smaller** / **Larger** — changes the size within the limits allowed for that widget
- **Configure** (only for widgets with their own settings) — opens a configuration dialog

!!! tip "Changes are saved immediately"
    Every change in the settings is applied immediately — there is no separate save button for this section.

### Step 4: Adjust separately for desktop, tablet, and mobile

The **"Desktop / Tablet / Mobile"** switch selects which screen size you are currently editing the order and size for. This lets you, for example, set a different arrangement on your phone than on a large screen.

If you have not yet adjusted a smaller device, Kamerplanter automatically takes over the desktop arrangement (stacked in a single column). Use the **"Apply to all"** button to copy the currently selected arrangement to the other screen sizes.

---

## Editing Widgets on the Dashboard (Edit Mode) {#edit-mode}

### Step 1: Start edit mode

Click **"Edit"** at the top right of the dashboard page. You edit the view you are looking at.

### Step 2: Add widgets

1. Click **"Add widget"**. The gear icon **"Manage widgets"** starts edit mode and opens the catalog in one step.
2. Search for a widget or browse the categories.
3. Click **"Add"** — more than once if you need the same widget several times. Widgets of the same kind are numbered so you can tell them apart.
4. Close the catalog with **"Done"**.

Unavailable widgets show the reason. A view holds up to 100 widgets.

### Step 3: Move and resize widgets

- Drag a widget with your mouse or finger to a new position.
- Drag the edge of a widget to resize it.
- Use the Desktop / Tablet / Mobile switch to decide which screen size the change applies to.

Every widget also has a **menu icon (⋮)** with all actions: move up/down, larger/smaller, configure, remove. This menu is the full keyboard alternative to dragging with the mouse.

The buttons and links inside a widget are switched off in edit mode. You can grab a widget anywhere, also on one of its buttons, without opening another page by accident.

!!! note "No edit mode on smartphones"
    On small screens (below 600 pixels wide) there is no edit mode – the **"Edit"** button is not shown there, and a hint points to the settings. How to change your widgets there is described under [Managing Widgets on a Phone](#settings).

    If the window becomes narrower than 600 pixels while you are editing (for example because you rotate the device), your changes are not lost: the dashboard shows them as a preview, and you decide with **"Save"** or **"Cancel"**. Widen the window again and you continue where you left off.

### Step 4: Save or discard

Click **"Save"** to apply your changes, or **"Cancel"** to discard them and return to the last saved state.

Edit mode ends only once your arrangement is saved. If saving fails, for example without an internet connection, you see an error message and your changes stay: try again, or discard them with **"Cancel"**.

If you changed the view on another device in the meantime, Kamerplanter does not simply overwrite that change. A notice tells you, and you choose: **"Save anyway"** replaces the other version with yours, **"Cancel"** keeps the other one. In the settings you then see the saved version and make your last change again.

If you switch the garden while you are editing, edit mode ends. Unsaved changes are then lost; a notice tells you.

If the view is deleted on another device while you are editing it, you can no longer save it. If you opened it at its own address, for example with a tab or a bookmark, your draft stays visible until you choose **"Cancel"**. If you are editing the view that opens without an address of its own, Kamerplanter shows the next one instead and tells you that your changes are lost.

If you leave the view while changes are still unsaved, Kamerplanter asks first. That way a new arrangement is not lost just because you tapped a menu item by accident.

---

## Unavailable Widgets {#unavailable-widgets}

A widget can be on your dashboard without being usable right now: you have hidden its module, it needs [AI](ai-assistant.md#how-the-ai-assistant-is-structured-three-stage-toggle) and AI is not switched on, or your version of Kamerplanter does not know it. Such a widget is not lost.

- **When viewing** the dashboard, you do not see it.
- **In edit mode**, a placeholder "Not available" takes its place, with the reason and a **"Remove"** button.
- **In the settings**, the reason is shown next to the widget in the "Arrange & size" list, together with an icon to remove it. On a phone this is the way to clean up.

As soon as the widget is available again, for example because you show its module or AI was switched on, it reappears in its old place.

---

## Widget Catalog

Kamerplanter currently offers 15 widgets across four categories. Which widgets are visible to you depends on your experience level, your enabled [modules](module-visibility.md), and your operating mode ([Light or Full mode](light-mode.md)).

Many widget panels are also destinations: outside of edit mode, clicking a panel takes you straight to the matching view — see [Using Panels as Navigation Shortcuts](dashboard.md#using-panels-as-navigation-shortcuts).

<!-- Quelle: src/frontend/src/config/dashboardWidgetCatalog.ts, src/frontend/src/i18n/locales/en/translation.json (dashboard.widgets.*), src/frontend/src/components/dashboard/widgets/WeatherForecastWidget.tsx -->

### Essentials

| Widget | Description |
|--------|-------------|
| Quick actions | Direct tiles to frequently used areas. |
| Tasks today | Tasks due today and overdue ones, to tick off directly. |
| Care reminders | Watering, fertilizing and repotting of the coming days, to confirm or postpone directly. |
| Plant overview | Number of your plants per phase or location, and the plants that need something right now. |
| Setup progress | Your progress through initial setup (only shown while onboarding is incomplete). |

!!! note "Tasks today and Care reminders never overlap"
    The two widgets never show the same thing twice: care only appears under **Care reminders**, all other due and overdue tasks appear under **Tasks today**.

### Insights

| Widget | Description |
|--------|-------------|
| Tip of the day | Daily AI care tip for your plants. |
| Weather forecast | Daily forecast (minimum/maximum temperature, provenance label) for your outdoor/greenhouse location, including a [frost early-warning](dashboard.md#weather-forecast-and-frost-early-warning) once you've [set up a weather source](weather-sources.md). |
| Harvest forecast | Expected harvest dates (with timeframe configuration). |
| Community activity | Activity from your community gardens. |

### Cultivation

| Widget | Description |
|--------|-------------|
| Winter protection | Winter-hardiness traffic light of your plants, extended with the [season state](season-automation.md) of your outdoor, greenhouse, and balcony sites (live weather, climate estimate, or calendar) and a frost countdown. |
| Plant-protection alerts | Current pest and disease alerts. |
| Next events | Your next calendar entries. |
| Phase timeline | Growth phases of your plants over time. |
| Plant tiles | Tile overview of all your plants. |

### Monitoring

| Widget | Description |
|--------|-------------|
| Tank status | [Fill level and next maintenance](dashboard.md#tank-overview) of your tanks. |

### Setting Up Widgets {#setting-up-widgets}

Five widgets have settings of their own:

| Widget | Settings |
|--------|----------|
| Tasks today | Location, number of tasks (1 to 20, default 5), show overdue tasks |
| Care reminders | Location, type of care (watering, fertilizing, repotting), period (today, next 3 or 7 days, default 3) |
| Plant overview | Group by phase or location |
| Tank status | Show only tanks that need attention |
| Harvest forecast | Timeframe in days |

Choose **Configure** in the widget's menu (on a phone: the gear icon next to the widget in the settings). The dialog does not accept a value outside the allowed range; emptying a field restores the default.

!!! example "Example: greenhouse and balcony side by side"
    Add **Care reminders** twice and choose a different location for each. Every widget only loads the plants of its location, including the areas inside it.

If you delete a location that a widget is set to, the widget shows a notice and you choose another one.

---

## Default Selection by Experience Level

Without a personal adjustment, your dashboard shows a sensible base selection that depends on your [experience level](onboarding.md):

- **Beginner:** Quick actions, Tasks today, Care reminders, Plant overview, Plant tiles, Tip of the day, Winter protection, Weather forecast, Setup progress
- **Intermediate:** all Beginner widgets, plus Plant-protection alerts, Harvest forecast, Next events, Community activity
- **Expert:** all Intermediate widgets, plus Tank status, Phase timeline

### Restoring the default

**"Reset"** in the **"View"** menu discards your personal adjustment of this view after a confirmation and gives you back the base selection matching your experience level. On a phone you also find **"Restore default"** for this in the settings.

---

## When the Dashboard Is Empty

If you remove all widgets, the dashboard does not show a blank page but a notice with two options:

- **"Choose widgets"** — opens the widget catalog, on a phone the settings
- **"Restore default"** — restores the base selection for your experience level after a confirmation

If the widgets of a view are only [not available](#unavailable-widgets) right now, the dashboard tells you so. Your widgets stay saved.

---

## Persistence and Tenants

Your dashboards are stored per user and per [tenant](tenants.md). If you switch between multiple gardens, each garden has its own, independent dashboards. This applies to every role: as a Viewer, too, you put your dashboard together yourself.

If you had already personalized your dashboard when it was still the same for all gardens, that layout first appears in every garden. From your first change in a garden on, it goes its own way there.

When you leave a garden, your dashboard there is deleted. Your dashboards are part of your [data export](privacy.md), but not of a garden's archive.

In [Light Mode](light-mode.md) — without registration — your dashboards are instead stored in your device's browser storage (localStorage). If you register later, Kamerplanter automatically moves your local dashboards into your account. If you already have dashboards of your own there, the local ones are added. A garden holds at most 10 dashboards; what does not fit stays saved in this browser, and Kamerplanter tells you how many. As soon as there is room again, they move at the next start. If Kamerplanter asks you after the switch whether you take over the previous garden, the local dashboards wait for your decision and move into that garden with you.

---

## Accessibility

- All actions (managing dashboards and views; adding, removing, arranging, resizing and configuring widgets) are fully keyboard-operable — none of them requires dragging.
- Changes to order or size are announced for screen readers (e.g. "Tank status moved up").
- The order in which screen readers and keyboard navigation read or jump between widgets always follows the visible arrangement on screen — on every screen size.
- If you prefer reduced motion (system setting "Reduce motion"), edit mode skips animations when moving widgets.

---

## Frequently Asked Questions

??? question "Why don't I see a widget I enabled?"
    Check whether the associated module is shown in your [module settings](module-visibility.md). A widget whose module has been hidden stays in your selection but is not displayed while the module is hidden — as soon as you show the module again, the widget reappears automatically.

??? question "Do I lose my personalization when I change my experience level?"
    No. Once you have personalized your dashboard yourself, your selection is kept regardless of your experience level. Only without a personal adjustment does the dashboard automatically follow the base selection for your current experience level.

??? question "Can I choose a completely different set of widgets for each screen size?"
    Not within a view: there the selection is the same across all screen sizes, only arrangement and size are set separately for desktop, tablet, and mobile. But feel free to create a view of its own for your phone and bookmark it there.

??? question "Can another user in the same garden see my dashboard layout?"
    No. Your dashboard layout is a personal setting per user and tenant. Other members in your garden have their own, independent arrangement.

---

## See Also

- [Dashboard](dashboard.md) — Overview of the dashboard sections
- [Modules & Features](module-visibility.md) — controls which widgets are selectable at all
- [Onboarding Wizard](onboarding.md) — Set your experience level
- [Light Mode](light-mode.md) — Run Kamerplanter without login
- [Tenant Management](tenants.md) — Manage multiple gardens
- [Weather Sources per Location](weather-sources.md) — set up the source for the "Weather forecast" widget
