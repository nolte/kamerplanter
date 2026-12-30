/**
 * The only species field harvestability depends on, declared structurally so a
 * full {@link import('@/api/types').Species} can be passed straight in.
 *
 * `allows_harvest` is typed as a required `boolean` on `Species`, but the wire
 * is a tri-state: the backend model defaults it to `True`
 * (`app/domain/models/species.py`), and a record written before the field
 * existed — or projected by an older API — can arrive without it. Admitting
 * `undefined`/`null` here is what makes that third state *decidable* instead of
 * accidental (see {@link plantCanBeHarvested}).
 */
export interface HarvestabilitySpecies {
  allows_harvest?: boolean | null;
}

/**
 * Can this plant ever be harvested at all? (REQ-007, issue #963)
 *
 * The plant-instance detail page used to answer this question twice, with two
 * different answers: the estimated-harvest-date row declined to predict a date
 * for a *Dracaena reflexa*, while the harvest-readiness panel 930 lines below it
 * offered to assess that same never-arriving harvest's ripeness — trichomes and
 * Brix on a houseplant. The date now comes from the backend, which asks the same
 * species field (`PhaseService._yields_a_harvest`); this predicate decides the panel.
 *
 * **Deliberately fail-open.** An unknown answer renders the harvest UI:
 *
 * - `allows_harvest` defaults to `True` on the domain model, so a species that
 *   was imported (REQ-012) or enriched (REQ-011) without a curated value *means*
 *   "harvestable", not "unknown". Treating an absent field as `false` would
 *   invent a suppression the data never asked for.
 * - The two errors are not equally expensive. Showing a readiness panel on an
 *   ornamental is noise. Hiding it on a real crop removes the only route in the
 *   application to record a ripeness observation — `ObservationCreateDialog` is
 *   reachable from nowhere else (#818) — so a fail-closed guard would silently
 *   amputate a feature rather than merely clutter a page.
 * - There is no flicker to trade against: `PlantInstanceDetailPage` gates its
 *   whole body on a page-level `loading` flag, and its loader awaits the species
 *   request before clearing it. By the time the panel renders, `species`
 *   is resolved or definitively absent — never "still in flight". A `null`
 *   species here therefore means "this plant has no species record", not "wait".
 *
 * The species axis alone decides it. The phase-level axes (`has_harvest_phase`,
 * `GrowthPhase.allows_harvest`) are *not* consulted, on purpose: a crop whose
 * lifecycle is incomplete or unassigned would otherwise lose its readiness panel,
 * and a ripeness assessment — unlike a harvest *date* — needs no phase durations
 * to be meaningful.
 */
export function plantCanBeHarvested(species: HarvestabilitySpecies | null | undefined): boolean {
  return species?.allows_harvest !== false;
}
