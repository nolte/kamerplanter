import { describe, it, expect } from 'vitest';
import { plantCanBeHarvested, type HarvestabilitySpecies } from '@/pages/pflanzen/harvestability';

/**
 * Unit tests for the shared harvestability predicate (issue #963).
 *
 * These pin the *decision* — above all the fail-open answer to an unknown
 * `allows_harvest` — independently of any component, so a future refactor of the
 * plant-detail page cannot quietly flip them. The panel and the date are exercised
 * through the real page in
 * `PlantInstanceDetailPageHarvestReadiness.test.tsx`.
 */

/** `allows_harvest` absent — the shape an un-curated / pre-flag record arrives in. */
const UNKNOWN: HarvestabilitySpecies = {};

describe('plantCanBeHarvested (REQ-007 / #963)', () => {
  it('says yes for a species curated as harvestable', () => {
    expect(plantCanBeHarvested({ allows_harvest: true })).toBe(true);
  });

  it('says no for a species curated as not harvestable (the Dracaena case)', () => {
    expect(plantCanBeHarvested({ allows_harvest: false })).toBe(false);
  });

  // The fail-open decision, pinned. `allows_harvest` defaults to True on the
  // domain model, so an absent value means "harvestable", not "unknown" — and
  // hiding the panel on a real crop would remove the only route to record a
  // ripeness observation (#818). Do not "harden" this to `=== true`.
  it('fails open for a species whose allows_harvest was never set', () => {
    expect(plantCanBeHarvested(UNKNOWN)).toBe(true);
  });

  it('fails open for a null value on the wire', () => {
    expect(plantCanBeHarvested({ allows_harvest: null })).toBe(true);
  });

  it('fails open when there is no species record at all', () => {
    expect(plantCanBeHarvested(null)).toBe(true);
    expect(plantCanBeHarvested(undefined)).toBe(true);
  });
});
