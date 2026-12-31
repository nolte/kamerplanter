<!-- VENDORED COPY, DO NOT EDIT: a hand edit fails the pre-commit hook `plant-data-rules`.
     Source: https://github.com/nolte/kamerplanter-goose @ 47b9330273590330d3dd324d618ab4fd6daa2867
     Licence: MIT, see LICENSE in this directory. How to change or update: README.md. -->

<!-- From spec/process/pest-pressure-assessment/en.md -->

## The falsification tests

Applied in order. Each one can only reject a candidate, never confirm it. A candidate surviving all four is *not contradicted*, which is a weaker statement than *identified*, and the output must not blur them.

### 1. Feeding mode against damage signature

The sharpest test, and the one that catches the most confident errors:

| Feeding mode | Organisms | Signature | Excluded |
|--------------|-----------|-----------|----------|
| Phloem-sucking with honeydew | aphids, whitefly, scale, mealybug | sticky honeydew, sooty mould, curled shoot tips, visible colonies | — |
| Cell-sucking without honeydew | spider mites, thrips | stippling, silvering, bronzing, webbing (mites), black frass specks (thrips) | **Honeydew. A record pairing mites or thrips with honeydew is wrong** |
| Chewing | caterpillars, flea beetles, beetles, slugs | hole and margin feeding, frass, slime trails | Sucking damage of any kind |
| Root and substrate | fungus gnat larvae, nematodes | wilting, root damage; above ground non-specific | A specific above-ground signature |

### 2. Taxon against `pest_type`

Mites and spiders are `arachnid`, insects `insect`, slugs and snails `gastropod`, roundworms `nematode`, vertebrates `mammal`. A spider mite recorded as `insect` is a catalogue defect and a finding in its own right — report it, do not silently correct it, and do not let it change the identification.

A family- or superfamily-rank `scientific_name` (`Aphididae`, `Sciaridae`, `Coccoidea`) is deliberate, not an error, as long as `common_name` and `pest_type` stay consistent with the rank.

### 3. Development against the recorded temperature window

`lifecycle_days` is a generation time at the recorded optimum, and the two have to be consistent with each other and with the observation's timeline. An infestation that escalated in a week is inconsistent with a candidate whose generation takes a month, at any temperature. Orders of magnitude are what this test resolves; it does not support arithmetic on a single reading.

Where the site's actual temperature is far from `optimal_temp_min`–`optimal_temp_max`, development is slower than the record implies, and a rapid escalation makes the candidate less likely rather than more.

### 4. Situation

Whether the organism can be where the plant is. A greenhouse whitefly on an indoor foliage plant is ordinary; a slug on a windowsill is not. Season and overwintering matter outdoors and almost not at all in a heated room.

**This test runs on tier 5 for pests.** The record carries no host range and no humidity ecology, so the answer comes from general knowledge of the taxon and is labelled accordingly. For diseases it runs on tier 2, because `environmental_triggers` is recorded — and the difference between the two is worth stating in the output rather than smoothing over.

## From identification to control

Once a candidate survives, the control side is better served by the record than the identification was.

**Beneficials.** `beneficials[].preys_on` states what each natural enemy actually takes. Check the named enemy against the identified pest rather than trusting the association: measured, the beneficials attached to `Tetranychus urticae` lead with `Coccinellidae`, which is a generalist aphid predator and not the specialist a mite infestation calls for. An enemy that does not list the pest in `preys_on` is a finding.

Indoor and outdoor differ in kind here, not degree: under glass or in a tent, beneficials are *introduced* deliberately and the question is which species and when; outdoors they are *encouraged and conserved*, and a release recommendation is usually the wrong shape of advice.

**Treatments.** `treatment_type` and `application_method` place a measure in the IPM hierarchy — cultural and physical before biological, biological before chemical. A recommendation that opens with a chemical, without stating why the earlier tiers are exhausted or unavailable, is incomplete regardless of whether the chemical works.

`safety_interval_days` is the pre-harvest Karenz and is checked against the plant, not quoted in the abstract. When `allows_harvest` is true and a harvest is near, a treatment whose interval exceeds the remaining time is excluded, and saying so is the recommendation.

Two measures sharing an active ingredient or a mode of action must not be recommended in sequence as if they were alternatives; that is how resistance is selected for. Where `active_ingredient` is `null`, the mode of action is unknown from the record and the rotation claim cannot be made.

**Contraindications are not recorded.** No field pairs a treatment with one it conflicts with, so the classic conflict — a broad-spectrum insecticide applied after a beneficial release, wiping out the release — has to be reasoned rather than looked up, and stated as tier 5.
