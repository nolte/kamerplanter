import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { http, HttpResponse } from 'msw';
import PhaseTransitionDialog from '@/pages/pflanzen/PhaseTransitionDialog';
import * as errorTracking from '@/observability/errorTracking';
import { expectNoA11yViolations } from '../a11y/expectNoA11yViolations';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';
import { restoreViewport, stubViewport } from '../viewport';

/** REQ-003 E6 (F-35): premature bolting in the phase-change dialog. */

const SEQUENCE_URL = '/api/v1/species/:key/phase-sequence';
const BOLTING_KEY = 'entry-bolting';

function entry(name: string, order: number, isOffPath = false) {
  return {
    key: `entry-${name}`,
    sequence_order: order,
    override_duration_days: null,
    is_terminal: isOffPath || name === 'senescence',
    allows_harvest: name === 'ripening',
    is_off_path: isOffPath,
    phase_definition: { name, display_name: name, typical_duration_days: 21 },
    created_at: null,
    updated_at: null,
  };
}

const LINEAR = [entry('seedling', 1), entry('vegetative', 2), entry('ripening', 3), entry('senescence', 4)];

function serveSequence(entries = [...LINEAR, entry('bolting', 5, true)]) {
  server.use(http.get(SEQUENCE_URL, () => HttpResponse.json({ key: 'seq-1', entries })));
}

type DialogProps = Partial<Parameters<typeof PhaseTransitionDialog>[0]>;

function renderDialog(props: DialogProps = {}) {
  const onTransitioned = vi.fn();
  renderWithProviders(
    <PhaseTransitionDialog
      plantKey="plant-1"
      speciesKey="lactuca"
      currentPhaseKey="entry-vegetative"
      prematureBoltingFromPhases={['vegetative', 'ripening']}
      lifecycleKey={null}
      open
      onClose={vi.fn()}
      onTransitioned={onTransitioned}
      {...props}
    />,
  );
  return { user: userEvent.setup(), onTransitioned };
}

/** Opens the target select and returns the business keys on offer, in order. */
async function openTargets(user: ReturnType<typeof userEvent.setup>): Promise<(string | null)[]> {
  const select = within(await screen.findByTestId('target-phase-select')).getByRole('combobox');
  await waitFor(() => expect(select).not.toHaveAttribute('aria-disabled', 'true'));
  await user.click(select);
  const options = await screen.findAllByRole('option');
  return options.map((option) => option.getAttribute('data-value'));
}

describe('PhaseTransitionDialog — premature bolting (REQ-003 E6)', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
  });

  afterEach(async () => {
    cleanup();
    restoreViewport();
    await i18n.changeLanguage('de');
  });

  it.each(['vegetative', 'ripening'])('offers it last and explained from the declared phase %s', async (phase) => {
    serveSequence();
    const { user } = renderDialog({ currentPhaseKey: `entry-${phase}` });

    expect(await openTargets(user)).toEqual([...LINEAR.map((e) => e.key), BOLTING_KEY]);
    const option = screen.getByTestId('target-phase-premature-bolting');
    expect(option).toHaveTextContent('Schossen (vorzeitig)');
    expect(option).toHaveTextContent('Das Erntefenster ist damit beendet');
  });

  it('labels it in English', async () => {
    await i18n.changeLanguage('en');
    serveSequence();
    const { user } = renderDialog();

    await openTargets(user);
    const option = screen.getByTestId('target-phase-premature-bolting');
    expect(option).toHaveTextContent('Bolting (premature)');
    expect(option).toHaveTextContent('This ends the harvest window');
  });

  it.each<[string, DialogProps]>([
    ['a phase the species does not declare', { currentPhaseKey: 'entry-seedling' }],
    ['a species without a declaration', { prematureBoltingFromPhases: [] }],
    ['a species whose declaration is not served', { prematureBoltingFromPhases: null }],
    // The declaration names an entry of the bound sequence, not merely a phase name.
    ['a plant on a key outside the bound sequence', { currentPhaseKey: 'legacy-vegetative' }],
    ['a plant without a current phase', { currentPhaseKey: null }],
  ])('does not offer it for %s', async (_case, props) => {
    serveSequence();
    const { user } = renderDialog(props);

    expect(await openTargets(user)).toEqual(LINEAR.map((e) => e.key));
  });

  it('keeps a planned bolting on the linear path an ordinary target', async () => {
    serveSequence([entry('vegetative', 1), entry('bolting', 2), entry('flowering', 3)]);
    const { user } = renderDialog({ prematureBoltingFromPhases: [] });

    expect(await openTargets(user)).toEqual(['entry-vegetative', BOLTING_KEY, 'entry-flowering']);
    expect(screen.queryByTestId('target-phase-premature-bolting')).toBeNull();
  });

  it('offers no premature bolting to a declared species whose sequence plans it', async () => {
    serveSequence([entry('vegetative', 1), entry('bolting', 2), entry('flowering', 3)]);
    const { user } = renderDialog();

    expect(await openTargets(user)).toEqual(['entry-vegetative', BOLTING_KEY, 'entry-flowering']);
    expect(screen.queryByTestId('target-phase-premature-bolting')).toBeNull();
  });

  it('takes the bolting entry, not another one off the path', async () => {
    serveSequence([...LINEAR, entry('dieback', 5, true), entry('bolting', 6, true)]);
    const { user } = renderDialog();

    expect(await openTargets(user)).toEqual([...LINEAR.map((e) => e.key), BOLTING_KEY]);
  });

  it('shows neither the form nor the hint before the phases are known', async () => {
    let answer: () => void = () => {};
    const held = new Promise<void>((resolve) => {
      answer = resolve;
    });
    server.use(
      http.get(SEQUENCE_URL, async () => {
        await held;
        return HttpResponse.json({ key: 'seq-1', entries: [...LINEAR, entry('bolting', 5, true)] });
      }),
    );
    renderDialog({ currentPhaseKey: BOLTING_KEY });

    expect(await screen.findByTestId('target-phases-loading')).toHaveAccessibleName('Wird geladen...');
    expect(screen.queryByTestId('target-phase-select')).toBeNull();
    expect(screen.queryByTestId('transition-confirm')).toBeNull();
    answer();
    expect(await screen.findByTestId('transition-off-path-hint')).toBeInTheDocument();
    expect(screen.queryByTestId('target-phases-loading')).toBeNull();
  });

  it('repeats the consequence before confirming and sends the entry on a phone', async () => {
    stubViewport({ width: 360 });
    serveSequence();
    const sent = vi.fn();
    server.use(
      http.post('/api/v1/t/:tenant/plant-instances/:key/phases/transition', async ({ request }) => {
        sent(await request.json());
        return HttpResponse.json({ key: 'plant-1' });
      }),
      http.post('/api/v1/plant-instances/:key/phases/transition', async ({ request }) => {
        sent(await request.json());
        return HttpResponse.json({ key: 'plant-1' });
      }),
    );
    const { user, onTransitioned } = renderDialog();

    await openTargets(user);
    const option = screen.getByTestId('target-phase-premature-bolting');
    // A long sentence in a menu item would otherwise run off a narrow screen.
    expect(option).toHaveStyle({ whiteSpace: 'normal' });
    await user.click(option);

    expect(await screen.findByTestId('premature-bolting-hint')).toHaveTextContent('Erntefenster');
    const select = within(screen.getByTestId('target-phase-select')).getByRole('combobox');
    expect(select).toHaveTextContent(/^Schossen \(vorzeitig\)$/);
    await user.click(screen.getByTestId('transition-confirm'));

    await waitFor(() => expect(onTransitioned).toHaveBeenCalledTimes(1));
    expect(sent).toHaveBeenCalledWith({ target_phase_key: BOLTING_KEY, reason: 'manual', force: false });
  });

  it.each([
    ['de', 'löse die Pflanze', 'Zum Durchlauf'],
    ['en', 'detach the plant', 'Open run'],
  ])('explains the refusal of a plant owned by its run and still offers bolting (%s)', async (lang, hint, link) => {
    await i18n.changeLanguage(lang);
    serveSequence();
    server.use(
      http.post('*/plant-instances/:key/phases/transition', async ({ request }) => {
        const { target_phase_key } = (await request.json()) as { target_phase_key: string };
        if (target_phase_key === BOLTING_KEY) return HttpResponse.json({ key: 'plant-1' });
        const detail = {
          field: 'plant_key',
          reason: 'The phase of this plant is managed by its planting run.',
          code: 'phase.run_owned',
          run_key: 'run-7',
          plant_key: 'plant-1',
          remediation: 'POST /api/v1/t/{tenant_slug}/planting-runs/run-7/transition',
        };
        return HttpResponse.json(
          { error_id: 'e-1', error_code: 'phase.run_owned', message: detail.reason, details: [detail] },
          { status: 409 },
        );
      }),
    );
    const { user, onTransitioned } = renderDialog();

    await openTargets(user);
    await user.click(screen.getAllByRole('option').find((o) => o.getAttribute('data-value') === 'entry-ripening')!);
    await user.click(screen.getByTestId('transition-confirm'));
    const refusal = await screen.findByTestId('phase-run-owned');
    expect(refusal).toHaveTextContent(hint);
    expect(refusal).not.toHaveTextContent('managed by its planting run');
    expect(screen.getByRole('link', { name: link })).toHaveAttribute('href', '/durchlaeufe/planting-runs/run-7');
    expect(onTransitioned).not.toHaveBeenCalled();

    await openTargets(user);
    await user.click(screen.getByTestId('target-phase-premature-bolting'));
    expect(screen.queryByTestId('phase-run-owned')).toBeNull();
    await user.click(screen.getByTestId('transition-confirm'));
    await waitFor(() => expect(onTransitioned).toHaveBeenCalledTimes(1));
  });

  it.each<[string, DialogProps]>([
    ['a declared species', {}],
    ['a species moved there through the API', { prematureBoltingFromPhases: [] }],
  ])('offers no way on from the bolting phase for %s', async (_case, props) => {
    serveSequence();
    renderDialog({ currentPhaseKey: BOLTING_KEY, ...props });

    expect(await screen.findByTestId('transition-off-path-hint')).toHaveTextContent('Pflanze entfernen');
    expect(screen.queryByTestId('target-phase-select')).toBeNull();
    expect(screen.queryByTestId('force-transition-switch')).toBeNull();
    expect(screen.queryByTestId('transition-confirm')).toBeNull();
    expect(screen.getByTestId('transition-cancel')).toHaveTextContent('Schließen');
  });

  it.each<[string, DialogProps]>([
    ['a declared species', {}],
    ['a species without a declaration', { prematureBoltingFromPhases: [] }],
    ['a species whose declaration is not served', { prematureBoltingFromPhases: null }],
  ])('shows the load error instead of the legacy growth phases of %s', async (_case, props) => {
    const reported = vi.spyOn(errorTracking, 'captureHandledError');
    const legacy = vi.fn();
    server.use(
      http.get(SEQUENCE_URL, () => new HttpResponse(null, { status: 500 })),
      http.get('/api/v1/growth-phases', () => {
        legacy();
        return HttpResponse.json([]);
      }),
    );
    renderDialog({ lifecycleKey: 'lc-1', ...props });

    expect(await screen.findByTestId('target-phases-load-error')).toBeInTheDocument();
    expect(legacy).not.toHaveBeenCalled();
    // One failure, one report.
    expect(reported).toHaveBeenCalledTimes(1);
    reported.mockRestore();
  });

  it('offers the legacy growth phases when the species has no sequence', async () => {
    // Default handlers: no sequence, growth phases vegetative and flowering.
    const { user } = renderDialog({ lifecycleKey: 'lc-1', prematureBoltingFromPhases: null });
    expect(await openTargets(user)).toEqual(['gp-veg', 'gp-flower']);
  });

  it('has no critical a11y violations with the menu open', async () => {
    serveSequence();
    const { user } = renderDialog();
    await openTargets(user);

    await expectNoA11yViolations(document.body, { minElements: 25 });
  });
});
