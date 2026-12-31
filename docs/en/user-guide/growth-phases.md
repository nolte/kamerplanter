# Growth Phases

Every plant in Kamerplanter passes through a sequence of growth phases. The system automatically adjusts recommendations for watering, fertilization, light, and climate to the current phase. This ensures each plant receives exactly what it needs at its current stage of development.

---

## Prerequisites

- At least one plant set up (via planting runs or individually)
- Helpful: matching nutrient plans for the respective phases (optional but recommended)

---

## The 10 Phase Types

Kamerplanter ships with ten pre-built phase types. Each plant species only uses the subset that makes sense for it — which subset that is depends on the assigned **phase sequence** (see the next section).

<!-- Source: src/backend/app/migrations/seed_data/phase_sequences.yaml (phase_definitions) -->

| Phase type | Description | Typical duration |
|-----------|-------------|----------------|
| **Germination** | Seed germinates, first roots form | 7 days |
| **Seedling** | Establishment after germination, still delicate | 14 days |
| **Vegetative** | Active leaf and stem growth | 45 days |
| **Flowering** | Flower formation and pollination | 30 days |
| **Fruiting** | Fruit development after pollination | 75 days |
| **Ripening** | Final maturation before harvest | 14 days |
| **Dormancy** | Rest period for perennial plants | 120 days |
| **Sprouting** | New growth after dormancy | 21 days |
| **Senescence** | Leaf fall, preparation for dormancy | 21 days |
| **Flushing** | Pre-harvest flush with plain water | 14 days |

The listed duration is a guideline from the phase definition — individual phase sequences can override it (see below).

!!! note "\"Harvest\" is no longer its own phase"
    Unlike earlier versions, there is no separate phase called "Harvest". Instead, each phase definition **within a sequence** marks via an "allows harvest" flag whether harvesting is permitted during it — usually the **Ripening** phase, and for some perennial crops **Fruiting** itself. This also correctly represents plants with continuous harvest (e.g. tomatoes that ripen continuously over weeks).

---

## Phase Sequences: How a Species Moves Through Phases

A **phase sequence** is an ordered chain of phase types that makes sense for a plant species or a group of similar species. Kamerplanter ships with 11 pre-built sequences, for example:

| Sequence | For | Example phase chain |
|--------|-----|---------------------|
| **Indoor Default Cycle** | Cannabis and similar indoor crops | Seedling → Vegetative → Flowering → Flushing → Ripening (harvest) |
| **Annual Harvest Crop** | Lettuce, herbs | Germination → Seedling → Vegetative → Ripening (harvest) → Senescence |
| **Standard Perennial** | Perennial ornamentals | Dormancy → Sprouting → Vegetative → Flowering → Senescence (repeats) |
| **Full Fruit Cycle Perennial** | Fruit trees with multi-year fruiting | Dormancy → Sprouting → Vegetative → Flowering → Fruiting → Ripening (harvest) → Senescence (repeats) |
| **Biennial with Vernalization** | Biennial vegetables (e.g. carrot, onion grown for seed) | Germination → Seedling → Vegetative → Dormancy (cold period) → Flowering → Ripening (harvest) |

<!-- Source: src/backend/app/migrations/seed_data/phase_sequences.yaml (phase_sequences) -->

For every phase, a sequence defines whether it is **recurring** (perennial plants go through the cycle again), whether it is a **terminal phase** (the sequence ends there), and whether **harvest is allowed** during it. Which sequence a plant species uses is part of the species' lifecycle configuration in the master data.

### A Species' Own Times {#eigene-zeiten-einer-art}

Several species share one sequence but do not need the same time. Radishes are ready after four weeks, Florence fennel only after twelve. For such species Kamerplanter ships their own phase durations and, for some, also states from when harvest is allowed. Progress, next phase date and the harvest hint in the garden plan follow them.

| Species | Harvest from (days after sowing) | Harvest phase ends by plan (day) | Phase you change to for it |
|---------|----------------------------------|----------------------------------|----------------------------|
| Radish | 28 | 35 | **Ripening** |
| Rocket | 28 | 58 | **Ripening** |
| Spinach | 35 | 65 | **Ripening** |
| Florence fennel | 84 | 105 | **Ripening** |
| Onion (from seed) | 120 | 138 | **Vegetative** |
| Kohlrabi | 49 | 84 | **Vegetative** |
| Beetroot | 55 | 125 | **Vegetative** |
| Carrot | 70 | 125 | **Vegetative** |
| Cabbage | 105 | 147 | **Vegetative** |
| Celery | 155 | 179 | **Vegetative** |
| Celeriac | 190 | 202 | **Vegetative** |

!!! warning "You make the phase change yourself"
    When the duration of a phase is over, Kamerplanter does **not** change the phase by itself. Progress is then at 100 % and the next phase date has been reached. The days in the table hold if you change every phase on its date; if you change later, the harvest hint moves with it.

    - **Radish, rocket, spinach, Florence fennel:** the harvest hint appears only when you set the plant to **Ripening**.
    - **Kohlrabi, beetroot, carrot, cabbage, onion, celery and celeriac:** it appears by itself in the middle of the **Vegetative** phase. It does not end by itself, only when you change the phase or remove the plant. So watch for woody bulbs and splitting heads yourself. Harvest onions as soon as the leaves fall over, and before you set them to **Dormancy**: there is no harvest hint there.

For the species whose harvest starts in the middle of the phase, the phase list of the species says, for example, "Harvest from day 14 of the phase". The days are averages; variety, weather and season shift them. You find the times of a species on its master data page in the lifecycle section. The sequence itself still shows the shared values. A species' own times cannot be changed in the interface.

**Estimated Harvest.** The plant detail page shows the first day you can expect to harvest. It counts from the start of the current phase and moves when you change the phase earlier or later.

- **Days remaining:** the harvest is still ahead.
- **Days overdue:** the date has passed, but the plant is not in its harvest phase yet. Check the plant and change the phase.
- **Ready for … days:** the harvest is open.

There is no date for plants you keep as perennials, after premature bolting, for species without a harvest and for removed plants. If a species has no phase sequence, Kamerplanter adds up all phase durations from the planting date.

The phase bar and the watering preview in the calendar and the phase table on the cultivar page show the same times.

!!! note "Activity plans that already exist"
    An **activity plan** that has already been generated keeps the old durations. It is not recalculated.

<!-- Source: spec/analysis/agrobiology-harvest-windows-research-3402.md; src/backend/app/migrations/seed_data/species.yaml (phase_entry_overrides) -->

<!-- diagram-source: derived from phase_sequences.yaml — indoor_default and perennial_standard sequence patterns -->
```mermaid
stateDiagram-v2
    [*] --> Seedling
    Seedling --> Vegetative
    Vegetative --> Flowering : Photoperiod change or manual
    Flowering --> Flushing
    Flushing --> Ripening : Harvest allowed
    Ripening --> [*]

    Vegetative --> Dormancy : Perennial sequence
    Dormancy --> Sprouting
    Sprouting --> Vegetative
```

!!! note "Not all phases apply to every plant"
    Herbs such as basil or lettuce do not go through a pronounced flowering phase the way resin-producing plants do. Which phases a species goes through is determined entirely by its assigned phase sequence — not all ten phase types occur in every sequence.

---

## Managing Phase Definitions and Sequences

Advanced users can create their own phase types and sequences, or review the existing ones:

- **Phase Definitions** (`/phasen/definitionen`): a list of all phase types with name, typical duration, watering interval, and stress tolerance. The ten built-in phase types are marked as "system" entries and cannot be deleted while they are used in a sequence. Add your own via **Create Definition**.
- **Phase Sequences** (`/phasen/ablaeufe`): a list of all phase sequences with cycle type (annual, biennial, perennial), number of phases, and total duration. In a sequence's detail view you add phases, reorder them ("Move up"/"Move down"), and set per phase whether it is a **terminal phase**, **recurring**, or **allows harvest**. For repeating sequences you also choose which phase the cycle restarts at after the terminal phase.

Both pages are available in the navigation under **Phases**. Since they edit fundamental system data, they are — like other master data areas — intended primarily for advanced users.

### Phase Definition Detail View {#phasendefinition-detailansicht}

Opening a single phase definition from the list serves two purposes at once: it is a reference for the phase itself (typical duration, watering interval, stress tolerance, description) **and** an operational view of your plants that are currently going through it. Alongside the core properties and the phase sequences that use this definition, the detail page shows two further lists:

- **Plants currently in this phase**: your active plants that are currently in this phase — with plant, species, location/slot, the "in phase since" date, and the days elapsed in phase. A counter next to the heading shows the total. Click a row to jump straight to that plant's detail page. If none of your plants are currently in this phase, a friendly message appears instead.
- **Species that traverse this phase**: all species from the global catalog whose phase sequence includes this phase — with scientific name, common name, and the phase's typical duration for that species. Click a row to go to that species' detail page. If no species are associated with the phase, a friendly message appears here too.

!!! tip "Two different views of the same phase"
    The first list answers "which of my plants need attention right now?", the second "which species go through this phase in general?". The two lists are independent of each other: the first shows only your own active plants, while the second shows the full, cross-tenant species catalog.

---

## Viewing the Current Phase of a Plant

1. Navigate to **Plants** and open a plant by clicking its name.
2. The detail page shows the current phase with a colored chip at the top.
3. The **Growth Phases** tab shows the complete phase history with the date of each transition.

---

## Automatic Phase Transitions

Kamerplanter changes the phase by itself in one case only: for **perennial plants**, with the course of the season. When winter dormancy begins at the site, the plant moves into its rest phase, provided its sequence has one. In early spring its cycle starts again, with the first growing phase after the rest. The check runs once a day; your operator can switch it off.

**You make every other change yourself** (see below). When the duration of a phase is over, Kamerplanter only shows that the next phase is due: progress is at 100 % and the next phase date has been reached. The plant stays in its phase until you change it.

!!! warning "Not yet implemented"
    These triggers are prepared but do not move any plant yet:

    - **Time:** the phase will change after a defined number of days.
    - **Day length:** flowering will start once the day length drops below (short-day plants) or rises above (long-day plants) the threshold of the species. Indoors the day length will come from the location's light schedule, outdoors from the site's GPS coordinates (see [Locations and Substrates](locations-substrates.md)).
    - **Cold:** biennial plants will move from dormancy to flowering after enough cold days.

    Species with indeterminate growth such as tomato, pepper and cucumber will be exempt: they stay in their permanently productive phase. <!-- REQ-003 E1/E2/E4 -->

---

## Triggering a Phase Transition Manually

You can trigger a phase transition manually at any time, for example, if you want to move a plant earlier or later than the system suggests, based on your own observation.

### Step 1: Open the Plant

Navigate to your plant and open the **Growth Phases** tab.

### Step 2: Trigger the Phase Transition

Click **Change Phase** (or the specific phase name, e.g. "Switch to Flowering"). A confirmation dialog appears.

### Step 3: Enter Details

In the dialog you can optionally enter:

- **Transition date**: Today by default, but can be set in the past
- **Notes**: Observations accompanying the transition (e.g. "First flower sites visible")

### Step 4: Confirm

Click **Save**. The phase changes immediately. Recommendations in the app adjust automatically.

!!! warning "Phase transitions are irreversible"
    Once a plant has moved to the next phase, this transition cannot be undone. Check carefully whether the plant is genuinely ready before confirming. Only the last phase change of a whole planting run can be [undone by a lead for 24 hours](planting-runs.md#undo-phase-change).

---

## Batch Phase Transition for Entire Groups

If a plant belongs to an active planting run, it shares its phase with all other plants in that run — the phase is tracked at the run level, not per individual plant. A phase change therefore always affects **all** plants in the run at once; there is no option to select individual plants for a batch transition.

1. Open the relevant **Planting Run** under **Runs**.
2. Click **Batch Phase Change**.
3. Select the target phase (e.g. "Vegetative" → "Flowering").
4. Confirm — all plants in the run transition together. A plant that has bolted prematurely stays on "Bolting", and a plant that is already further along stays on its phase.

More information: [Planting Runs](planting-runs.md)

### Why plants in a run can't be transitioned individually

The run and the individual plant should not drift apart. That is why the phase change belongs to the run as long as a plant is part of an active run. If you want to develop a plant independently of the group, detach it from the run first (see [Detaching Individual Plants from a Run](planting-runs.md#detaching-individual-plants-from-a-run)) and then change its phase individually.

If you try it on the individual plant anyway, Kamerplanter refuses the change and shows you the way to the run. This also applies to a forced correction. When you detach the plant, it takes over the phase of the run, unless it is already further along: then it keeps its own.

**Exception: premature bolting.** You always record it on the individual plant. The plant keeps "Bolting" when the run moves on, and also when you detach it. <!-- REQ-003 §3 1a -->

Once the run is in "Harvesting", completed or cancelled, you change the phase on the individual plant again.

!!! note "Automatic transitions act on the individual plant"
    An [automatic phase transition](#automatic-phase-transitions) moves the plant, not its run. The plant can get ahead of its run this way. When the run changes phase after that, the plant stays on its phase until the run has caught up.

---

## Phase Profiles and Recommendations

Each phase has its own resource profile. When you open the detail view of a phase (tab **Growth Phases** → click a phase), you see the target values:

On a plant's page, the **Phases** tab shows the climate and nutrient targets of its current phase. They come from the catalogue of the species; you can change the climate and light targets for your garden. If the catalogue has no value for the phase, the page says so.

### Set Your Own Targets {#eigene-ziele}

If your experience with a species is different, set your own climate and light targets. <!-- REQ-003 §3a, #3460 -->

1. Open a plant of the species and the **Phases** tab.
2. On the **Climate and light** card, choose **Change targets**. You need the role grower or lead for this.
3. Enter only the values you want to change. Fields you leave empty keep following the catalogue.
4. Save.

Your values apply in your garden to **all plants of this species in this phase**, not only to the one. The catalogue and other gardens do not change. Every value of yours is marked **Your own value**, with the catalogue value next to it.

The dialog shows light intensity (PPFD), VPD and CO₂ from the experience level expert. On the other levels, show them with **Show all fields**.

**Reset:** the arrow icon in a field resets one value, **Reset all to the catalogue** resets all of them. After that, the current catalogue value applies.

You should know these rules:

- The night must be cooler than the day. Otherwise Kamerplanter does not save the values and names both temperatures.
- A value far from the catalogue applies anyway. You see a note.
- Your own VPD target applies even if temperature and humidity do not match it. The note names the humidity that does.
- If you change only the day temperature or humidity, Kamerplanter calculates the VPD from them. If it is lower than the target in the catalogue, the calculated value applies, because air that is too dry does more harm than air that is too humid.
- If a phase needs no VPD target, switch on **No VPD target**.

Your own hours of light also count for the [Tent rules](garden-plan.md) in the garden plan.

If the species no longer has a phase, your values for it have no effect. You find them on the page of the species in the **Lifecycle Configuration** tab under **Your own targets without a phase** and can remove them there.

### VPD Target (Vapor Pressure Deficit)

The Vapor Pressure Deficit (VPD) describes how strongly the air draws moisture from the leaves. Too high causes drought stress; too low promotes mould.

| Phase | VPD Target |
|-------|-----------|
| Germination / Seedling | 0.4–0.8 kPa |
| Vegetative | 0.8–1.2 kPa |
| Flowering | 1.0–1.5 kPa |

### Photoperiod {#photoperiode}

The day length (hours of light per day) controls the transition to flowering in many plants.

Next to the photoperiod, the profile shows where the value comes from:

- **from the species profile or entered**: the value is in the species profile, or someone entered it in the profile.
- **generated from the phase template**: Kamerplanter took it from a general template that is the same for every species (for example 18 hours for the vegetative phase, 12 hours for flowering).
- **default value**: nobody chose it; the fallback of 18 hours applies.
- **origin unknown**: the profile dates from before Kamerplanter recorded the origin. At the next start, profiles whose light duration a species profile names get the origin "from the species profile".

Only a value **from the species profile or entered** counts for the hint about different light needs in a tent (see [Tent rules](garden-plan.md)). When you save the profile with **Edit**, the light duration counts as entered, even if you do not change it. Check it before you save.

| Phase | Typical Photoperiod (short-day plants) |
|-------|---------------------------------------|
| Vegetative | 18/6 (18 h light, 6 h dark) |
| Flower induction | 12/12 (12 h light, 12 h dark) |

!!! tip "Inducing flowering"
    Change the light and set the plant to **Flowering** yourself. Kamerplanter does not yet recognise the changed day length by itself (see [Automatic Phase Transitions](#automatic-phase-transitions)).

### Watering Volume per Phase {#watering-volume-per-phase}

The recommended watering volume on the plant detail page automatically adapts to the current phase:

- **Germination and seedling**: frequent but low volume per watering — the young root system cannot yet handle large amounts.
- **Flowering and flushing**: elevated volume.
- **Dormancy (winter rest)**: minimal water, just enough to keep the substrate from drying out completely.
- **Dry storage** (e.g. resting bulbs/tubers): no watering at all.

Flushing and dormancy are additionally flagged with the chip "**Water only — no feed**": the plant is still watered in these phases, but not fertilized — during a flush to wash residual salts out of the substrate before harvest, during dormancy because growth has paused.

Two further factors affect the suggested volume:

- The plant species' **waterlogging tolerance** caps the volume — a waterlogging-sensitive species is suggested less, a tolerant one somewhat more.
- A **live soil-moisture sensor** configured at the plant's location (see [Sensors](sensors.md)) automatically reduces the suggested volume when the root zone is already wet; a hint on the detail page indicates this.

!!! warning "Not yet implemented"
    An additional, evapotranspiration-based adjustment of this recommendation from live weather data is prepared as an extension point, but does not yet draw on real weather data. <!-- REQ-037 -->

### NPK Profile (Nutrient Ratio) {#npk-profile}

The nitrogen-phosphorus-potassium ratio changes across phases:

- **Vegetative**: High nitrogen (N) for leaf growth
- **Flowering**: Less nitrogen, more phosphorus (P) and potassium (K)
- **Late flowering**: Minimal nitrogen, high PK share
- **Flushing and dormancy**: no feed at all (NPK 0:0:0) — the phase's nutrient view shows the chip "**No feed (flush / rest phase)**" for this.

Each phase also has a target pH stored for the nutrient solution. The pH value affects how well individual micronutrients (iron, manganese, zinc, copper, boron) can be taken up by the plant: outside an optimal window of pH 6.0–6.5, these micronutrients increasingly lock out (chlorosis risk — pale, yellowish leaf veins), while molybdenum behaves the other way round and becomes more available as pH rises. If a phase's target pH falls outside this window, Kamerplanter shows this in the phase's nutrient view (tab **Growth Phases** → click a phase) as the warning "**Micronutrients locked out (pH lockout)**" with a plain-language explanation. <!-- REQ-003 E8 -->

### Distinguishing Planned from Premature Bolting {#vorzeitiges-schossen}

Bolting means that the flower stalk elongates and leaves, roots or heads lose their market quality. Heat, long days or a cold stimulus can trigger it much earlier than planned — the harvest window is then over. Kamerplanter distinguishes this premature bolting from planned bolting, that is, the regular flowering of biennial crops in their second growing season.

**Kamerplanter does not detect premature bolting itself.** Neither day length nor temperature nor time in the ground moves a plant into this phase automatically. When you see a plant bolting, you record it through a phase change.

For this, the **Phase Transition** dialog offers "Bolting (premature)", set apart below the other phases. The entry appears only for these species, and only while the plant is in one of the listed phases:

<!-- Quelle: src/backend/app/migrations/seed_data/species.yaml -->

| Species | Offered in phase |
|---------|------------------|
| Spinach, lettuce, radish, coriander, rocket, Florence fennel | Vegetative and Ripening |
| Beetroot, celery, celeriac, onion, carrot, kohlrabi, cabbage | Vegetative |

How to record it:

1. Open the plant and click **Phase Transition**.
2. Under **Target Phase**, choose "Bolting (premature)" and click **Confirm**.
3. End the plant with **Remove Plant** once you clear it. If you choose **Died (loss)** there, **Bolting** is already entered as the loss cause; you can change it. If you still harvested something, choose **Harvested** instead.

!!! warning "No further phase change leads out of \"Bolting\""
    This choice ends the harvest window. Afterwards the dialog offers no target phase and no correction either — so check the plant first.

You always record premature bolting on the individual plant, even if it belongs to a planting run. If you detach it later, it stays on "Bolting". The phase change of the whole run does not offer premature bolting. "Bolting" is not available when you create a plant either: create it in the phase before and change the phase afterwards.

!!! note "Partially available: flagging premature transitions"
    Kamerplanter records the premature transition in the phase history and derives the suggestion in the **Remove Plant** dialog from it. A dedicated indicator in the phase-history view of the UI (e.g. a hint chip) does not exist yet. <!-- REQ-003 E6 -->

---

## Perennial Plants: Dormancy and Seasonal Cycles

Perennial plants (houseplants, berry bushes, fruit trees) use a recurring phase sequence instead of a single lifecycle ending in harvest — they go through dormancy, sprouting, growth, and flowering in a yearly loop.

### Activating the Dormancy Phase

1. Open the plant and navigate to **Growth Phases**.
2. Click **Enter Dormancy** (visible for perennial plants).
3. Confirm the start date of the rest phase.

During dormancy:
- Fertilization recommendations are suspended
- There are no fertilizing reminders; Kamerplanter still reminds you to water unless the winter care rules it out (see [Reminders in Rest Phases](care-reminders.md#erinnerungen-in-ruhephasen))
- Seasonal tasks appear (e.g. "Apply winter protection")

### Returning from Dormancy

Click **Resume Growth**. Kamerplanter resets the cycle to the vegetative phase (or sprouting, depending on the assigned sequence) and reactivates all recommendations.

---

## Botanical Life Cycle vs. Cultivation Cycle Type {#botanischer-lebenszyklus-vs-anbau-zyklustyp}

Some plant species are botanically perennial but are treated like annuals in practical cultivation — the best-known example is the tomato: botanically a long-lived perennial, it is almost always discarded after one season instead of overwintered in temperate climates, because of its frost sensitivity.

For this, Kamerplanter distinguishes two fields in a species' lifecycle configuration (species detail page → **Lifecycle Configuration** tab):

- **Cycle Type** (`cycle_type`) — the species' **botanical** life cycle: Annual, Biennial, or Perennial.
- **Cultivation Cycle Type** (`cultivation_cycle_type`) — how the species is **actually cultivated** in Kamerplanter. If left empty, cultivation automatically follows the botanical cycle type; set differently, it captures cases like the tomato.

### The "Grown as an annual" Hint

When the cultivation cycle type differs from the botanical cycle type — specifically: the species is cultivated as "Annual" even though its cycle type is not "Annual" — Kamerplanter automatically displays the info chip **"Grown as an annual"** in the **Lifecycle Configuration** tab, directly below the two cycle-type fields.

!!! example "Example: Tomato"
    Tomato is botanically perennial but is almost always cultivated as an annual in practice (frost-tender, usually not overwintered). Kamerplanter therefore shows the "Grown as an annual" chip for the tomato.

!!! note "Purely informational, not editable"
    The chip is a derived hint computed solely from **Cycle Type** and **Cultivation Cycle Type** — it can't be clicked or edited itself, and it is visible regardless of your experience level whenever the mismatch applies. To make the hint disappear, change one of the two underlying fields instead. <!-- REQ-001 / REQ-003 -->

---

## Monocarpic Plants: Flowering Once and Automatic Pup Continuation {#monokarpische-pflanzen}

!!! warning "Not yet implemented"
    The pup will only be created on an automatic change into the final flowering phase, and there is none yet (see [Automatic Phase Transitions](#automatic-phase-transitions)). If you set the phase yourself, no pup is created. Until then, create the offset by hand. The following section describes the planned behaviour.

Some plant species are **monocarpic**: they flower exactly once in their lifetime and then die — well-known examples include many agaves, bromeliads, and guzmanias. In a species' lifecycle configuration this is recorded as the reproductive strategy **"Monocarpic (flowers once)"**, as opposed to **"Polycarpic (flowers repeatedly)"** for plants that flower repeatedly over several years.

For monocarpic species, Kamerplanter does **not** represent continuation of the crop as a new cycle of the same plant, but through a separate successor plant: as soon as a monocarpic mother plant automatically transitions into its final flowering phase (flowering, fruiting, or ripening — depending on how its phase sequence ends), Kamerplanter automatically creates exactly one new plant instance, the **pup** (the clonal offset), and links it to the mother plant.

!!! note "Not a cycle restart"
    The mother plant is **not** reset and does not start a new cultivation cycle — it senesces in place and keeps its previous location and slot until it is removed (see [Removing a Plant](#pflanze-entfernen)). Continuation of the crop happens exclusively through the newly created pup.

When automatically created, the pup inherits:

- the tenant, plant species, and cultivar of the mother plant
- the mother plant's location — but **no** fixed slot, because the mother plant keeps occupying its slot while it senesces
- the date of the automatic transition as its planting date

It starts in the **pup establishment** phase, if the species' phase sequence defines one — otherwise in the first phase of the sequence.

For this reason, the pup's detail view shows an ancestry link **"Descended from …"** that leads to the mother plant.

!!! tip "Re-evaluation does not create a second pup"
    If the automatic transition is re-evaluated for the same mother plant, Kamerplanter does not create a second pup or a duplicate ancestry link.

More on propagation history and the other (manual) propagation methods: [Propagation Management — Automatic Pup Continuation for Monocarpic Plants](propagation.md#automatische-kindel-fortfuehrung). <!-- REQ-003 D10 / REQ-017 -->

---

## Removing a Plant: Recording the Ending Type and Loss Cause {#pflanze-entfernen}

When a plant reaches the end of its lifecycle — whether through harvest, natural senescence, or an unexpected loss — you remove it via the **Remove Plant** button on its detail page. You can optionally record **how** the lifecycle ended. <!-- REQ-003 E5 -->

### Step 1: Open the Detail Page

Navigate to **Plants → Plant Instances** and open the relevant plant.

### Step 2: Open the Removal Dialog

Click **Remove Plant**. A dialog asks how the plant's lifecycle ended.

### Step 3: Choose the Ending Type (Optional)

| Ending Type | Meaning |
|--------------|-----------|
| Unspecified (just remove) | The plant is removed without classification (previous behaviour) |
| Harvested | Planned end after harvest |
| Senesced (natural end) | Planned end at the natural end of the cycle |
| Died (loss) | Unplanned loss — additionally asks for the loss cause |
| Cancelled | You deliberately end the crop early |

!!! tip "The classification is optional"
    You can confirm the dialog without a selection — the plant is then simply marked as removed, as before, without recording an ending type.

### Step 4: Provide a Cause for "Died"

If you select **Died (loss)**, you must also select a loss cause before you can confirm:

| Loss Cause | Example |
|----------------|---------|
| Disease | Fungal infection, root rot |
| Pest infestation | Spider mites, aphids |
| Frost | Unexpected cold snap |
| Heat | Heat stress, sunburn |
| Drought | Watered too infrequently |
| Waterlogging | Substrate permanently too wet |
| Neglect | Extended absence without cover |
| Mechanical damage | Broken, bent over |
| Bolting | Lettuce or spinach ran to flower prematurely |
| Unknown | Cause can no longer be determined |

If you recorded "Bolting (premature)" for the plant before (see [Distinguishing planned and premature bolting](#vorzeitiges-schossen)), **Bolting** is already pre-filled. <!-- REQ-003 E6 -->

### Step 4a: Say where the cause sat {#ursache-wo}

Along with the cause, the dialog records **where** it sat — on the leaves and shoots or in the soil. This will in future decide whether you can safely replant in the same spot. <!-- REQ-003 E5, REQ-053 §11.3a -->

| Cause | What the dialog does |
|-------|----------------------|
| Frost, neglect, bolting | Pre-fills **Abiotic** — no further question |
| Mechanical damage | Pre-fills **Mechanical damage** |
| Heat, drought, waterlogging | Pre-fills **Abiotic** and asks the wilt question (see below) |
| Disease | You must choose **Foliar disease** or **Soil-borne disease** |
| Pest infestation | You must choose **Pest on leaves or shoots** or **Soil pest** |
| Unknown | Pre-fills **Unknown**; you can choose any class |

**The wilt question:** For heat, drought and waterlogging — and for "Unknown" on nightshades, brassicas, cucurbits and the rose family — the dialog asks: "Did the plant wilt despite moist soil, or were the vessels in the stem or the roots brown?" If you answer **Yes**, Kamerplanter records a **soil-borne disease**, because Verticillium wilt, for example, can be behind such a picture.

**Naming the pathogen (optional):** For a soil pest or a soil-borne disease you can pick the pathogen from the soil-hazard list — for example clubroot, cyst nematodes or Verticillium wilt. Juglone (walnut) is not on it: it is no pathogen of the plant, you record it at the bed. If you know for sure, tick **The pathogen is confirmed** and choose who confirmed it: **Lab test**, **Plant protection advice** or **Unmistakable symptoms** (such as clubroot galls).

!!! info "A soil hazard on the bed only on your confirmation"
    A named pathogen is stored on the plant. If it is confirmed and the plant stood in a bed, Kamerplanter asks you after the removal whether the bed should take it over as a soil hazard; only **Take into the bed** records it. An unconfirmed suspicion and juglone are never taken over. If the plant stood in hydroponics, you get the hint to clean and disinfect the system instead. More under [Soil hazards of a bed](locations-substrates.md#soil-hazards-of-a-bed). <!-- REQ-053 §11.3a Nr. 5 -->

!!! warning "Not yet implemented"
    The replant hint will in future follow the cause class and warn specifically about a soil-borne cause. Until then it follows the loss cause only: when you replant the same plant family in the same spot, Kamerplanter warns you after a disease or pest loss — whether you chose leaves or soil — and not after bolting or the other abiotic causes.

Plants removed before this extension and plants you end with **Clear bed** have no class; for them only the loss cause counts, as before.

!!! note "The current growth phase is frozen"
    Classifying a plant as "Died" freezes its current growth phase: the open phase-history entry is closed, but **no** automatic transition into a senescence phase happens. This keeps it visible which phase the loss actually occurred in — an important basis for the [loss-cause analysis](#ueberlebensrate-verlustursachen) below.

### Step 5: Confirm

Click **Remove Plant**. Open tasks and care reminders for this plant are automatically removed from the queue; already completed or skipped tasks remain as history. <!-- REQ-022 -->

!!! warning "Cannot be undone"
    A removed plant cannot be reactivated, and the chosen ending type/loss cause cannot be edited afterwards. Double-check the classification before confirming.

---

## Survival Rate and Loss-Cause Analysis {#ueberlebensrate-verlustursachen}

On the **Plants → Plant Instances** overview page, Kamerplanter shows a summary analysis of all recorded plants as soon as at least one plant exists: the **survival rate** — the share of all plants that did **not** end as an unplanned loss — plus a breakdown by ending type, growth phase, and loss cause. <!-- REQ-003 G1 -->

!!! note "What counts as \"survived\"?"
    Harvested, naturally senesced, and cancelled plants count as survived, as do all still-growing plants — only a plant with the ending type "Died (loss)" counts as a failure. This definition cannot be changed in the current version.

The analysis shows the same data twice, so it is usable even without the chart:

- **Table**: total count, active plants, survived plants and losses, plus a breakdown by ending type, growth phase, and loss cause.
- **Bar chart**: losses visualised, toggleable between **By Phase** (which growth phase has the most losses?) and **By Cause** (which cause drives the most losses?).

!!! example "Example"
    If the "By Phase" analysis shows a clear spike at "Seedling", that points to a systematic problem in the early establishment phase — e.g. substrate that is too dry or too wet right after transplanting.

Plants without an ending type set (simply removed, without classification) still count towards **Total** and **Active/Survived**, but do not appear in the breakdowns by ending type or cause.

<!-- Source: src/backend/app/domain/models/survival_stats.py, src/frontend/src/pages/pflanzen/SurvivalStatsPanel.tsx, src/frontend/src/pages/pflanzen/TerminationDialog.tsx -->

---

## Frequently Asked Questions

??? question "What happens if I trigger the phase transition too early?"
    Recommendations adapt to the new phase immediately. Since transitions cannot be reversed it is worth being patient and observing the plant carefully. Notes on the transition help with later analysis.

??? question "Can I define custom phases?"
    Yes. Under **Phases → Phase Definitions** (`/phasen/definitionen`) you create your own phase types, and under **Phases → Phase Sequences** (`/phasen/ablaeufe`) you combine them into a custom sequence for one or more species.

??? question "Does Kamerplanter show when a plant is ready to harvest?"
    The plant detail page names under **Estimated Harvest** the day on which the harvest starts according to the usual phase durations. Whether the plant is really ripe is for you to observe: you record ripeness observations (e.g. trichome colour, pistil colour, estimated days to harvest) — the app collects these in the plant's ripeness history as a decision aid. The final decision is yours. More information: [Harvest](harvest.md).

??? question "What is the difference between flushing and dormancy?"
    **Flushing** is a pre-harvest phase where nutrient supply is reduced before the plant is harvested. **Dormancy** is the natural rest phase of perennial plants in winter. Both are distinct phase types and are mutually exclusive within a sequence.

??? question "Can I change the ending type or loss cause afterwards?"
    No. The classification happens once, in the removal dialog when you remove the plant, and cannot be edited afterwards.

??? question "My agave has started flowering — do I need to create an offset myself?"
    Yes, for now. Kamerplanter does not create a pup yet when you change the phase yourself. Details: [Monocarpic Plants](#monokarpische-pflanzen).

---

## See Also

- [Master Data: Plant Species](plant-management.md)
- [Fertilization](fertilization.md)
- [Harvest](harvest.md)
- [Planting Runs](planting-runs.md)
- [Watering Log](watering-log.md#suggested-watering-volume) — suggested watering volume
- [Guides: Nutrient Mixing](../guides/nutrient-mixing.md#flush-rest-phases-no-feed) — flush/rest phases with no feed
- [Propagation Management](propagation.md)
- [What works offline](garden-plan.md#what-works-offline) — phase changes are locked without a connection
