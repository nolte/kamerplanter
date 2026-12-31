<!-- VENDORED COPY, DO NOT EDIT: a hand edit fails the pre-commit hook `plant-data-rules`.
     Source: https://github.com/nolte/kamerplanter-goose @ 47b9330273590330d3dd324d618ab4fd6daa2867
     Licence: MIT, see LICENSE in this directory. How to change or update: README.md. -->

<!-- From spec/process/species-baseline-verification/en.md -->

## The source hierarchy and the three-source rule

**No botanical value may be asserted from recall.** Every claim about germination, timing, dormancy, hardiness or toxicity is either read from the record — and labelled as such — or researched and cited.

A correction requires **three independent sources in agreement**. Independent means not quoting one another; three pages repeating one nursery's catalogue text are one source.

| Rank | Source type | Reliability |
|------|-------------|-------------|
| 1 | University horticulture institutes, agricultural chambers and extension services, RHS, ISTA | Highest |
| 2 | Horticultural reference works and botanical encyclopaedias — Missouri Botanical Garden, PFAF, POWO/WCVP for taxonomy, FAO for salt tolerance | High |
| 3 | Seed houses and nurseries, for sowing and harvest timing specifically | High for timing |
| 4 | Gardening portals with an editorial desk | Medium |
| 5 | Forums and community posts | Low; supporting only |

**Never sufficient alone:** Wikipedia, AI-generated text, unattributed blog posts, or any page whose only content is a citation of another source.

Search in at least two phrasings — scientific and common name, and where the plant is grown in Central Europe, German and English — because a single phrasing selects a single publishing tradition.

## Confidence, and what each level licenses

| Level | Meaning | Licenses |
|-------|---------|----------|
| **Established** | Three or more independent sources agree | A proposed correction, with sources attached |
| **Probable** | Two sources agree, or three with minor divergence | A finding. The recorded value stands |
| **Uncertain** | Sources conflict, or only one was found | A finding naming the conflict. The recorded value stands |
| **Unverifiable** | No usable source | A gap, named. The recorded value stands |

The asymmetry is deliberate and load-bearing: only the top level moves anything. Everything below it is reported. **A run that finds twelve doubtful values and proposes no correction has done its job**, and a run that "improves" a value at *probable* has not.

## The plausibility checks

Run against what the record actually carries. A check whose field is absent is reported as not run, never as passed.

### Seed and germination

- `germination_temp_min_c` < `germination_temp_max_c`, and the range fits the species rather than a default. Cold germinators sit near 2–10 °C, warm ones near 20–30 °C; a catalogue where every species reads 20–25 °C has a default, not data.
- `sowing_depth_cm` against `light_germination`. **A light germinator is pressed onto the surface, not buried** — `light_germination: light` with a `sowing_depth_cm` of 1 is a contradiction the schema permits and the seed does not survive. Measured, `Allium porrum` reads `dark` at 1.0 cm, which is consistent.
- `light_germination` against seed size: fine-seeded species tend to need light, large-seeded ones darkness.
- `pretreatment[]` against origin. Cold stratification belongs to temperate woody and cold-germinating species; scarification to hard-coated seeds; soaking to slow imbibers. **Stratification on a tropical species is a finding**, not a nicety.
- `seed_viability_years` and `days_to_germination` consistent with each other and with the temperature range.

### Climate and habitat

- `frost_sensitivity` against `hardiness_zones` and `native_habitat`. Measured, `Spathiphyllum wallisii` reads `sensitive` with zones `10b`–`11a` and a Central American habitat — internally consistent. `Allium porrum` reads `hardy` across ten zones. A `hardy` rating on a species whose zones start at 10 is the contradiction to look for.
- `base_temp_gdd` against the same: measured 5.0 for leek, 15.0 for the peace lily. A tropical species with a temperate base temperature will accumulate growth degree days that never happened.

### Timing

- Bloom before harvest for a fruiting species; the two overlapping is normal for a leaf or cut-and-come-again crop and suspicious for a fruit.
- Each entry in `growing_periods[]` internally coherent, and the top-level months equal to their union.
- `direct_sow_months` and `sowing_indoor_weeks_before_last_frost` consistent with `frost.last_frost_date` and `frost.eisheilige_date` from the instance's own calendar.
- `allows_harvest` against `growth_habit` and the presence of `harvest_months`.

### Cross-field

A field may be plausible alone and impossible in company. The pairs worth checking explicitly: seed profile present but no sowing months; harvest months present with `allows_harvest: false`; cultivar `days_to_maturity` incompatible with the species' own sowing-to-harvest span; `compatible_companions` scored high for a species that cannot share the same site conditions.

`compatible_companions` concerns planting decisions. It is not evidence about the plant's own physiology and must not be carried into one.

## Resolving the lifecycle

Where the cycle is not recorded, it is established in this order, and the order matters because each step can settle the question without the next:

1. **The instance's own assignment.** The plant's `current_phase` against `list_phase_definitions` — a plant assigned `dormancy` is being treated as perennial by the system, whatever the species record implies.
2. **`growing_periods[]` and the month fields.** Sowing and harvest inside one calendar year with no dormancy indicates an annual; a bloom window in the year after sowing indicates a biennial; recurring bloom and harvest with a dormancy phase indicates a perennial.
3. **`list_overwintering_profiles`** for the plant, remembering that an `auto_generated` profile corroborates and does not establish.
4. **Researched, under the three-source rule**, where the record is silent or self-contradictory.

**State the botanical cycle and the cultivated one separately whenever they differ.** Onion and leek are botanically biennial and grown as annual vegetables; recording only one of the two produces a wrong answer to half the questions asked of it. This is the single most common divergence in an edible catalogue and the reason the field cannot simply be copied from a botanical reference.
