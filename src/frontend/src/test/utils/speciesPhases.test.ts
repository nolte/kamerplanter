import { describe, expect, it } from 'vitest';
import { http, HttpResponse } from 'msw';
import { loadSpeciesPhases } from '@/utils/speciesPhases';
import { server } from '../mocks/server';

/** #3433: the phases of a species come from its phase sequence; the growth phases stand in only when it has none. */

const entry = (name: string, order: number, over: object = {}) => ({
  key: `entry-${name}`,
  sequence_order: order,
  override_duration_days: null,
  is_terminal: false,
  allows_harvest: false,
  is_off_path: false,
  phase_definition: {
    name,
    display_name: `en ${name}`,
    display_name_de: `de ${name}`,
    typical_duration_days: 45,
    stress_tolerance: 'medium',
    watering_interval_days: 3,
  },
  ...over,
});

const serveSequence = (entries: object[]) =>
  server.use(
    http.get('/api/v1/species/:key/phase-sequence', () => HttpResponse.json({ key: 'seq-1', entries })),
  );

describe('loadSpeciesPhases', () => {
  it('reads the sequence on its linear path, with the duration served for the species', async () => {
    serveSequence([
      entry('ripening', 2),
      entry('vegetative', 1, { override_duration_days: 14 }),
      entry('bolting', 3, { is_off_path: true }),
    ]);
    const { phases, lifecycleKey } = await loadSpeciesPhases('sp-1', 'de');
    expect(phases.map((p) => [p.name, p.display_name, p.typical_duration_days])).toEqual([
      ['vegetative', 'de vegetative', 14],
      ['ripening', 'de ripening', 45],
    ]);
    expect(lifecycleKey).toBeNull();
    expect((await loadSpeciesPhases('sp-1', 'en')).phases[0].display_name).toBe('en vegetative');
  });

  it('takes the growth phases of a species without a sequence', async () => {
    const { phases, lifecycleKey } = await loadSpeciesPhases('sp-1', 'de');
    expect(phases.map((p) => p.key)).toEqual(['gp-veg', 'gp-flower']);
    expect(lifecycleKey).toBe('lc-sp-1');
  });

  it('does not fall back when the sequence cannot be read', async () => {
    server.use(
      http.get('/api/v1/species/:key/phase-sequence', () => HttpResponse.json({}, { status: 500 })),
    );
    await expect(loadSpeciesPhases('sp-1', 'de')).rejects.toBeDefined();
  });
});
