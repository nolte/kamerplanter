# Care Reminders

Kamerplanter automatically reminds you which plants need water, fertiliser, or other care today — without needing to know cron expressions or workflow templates. A single tap is enough to confirm. The system learns from your care behaviour and adjusts intervals automatically.

---

## Prerequisites

- At least one plant is created
- The plant instance has a care profile assigned (created automatically on first access)

---

## Care Reminders in the Task Area

Care reminders do not have their own menu entry — they appear together with your other tasks under **Tasks** (`/aufgaben/queue`). Choose **Care** in the **Source** filter to see only automatic care reminders.

Cards are sorted by urgency and colour-coded:

| Colour | Meaning |
|--------|---------|
| Red | Overdue |
| Orange | Due today |
| Yellow | Due soon (within the next 1–2 days) |

!!! note "No green state"
    Recently cared-for plants do not produce a card at all — they only reappear once a reminder is due soon, due today, or overdue. There are therefore only the three urgency levels listed above, no per-plant "all good" indicator.

### Confirming Care

Every care card offers three actions:

1. **Edit** (pencil icon) — opens this plant's care profile.
2. **Done** (checkmark icon) — confirms the care. The system records the time and calculates the next appointment.
3. **Later** (snooze icon) — postpones the reminder by one day by default, without changing the time of your last confirmation. The days count from today, or from the due day if the care is not due yet.

If the care has an open task, **Later** moves its due date as well, and its notification follows. Kamerplanter does not remind you before the new day. The plant page shows the new day under **Next watering**; **Last watered** stays at the last real watering. Tapping **Later** again on the same day with the same number of days changes nothing; choose more days if you need more time. If you water on the same day after all, that counts for the postponed task: it is done, and the next one follows after the usual interval.

**Done** and **Later** are also available right on the dashboard, in the [Care reminders](dashboard.md#care-widgets) widget.

!!! tip "Adaptive learning"
    If you consistently water a plant 8 instead of 7 days after the last confirmation, the system adjusts the interval automatically after 3 consecutive confirmations. The learning effect is limited to ±1 day per step and can change the interval by a maximum of ±30 % relative to the base interval. The system does not change a watering interval you set yourself. The learned interval applies from the next watering task on.

    This works on every route: **Done** on the care card, the checkmark in the task list and an entry in the [watering log](watering-log.md). The day you watered counts. Nothing is learned from a task postponed after rain, a foliar spray or an extra watering.

### When the Watering Interval Changes with the Phase {#giessintervall-mit-der-phase}

When the plant enters a phase with another watering interval, the open watering task gets the matching date right away, and its notification follows. Kamerplanter does not create an additional task. If the interval becomes shorter, the task is due today at the earliest. If it becomes longer again later, the task moves back, counted from the last watering. The same applies when the plant enters or leaves dormancy.

Dates you set yourself or postponed with **Later** stay, and so do tasks postponed after rain. The care profile shows which interval applies: your own value goes before the phase, except in rest phases.

### The Next Watering Task Is Created Immediately {#naechste-giess-aufgabe}

Whenever a confirmation closes an open, due watering task, Kamerplanter creates the next watering task right away. This applies to every route by which you can confirm a watering:

- **Done** on the care card in the task overview
- **Complete** on a watering task's detail page, or the checkmark in the task list
- a new entry in the [watering log](watering-log.md)

This requires the **Auto-create watering tasks** switch to be enabled in the care profile.

Task, confirmation, follow-up task and notification are saved together. If you get an error when ticking a task off, none of it was saved and the task is still open: simply tick it off again. The same goes for **Done** in a notification.

!!! note "Changed behaviour"
    Up to this version the chain ended here: the follow-up task was not created and only appeared with the nightly planning run. For the rest of that day no open watering task was left in the queue — most noticeably when completing the task straight from the task queue. The care card itself was unaffected, as it follows the timestamp of your last confirmation. <!-- REQ-022 -->

### Watering Reminder After Rain {#giess-erinnerung-nach-regen}

For plants in a planting run at an outdoor, greenhouse or balcony site with GPS coordinates, Kamerplanter checks whether the soil needs water at all (see [Watering Log: Soil-Water Balance](watering-log.md#soil-water-balance)). If it does not, the due watering reminder is **postponed**:

- **To when:** to the first day on which the soil needs water again. If Kamerplanter does not know the soil's storage capacity, or that day is further away, it is the next day, and the check is repeated then.
- **What counts:** rain measured by your [rain gauge](weather-sources.md) and watering you have confirmed. **Forecast rain postpones nothing.** Rain only counts where it reaches the soil, so not in a greenhouse.
- **What you see:** the task overview shows the reason on the reminder, for example "Postponed: 12 mm of rain up to 06/14/2026, rain gauge" or "Postponed: soil still moist enough".
- **Bring back:** if you want to water anyway, choose **Bring back**. The reminder is due on its original date again, and Kamerplanter does not postpone it a second time that day (UTC). A due date you enter yourself also stays in place for that day.

Adaptive learning is not affected: an interval that became longer because of the postponement does not change your watering interval.

!!! info "Rain after the morning reminder"
    Kamerplanter checks in the morning before the reminders are sent and after every weather fetch. If it only rains after that, you have already received the day's reminder; in the task overview it is postponed after the next fetch.

#### Tasks From the Watering Schedule {#giessaufgaben-aus-dem-giessplan}

Tasks from a planting run's watering schedule are postponed as well, but only if they are **plain water applications**. The note and **Bring back** work the same way.

- **Fertilizer runs as planned:** if a channel carries a fertilizer dosage or an EC target of its own in any phase of the nutrient plan, its task stays due. The same applies to foliar feeding and top dressing.
- **CalMag counts as fertilizer:** if a phase has an EC target and a calcium or magnesium target, Kamerplanter adds CalMag during dosing when needed, even in a channel without fertilizers of its own. That channel is therefore not a plain water application.
- **A target without a recipe counts as fertilizer:** if a phase has a nutrient target (NPK, EC or a ppm value) but no channel with a fertilizer dosage yet, the tasks of its channels stay due. Once you enter the fertilizers in one channel, another channel with clear water counts as a plain water application again.
- **Several channels:** Kamerplanter decides per channel. The channel with clear water is postponed, the one with fertilizer is not.
- **No pile-up:** if several watering tasks are already open for the channel, the oldest one is postponed. Kamerplanter closes the others as **skipped**, so only one task stands on the new date. You can reopen them.

### A Confirmation Only Closes Due Care Tasks

A confirmation only ever closes a care task that is due **today or earlier**. A follow-up task already scheduled for a later day stays open and only becomes due on its own date.

!!! example "Example: watering twice on the same day"
    You water your Monstera in the morning and confirm the due reminder — Kamerplanter schedules the next watering task for seven days from now. If you top it up in the evening and record that too, the task seven days out is left untouched. Up to this version it was closed along with the confirmation, collapsing the entire care cycle into a single day. <!-- REQ-022 -->

---

## Care Profiles

Each plant has a **care profile** with the care intervals for that specific plant. The profile is automatically generated from the species or botanical family master data and can be adjusted afterwards.

### Opening a Care Profile

1. Navigate to **Plants** > desired plant
2. Click the **Care** tab
3. Click **Edit Care Profile**

In the edit dialog you enable or disable each reminder type individually (toggle) and adjust its interval with a slider; for watering you additionally choose the watering method, for fertilizing the active months.

### Which Watering Interval Applies {#giessintervall-vorrang}

The watering interval has several sources. The first one that has a value applies:

1. **Your value:** the interval you changed in the care profile
2. **Learned:** the interval that follows from your confirmations
3. **Species or cultivar:** the value from the plant's master data, for example 17 days for a Zamioculcas
4. **Phase:** the value of the current growth phase
5. **Care style:** the value from the table below

For succulents and cacti without a value of their species, the longer interval of phase and care style applies. The same goes for the care style "Custom".

In rest phases the interval of the rest phase still applies, even if you set your own. If a [nutrient plan](planting-runs.md) waters the plant, the plan sets the dates in the overview and the tasks. The watering forecast in the calendar still uses the interval. In winter the winter factor is added, see "Seasonal Adjustment".

The overview tab of the plant and the care profile, below the slider, show which interval applies and where it comes from.

**Your own interval:** move the slider or turn on **Use my own interval**. The switch helps if you want to keep exactly the value shown. Turn it off and Kamerplanter picks the interval again after saving. If a nutrient plan is watering the plant, that is shown there too.

**Reset to Default** in the care profile discards your value and the learned interval. If you change the care style, an interval from the template follows it; your own stays.

!!! note "Older profiles"
    For some older profiles it is no longer possible to tell whether you set the interval yourself. Kamerplanter then uses the longer interval, because too much water does more harm than too little. If it does not fit, change the interval in the care profile.

### Care Style Presets

The system knows predefined care styles for typical houseplant groups. Use the **Care Style** field in the edit dialog to choose one of the following ten presets — the base values apply to summer; in winter the watering interval is multiplied by the winter factor:

<!-- Source: src/backend/app/domain/engines/care_reminder_engine.py (CARE_STYLE_PRESETS) -->

--8<-- "docs/_generated/care-style-presets-indoor.en.md"

!!! warning "Not all succulents are cacti"
    Cacti (Cactaceae) and succulents like Echeveria or Haworthia belong to different families. The `cactus` care style applies only to true cacti. Echeveria and Haworthia use `succulent`. Lithops and other Mesembs (Aizoaceae) are assigned `cactus` automatically, but they want an even drier regime with a longer rest period — a hand-adjusted profile pays off here.

!!! info "Water quality"
    For Calatheas and Orchids the system recommends rainwater or filtered water — these plants are sensitive to lime in tap water (brown leaf tips).

---

## Automatic Reminder Types

Kamerplanter generates reminders for the following six care tasks:

<!-- Source: src/backend/app/domain/engines/care_reminder_engine.py (ReminderType, should_generate_reminder) -->

| Reminder Type | Trigger |
|---------------|---------|
| **Watering** | [Interval](#giessintervall-vorrang) since last confirmation, seasonally adjusted |
| **Fertilizing** | Interval + only within the care style's active months, only if a nutrient plan is assigned |
| **Repotting** | Months since last repotting |
| **Pest Check** | Fixed interval (varies by care style, default 14 days) |
| **Location Check** | Optionally enabled, can be restricted to specific months |
| **Humidity Check** | Optionally enabled, fixed interval |

Automatically created care tasks start with priority "Medium"; if a reminder is already overdue, the resulting task is created with priority "High".

### Why a Reminder Might Not Appear

The most common reason for a "missing" reminder is one of the following:

- **Active watering schedule**: If the plant already has an active automatic watering schedule via a planting run, Kamerplanter suppresses additional manual watering and fertilizing reminders for that plant. This only applies while the plan waters today: if it has no entry for the current phase, you get the reminders meant for that phase again. The same goes for a plant at dry rest, which no plan waters. Once the plan waters again, Kamerplanter closes the open, automatically created watering and fertilizing tasks as **Skipped**; your own stay open. Tasks created before the update that introduced this rule stay open too, because Kamerplanter cannot tell that they were created automatically. Skip them yourself.
- **Soil still moist enough**: If it has rained or you have already watered, Kamerplanter postpones the watering reminder — see [Watering Reminder After Rain](#giess-erinnerung-nach-regen).
- **Nutrient plan requirement**: Fertilizing reminders only occur if a nutrient plan is assigned to the plant — regardless of care style.
- **Rest phase**: Some phases silence reminders — see [Reminders in Rest Phases](#erinnerungen-in-ruhephasen).
- **Active months**: If the current month is outside the care style's active months (e.g. November–February for most houseplants), no fertilizing reminder is generated.
- **On/off toggles**: Each reminder type can be individually disabled in the care profile.

### Reminders in Rest Phases {#erinnerungen-in-ruhephasen}

Which reminders you get depends on the plant's current phase. This applies to the due reminders, to the automatically created care tasks and to the watering forecast in the [calendar](calendar.md).

| Phase | What you get |
|-------|--------------|
| Dry storage, hull change (`dry_storage`, `winter_hull_change`) | Checks only (for example for pests) and the tasks of the [season automation](season-automation.md). No watering, fertilizing or repotting. |
| Dormancy (`dormancy`) | Checks, the tasks of the season automation, and watering. During the [winter dormancy of the site](season-automation.md) the watering setting of the overwintering plan applies: "none" silences watering, otherwise the interval of the setting applies. |
| Winter rest, rest phase and other rests (`winter_rest`, `rest_phase`, `summer_rest`, `cool_rest`, `rest_after_bloom`, `summer_dormancy`, `winter_dormancy`) | Everything except fertilizing. The watering setting applies as in dormancy: "none" silences watering. |
| Maintenance, repotting recovery (`maintenance`, `repotting_recovery`) | Everything except fertilizing. |
| All other phases, including senescence, hardening-off and acclimatization | Everything. |

- **When the plant enters such a phase**, Kamerplanter closes its open, automatically created care tasks that no longer fit as **Skipped** with the next daily planning run. This does not count as watering or fertilizing. Tasks you created yourself, tasks in progress, recurring tasks and tasks you reopened yourself stay open.
- **When it leaves the phase**, due reminders appear again. The next daily planning run creates the tasks for them.
- **If a plant has been in the dormancy phase for a while**, or starts there, as many new perennials do, Kamerplanter reminds you of watering and checks. It reminds you of fertilizing, repotting, deadheading and the location and humidity checks again only once the plant changes its phase. If the plant is already growing, change its phase by hand.

!!! tip "Why no fertiliser in winter?"
    With reduced light in winter, the photosynthesis rate drops. Houseplants cannot absorb nutrients — fertiliser accumulates as salt in the substrate and damages the roots.

---

## Seasonal Adjustment

The system automatically adjusts watering intervals to the season:

- **Northern hemisphere**: Winter = November–February
- **Southern hemisphere**: Winter = May–August

Kamerplanter reads the hemisphere of a plant from the GPS coordinates of its site. A site without coordinates counts as northern hemisphere. If you have sites on both hemispheres, each plant follows its own site.

The effective watering interval during winter months is calculated as:

```
Effective interval = base interval × winter factor
```

!!! example "Example: Monstera in winter"
    - Base interval (summer): 7 days
    - Winter factor (`tropical`): 1.5×
    - Effective interval (winter): 10–11 days

---

## Overwintering Management

For outdoor, greenhouse, and balcony plants, Kamerplanter automatically creates an overwintering plan as soon as they are assigned to such a site — including a winter-hardiness traffic light, a protection measure, and a dedicated care plan during winter dormancy. You don't need to create a profile for this.

- [Season Automation](season-automation.md) explains how Kamerplanter detects when winter begins and ends.
- [Overwintering](overwintering.md) shows you the automatically created plan per plant and how to adjust it if needed.

---

## Outdoor Care Styles

In addition to the ten houseplant styles, the data model knows eleven outdoor presets:

<!-- Source: src/backend/app/domain/engines/care_reminder_engine.py (CARE_STYLE_PRESETS) -->

--8<-- "docs/_generated/care-style-presets-outdoor.en.md"

!!! info "Selectable in the dialog too"
    Since the family map was extended, these eleven outdoor presets are also available in the "Care Style" selector of the care profile dialog — previously the UI offered only the houseplant styles even though the backend had long been assigning outdoor ones. Automatic family-based assignment (see below) now uses them for the vegetable, fruit and perennial families in the catalogue.

---

## Family-Based Care Assignment

The system knows the care requirements of 64 plant families — every family the plant catalogue ships — and automatically assigns new plants to the matching care style:

<!-- Source: src/backend/app/domain/engines/care_reminder_engine.py (FAMILY_CARE_MAP) -->

--8<-- "docs/_generated/family-care-map.en.md"

For all unlisted families the fallback style `tropical` applies, unless a species-specific watering guide is available.

!!! tip "Automatic assignment"
    When you create a new plant instance, the system automatically assigns the matching care style based on the botanical family. You can override the style manually at any time.

---

## Frequently Asked Questions

??? question "The reminder appears too late — can I adjust this?"
    Yes. Open the plant's care profile and reduce the interval using the slider. Your value applies from the next reminder in every phase that is not a rest phase. If you have not set a watering interval, the system recognises the pattern after a few confirmations and adjusts it automatically.

??? question "I forgot to water a plant — how do I reset the counter?"
    Confirm the care manually via **Done** in the task overview (Source "Care"). The system resets the time to "now", regardless of when the last confirmation was.

??? question "Why am I not getting a fertilising reminder for my Monstera in December?"
    That is correct — Monstera (`tropical`) has an active fertilising period of March–September. In December this period has ended, as houseplants cannot absorb nutrients in winter with reduced light.

??? question "What is the difference between \"Later\" and \"Skip\"?"
    "Later" (snooze) postpones a care reminder by one day without changing the time of your last confirmation — the reminder reappears the next day. There is currently no "Skip" action for care reminders like there is for regular tasks; use "Later" instead, or confirm the care as usual.

---

## See Also

- [My Plant Doesn't Look Well — Symptom Diagnosis](plant-health-troubleshooting.md)
- [Tasks](tasks.md)
- [Planting Runs](planting-runs.md)
- [Growth Phases](growth-phases.md)
- [Calendar](calendar.md)
- [Watering Log](watering-log.md) — Suggested watering volume, including the ET₀-based irrigation demand
- [Weather Sources per Location](weather-sources.md)
