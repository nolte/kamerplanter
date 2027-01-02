import { cleanup, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { afterEach, beforeEach, describe, it } from 'vitest';
import i18n from 'i18next';
import PlantTimelineTab from '@/pages/pflanzen/timeline/PlantTimelineTab';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import { identity, storeAs } from '../pages/plantProfile/profileServer';
import { expectNoA11yViolations } from './expectNoA11yViolations';

/** F-44 — axe over the timeline with the choice who may see an event, closed and open. */

const PLANT = '/api/v1/t/test-tenant/plant-instances/plant-1';
const EVENT = {
  key: 'e1',
  event_type: 'watered',
  occurred_at: '2026-12-24T08:00:00Z',
  origin: 'user',
  actor: { kind: 'user', is_me: true, name: null },
  visibility: 'public',
  visibility_set_by_hand: true,
  effective_visibility: 'public',
  hidden_because: null,
  source_ref: null,
  title: null,
  payload: {},
};

beforeEach(async () => {
  await i18n.changeLanguage('de');
});
afterEach(cleanup);

describe('Accessibility — who may see an event', () => {
  it('has no violations in the row and in the dialog', async () => {
    server.use(
      http.get(`${PLANT}/identity`, () =>
        HttpResponse.json(identity({ visibility: 'unlisted', effective_visibility: 'unlisted' })),
      ),
      http.get(`${PLANT}/timeline`, () => HttpResponse.json({ items: [EVENT], next_cursor: null })),
      http.get(`${PLANT}/timeline/events/e1`, () =>
        HttpResponse.json({ ...EVENT, withheld_texts: ['title'] }),
      ),
    );
    const user = userEvent.setup();
    const { container } = renderWithProviders(<PlantTimelineTab plantInstanceKey="plant-1" />, {
      store: storeAs('grower'),
    });
    await user.click(await screen.findByRole('button', { name: /^Auf dem Profil, ändern/ }));
    const dialog = await screen.findByTestId('event-visibility-dialog');
    await screen.findByTestId('event-visibility-withheld');
    await expectNoA11yViolations(dialog, { minElements: 8 });
    await user.keyboard('{Escape}');
    await screen.findByRole('button', { name: /^Auf dem Profil, ändern/ });
    await expectNoA11yViolations(container, { minElements: 20 });
  });
});
