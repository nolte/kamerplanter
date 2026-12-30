# Watering Log

The Watering Log (WateringLog) is the central place where you document every watering and feeding session — whether plain irrigation or fertilization with nutrients. It replaces the earlier, separate models for irrigation and feeding events with a single entry type, giving you a complete history per plant, slot, or location.

---

## Prerequisites

- At least one plant **or** slot to assign the entry to (at least one of the two is required)

---

## A Note on the Data Model

Earlier versions of Kamerplanter used two separate models: `WateringEvent` (plain irrigation) and `FeedingEvent` (fertilization with nutrient data). Both are marked **deprecated** and are being phased out.

`WateringLog` replaces both models with a single entry type that covers plain irrigation as well as fertilization — depending on whether you enter fertilizers and measurements or not. It does **not aggregate** multiple individual events into a summary; every entry in the log is a standalone, immutable record of a single watering or feeding action.

!!! note "Legacy views: feeding events and tank watering events"
    The old "Feeding Events" (`FeedingEvent`) and "Watering Events" (`WateringEvent`) overviews remain reachable for backward compatibility: at the "Expert" experience level you find **Feeding Events** in the **Fertilization** section and **Tank Watering Events** in the **Locations** section of the navigation. The menu entry is called "Tank Watering Events" so you don't mix it up with the **Watering Log**. For the running record the Watering Log is the right place — create new entries there.

---

## Opening the Watering Log

The Watering Log is a **dedicated top-level menu item** — it does not live under "Fertilization", since it covers both plain irrigation and fertilization.

1. Click **Watering Log** in the navigation.
2. The list view shows all entries, sorted by timestamp descending by default.

Alternatively, you can reach filtered views from a plant's, slot's, or location's detail page.

---

## What the List Shows

Each entry shows the following columns (some only appear when at least one entry has a value for them):

| Column | Description |
|--------|-------------|
| Timestamp | When the event was logged |
| Plants | Linked plants (up to 3 as chips, rest as a counter) |
| Application Method | Fertigation (automated nutrient delivery through irrigation, see [Nutrient Mixing](../guides/nutrient-mixing.md)), Drench (watering can), Foliar, or Top-Dress |
| Volume (L) | Amount of water used |
| Fertilizers Used | Names of the fertilizers used (only shown when fertilizers were used) |
| EC Before / EC After | Measured conductivity (only shown when recorded) |
| pH Before / pH After | Measured pH value (only shown when recorded) |
| Water Source | Tank, tap water, RO water, rainwater, distilled, or well water (only shown when recorded) |

---

## Logging a Watering Manually

1. Click **Log Watering**.
2. **Basics**:
    - Select plant(s) (multi-select) and/or enter slot keys (comma-separated)
    - Choose the **application method** (Fertigation, Drench, Foliar, Top-Dress)
    - Enter the **water source** (optional)
    - Enter the **volume (L)**
    - Mark the event as **supplemental** if needed (an additional watering round outside the regular schedule; the next watering task from the plan stays as it is)
3. **Measurements**: Optionally enter EC and pH before and after watering.
4. **Runoff values**: Optionally enter runoff EC, runoff pH, and runoff volume (for runoff analysis).
5. **Fertilizers used**: Use **Add Fertilizer** to add any number of fertilizers with their ml/L dosage.
6. Optionally record who performed the event and a note.
7. Click **Save**.

!!! warning "Plants or slots are required"
    An entry must reference at least one plant or slot — otherwise it cannot be saved. Supplemental waterings (**supplemental** enabled) also cannot use the **Fertigation** application method at the same time.

!!! tip "In Kiosk Mode"
    If [Kiosk Mode](kiosk-mode.md#quick-select-in-the-watering-log) is active, you pick EC, pH and the runoff values with large quick-select tiles. **Manual** lets you enter any other value freely.

### Logging from a delivery channel

If a nutrient plan phase entry is linked to a [delivery channel](fertilization.md#delivery-channels-multi-channel-delivery), you can log the watering directly from the channel — the form is then pre-filled with the channel's application method, target EC/pH, and fertilizer dosages.

---

## Viewing and Editing an Entry

Click an entry in the list to open its detail page. It shows two tabs:

- **Details**: Linked plants/slots, measurement and runoff values, fertilizers used, and — if present — who performed the event, the associated delivery channel, and the linked nutrient plan.
- **Edit**: All fields except the linked plants/slots can be corrected afterward.

The detail page also has an **"Analyze Runoff"** button that runs a runoff analysis for this entry (requires EC/pH/volume for both input and runoff). It assesses EC drift, pH drift, and runoff volume and returns an overall assessment plus per-metric messages — see [Runoff Analysis](../guides/nutrient-mixing.md#runoff-analysis) for the underlying thresholds.

---

## Suggested Watering Volume {#suggested-watering-volume}

For plants with a growth phase set, Kamerplanter automatically suggests a watering volume — shown as a chip on the plant detail page and pre-filled when you confirm a due watering task. The suggestion takes into account:

- for planting runs at an outdoor or greenhouse site with stored GPS coordinates, the daily calculated **irrigation demand**: Kamerplanter derives evapotranspiration (**ET₀** for short — how much water evaporates from soil and leaves due to sun, wind and temperature) from the weather data, weights it with a species-specific factor (**Kc**), and sets against it the rain that counts at the location. For beds with a known storage capacity, Kamerplanter keeps a [soil-water balance](#soil-water-balance) over several days for this. When this value is available, it replaces the phase-based amount below,
- otherwise the current **growth phase** (see [Watering Volume per Phase](growth-phases.md#watering-volume-per-phase)),
- the plant species' **waterlogging tolerance** as an upper bound,
- a **live soil-moisture sensor** configured at the location (see [Sensors](sensors.md)): if the soil is already wet, Kamerplanter automatically reduces the volume — even one already based on irrigation demand — and shows a hint about it.

The suggestion is non-binding — you can always enter a different volume when logging the watering.

!!! tip "The suggested amount can drop to 0 on rainy days"
    If the location has already had enough rain (or the soil-water store still holds enough), the calculated irrigation demand for the day can drop to 0 — Kamerplanter then suggests no additional watering. This also affects the watering care reminder, see [Care Reminders: Why a Reminder Might Not Appear](care-reminders.md#why-a-reminder-might-not-appear).

### How the Kc factor is determined {#kc-by-plant-type}

The **Kc** factor follows the **plant type** of the species and the **season stage** the plant is in. Kamerplanter knows thirteen plant types (for example leafy vegetables, fruiting vegetables, cucurbits, legumes, strawberry, berry bush, fruit tree) and three stages:

| Season stage | When | Effect |
|---|---|---|
| Initial | Germination, seedling, sprouting | low Kc: little leaf area, little evaporation |
| Mid-season | Growth, flowering, fruit set | highest Kc |
| Late season | Ripening of annual crops, senescence | Kc falls again; the calculation uses the mean of the mid-season and the end value |

The stage comes from the growth phase of the planting run. Kamerplanter walks through the sources in this order and takes the first value it finds:

1. a Kc stored on the **growth phase**,
2. a Kc stored on the **species**,
3. the table value for **plant type and season stage**,
4. a guide value for the species' **plant category** (for species without a plant type),
5. the general guide value 0.8.

For every daily demand Kamerplanter records which of these sources the Kc came from, plus up to three notes: that the season stage was **assumed** (a planting run without a phase or with a custom, unknown phase — mid-season then applies), that the value is **not backed by a source** (herbs, cannabis, ornamental shrubs, green manure, the category and the general guide value), and that an **open-field Kc** was applied to a vessel (planter, shelf, container — these usually lose more water than a bed).

!!! warning "Not yet implemented"
    Source and notes are stored but not yet shown in the interface.

**Where the type table does not apply**

- **Tent locations:** If the planting run stands in a tent or at a location below a tent (for example a planter inside the tent), Kamerplanter calculates without the type table — its values are meant for plants under the open sky. The phase Kc, the species Kc or the category guide value still apply.
- **Rest phases:** During winter rest, dormancy or dry storage there is no type Kc.
- **Indoor sites:** For room, windowsill and grow-tent sites Kamerplanter calculates no irrigation demand from the weather; the phase-based amount applies there.

**What changes compared to before**

Until now every species used one guide value of its category all year. With plant type and season stage the suggestion shifts mainly here:

- **Berry bushes** (currant, raspberry, blueberry): clearly **less water at the start of the season**, while there is hardly any foliage.
- **Fruit trees** (apple, pear, cherry, plum): **more water in mid-season**.
- Species without a plant type (for example houseplants, perennials, bulb flowers) keep calculating with their category's guide value.

---

## Soil-Water Balance {#soil-water-balance}

For beds whose soil has a known storage capacity, Kamerplanter no longer calculates the watering demand from scratch every day. It keeps a **soil-water store** over several days instead. Rain from the day before yesterday or your watering round from yesterday stay remembered, and a watering reminder only appears when the soil really needs water. <!-- REQ-037 -->

### How the store works

- **Filling:** Rain that counts at the location and confirmed watering fill the store. Whatever exceeds the storage capacity is overflow and is lost the same day; it does not lower the demand of later days.
- **Drawing down:** The plants' evaporation (ET₀ weighted with Kc, see above) empties the store day by day.
- **When watering demand arises:** Only once **40 %** of the storage capacity is depleted. The recommended demand is then the depletion, that is, the amount of water that fills the store again.
- **Look-ahead:** Kamerplanter also calculates the next days ahead, **3** by default, based on the weather forecast. The detail page of your site shows you when the watering demand is expected to arise, see [Reading the Water Balance](locations-substrates.md#reading-the-water-balance). The operator of your instance sets how many days that is, see [Environment Variables](../reference/environment-variables.md#irrigation-demand-et0).
- **Start:** If there is no earlier state yet, Kamerplanter assumes the soil stands exactly at the watering threshold. The store only becomes full through rain or confirmed watering, never by a calendar rule.

### Where the storage capacity comes from

The storage capacity of a bed is the amount of water the root zone can keep available to the plants. Kamerplanter takes the first way that yields a value:

1. **Raised bed with substrate and height:** If the bed has the type "raised bed", a height and a substrate with known easily available water, Kamerplanter calculates from these.
2. **Soil texture of the bed:** If the bed's soil profile has a soil texture from the table below, its value applies.
3. **Site default:** If a default is set at the site, it applies to all beds for which the first two ways give no value.

The **root zone** is at most 30 cm deep in every calculation. If the species has no root depth of its own, 30 cm applies; for a raised bed, its height is an additional upper limit.

<!-- Quelle: src/backend/app/domain/engines/soil_water_balance_engine.py (SOIL_TEXTURE_FIELD_CAPACITY) -->

| Soil texture | Usable storage capacity in mm per dm of root zone |
|--------------|---------------------------------------------------|
| Sand | 5 |
| Loamy sand | 8 |
| Sandy loam | 12 |
| Loam | 16 |
| Silt loam | 17 |
| Clay | 13 |
| Clay loam | no value |
| Unknown | no value |

The values are **derived from ranges**: they lie within the ranges of several independent sources but are not a measurement of your soil. For "Clay loam" the sources contradict each other, and for "Unknown" there is nothing to derive; Kamerplanter then moves on to the next way. With a 30 cm root zone, sand gives a store of 15 mm and loam one of 48 mm, for example.

### Where the daily calculation remains

At some locations Kamerplanter keeps no store and recalculates the demand every day:

- **Pots and vessels** (tubs, planters, shelves) as well as **tents** and locations under a tent,
- **soilless culture** (for example hydroponics, mineral substrate, rockwool, clay pebbles, perlite),
- **locations without a storage capacity**, because neither raised-bed substrate nor soil texture nor a site default gives a value.

There, the measured rain of yesterday and the rain of today count together. A forecast rain for yesterday never counts.

### When rain counts

Rain only counts **outdoors**. At a greenhouse site and on a balcony it does not count, neither measured nor forecast. You can change this for individual locations, see [Setting soil water and rain](locations-substrates.md#setting-soil-water-and-rain). Rain comes only from your site's [weather source](weather-sources.md); a "rain" care event does not count, so that the same rain is not counted twice.

### Watering fills the store

A confirmed watering at the location of the planting run counts as inflow:

- **With a quantity:** Kamerplanter converts the quantity to the area of the location and credits it, reduced by the efficiency of the irrigation zone. If the zone has no efficiency, the quantity counts uncut.
- **Without a quantity:** The store counts as full at the end of the day.

!!! tip "Enter the quantity"
    If you confirm a watering with a quantity, the store matches reality better than with a confirmation without a quantity, which always fills the store completely.

### The two settings

Only the **lead** changes where Kamerplanter takes the storage capacity from and where rain counts:

- **Soil water-holding capacity (default)** at the site, from 1 to 30 mm per dm. There is no preset: without a value, beds whose substrate and soil texture give nothing calculate with the daily balance.
- **Rain counts here** at a location, to override the default of the site type.

!!! note "Known limits"
    - A **cold frame or greenhouse bed at an outdoor site** has rain credited until the lead sets **Rain counts here** at this location to **No – rain does not count**.
    - On **days without a calculation**, the store keeps calculating with rain 0 and the evaporation of the last state.
    - The **following days** of the look-ahead calculate with today's Kc and without planned watering.

## Frequently Asked Questions

??? question "Are automatic irrigations via Home Assistant logged?"
    No, not currently. There is currently no automatic import of Home Assistant irrigation events into the watering log — entries are created through manual entry, by confirming a watering schedule date, or by confirming a care reminder (watering/fertilizing).

??? question "How long are watering log entries retained?"
    There is currently no dedicated automatic consolidation or deletion period for the watering log — entries remain until you delete them manually or have your data erased under your GDPR data-subject rights.

??? question "Can I correct entries in the log after the fact?"
    Yes. Open the entry and switch to the **Edit** tab.

??? question "Do I have to record every watering?"
    No, it is optional. Kamerplanter works without complete documentation. If you want to track runoff EC or optimize nutrient delivery, thorough recording pays off.

---

## See Also

- [My Plant Doesn't Look Well — Symptom Diagnosis](plant-health-troubleshooting.md)
- [Fertilization](fertilization.md) — Nutrient plans and delivery channels <!-- REQ-004 -->
- [Planting Runs](planting-runs.md) — Configuring a watering schedule
- [Tank Management](tanks.md) — Irrigation tanks and fills
- [Guides: Mixing Nutrient Solutions](../guides/nutrient-mixing.md) — Runoff analysis thresholds
- [Growth Phases](growth-phases.md#watering-volume-per-phase) — phase-dependent watering and feeding rules
- [Weather Sources per Location](weather-sources.md) — prerequisite for the ET₀-based irrigation demand at outdoor and greenhouse sites
