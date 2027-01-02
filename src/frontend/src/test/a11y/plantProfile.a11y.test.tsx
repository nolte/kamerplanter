import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, it } from 'vitest';
import i18n from 'i18next';
import PlantIdentityTab from '@/pages/pflanzen/profile/PlantIdentityTab';
import { renderWithProviders } from '@/test/helpers';
import {
  identity,
  OWN_PHOTO,
  policy,
  publicEvent,
  serveProfile,
  START,
  storeAs,
} from '../pages/plantProfile/profileServer';
import { expectNoA11yViolations } from './expectNoA11yViolations';

/** F-43 — axe over the tab "Profil": empty, each step, the card with everything open, and its dialogs. */

const open = () =>
  renderWithProviders(<PlantIdentityTab plantInstanceKey="plant-1" />, { store: storeAs('lead') });

beforeEach(async () => {
  await i18n.changeLanguage('de');
});
afterEach(cleanup);

describe('Accessibility — the profile of a plant', () => {
  it('has no violations from the empty tab to the preview', async () => {
    serveProfile();
    const user = userEvent.setup();
    const { container } = open();
    await user.click(await screen.findByTestId('identity-what-others-see'));
    await expectNoA11yViolations(container, { minElements: 20 });
    await user.click(screen.getByTestId('identity-create'));
    await expectNoA11yViolations(container, { minElements: 15 });
    await user.click(screen.getByTestId('identity-next'));
    await user.click(await screen.findByTestId('identity-more-options'));
    await user.click(within(screen.getByTestId('identity-visibility-public')).getByRole('radio'));
    await expectNoA11yViolations(container, { minElements: 25 });
    await user.click(screen.getByTestId('identity-next'));
    await screen.findByTestId('identity-preview-photo');
    await expectNoA11yViolations(container, { minElements: 15 });
  });

  it('has none with disabled levels and their reason', async () => {
    serveProfile({ start: { ...START, visibility_restriction: 'regulated_species' } });
    const user = userEvent.setup();
    const { container } = open();
    await user.click(await screen.findByTestId('identity-create'));
    await user.click(screen.getByTestId('identity-next'));
    await screen.findByTestId('identity-level-restricted');
    await expectNoA11yViolations(container, { minElements: 15 });
  });

  it('has none with every rule and its details open, for those who change them and those who read', async () => {
    for (const role of ['grower', 'viewer'] as const) {
      const world = serveProfile({
        stored: identity({ visibility: 'unlisted', effective_visibility: 'unlisted' }),
        policy: policy({ flower: 'auto' }),
        views: 3,
        reviews: { 2026: { year: 2026, watering_count: 14, new_leaf_count: 2, photo_count: 5 } },
        pair: {
          before: { occurred_on: '2025-12-20', alt_text: 'klein', member_photo_url: OWN_PHOTO },
          after: { occurred_on: '2026-12-24', alt_text: 'groß', member_photo_url: OWN_PHOTO },
        },
      });
      world.eventPages = [[{ event: publicEvent('a'), event_key: 'k', member_photo_urls: [] }], []];
      const user = userEvent.setup();
      const { container } = renderWithProviders(<PlantIdentityTab plantInstanceKey="plant-1" />, {
        store: storeAs(role),
      });
      await screen.findByTestId('public-event-a');
      await screen.findByTestId('photo-before');
      await screen.findByTestId('year-review-last');
      await user.click(await screen.findByTestId('policy-more'));
      await user.click(
        within(await screen.findByTestId('policy-row-new_leaf')).getByTestId('policy-details'),
      );
      await expectNoA11yViolations(container, { minElements: 80 });
      cleanup();
    }
  }, 60_000);

  it('has none on the card and in its dialogs', async () => {
    serveProfile({
      stored: identity({ visibility: 'unlisted', effective_visibility: 'unlisted' }),
      preview: { withheld_names: ['cultivar'] },
    });
    const user = userEvent.setup();
    const { container } = open();
    await screen.findByTestId('identity-copy-link');
    await screen.findByTestId('identity-withheld-names');
    await user.click(screen.getByTestId('identity-more'));
    await expectNoA11yViolations(container, { minElements: 40 });
    for (const [action, dialog] of [
      ['identity-edit', 'identity-edit-dialog'],
      ['identity-change-level', 'identity-level-dialog'],
      ['identity-change-address', 'identity-address-dialog'],
      ['identity-share', 'identity-messenger-dialog'],
      ['identity-delete', 'identity-delete-dialog'],
    ]) {
      await user.click(screen.getByTestId(action));
      const shown = await screen.findByTestId(dialog);
      await expectNoA11yViolations(shown, { minElements: 8 });
      await user.keyboard('{Escape}');
      await waitFor(() => {
        if (screen.queryByTestId(dialog)) throw new Error(`${dialog} is still open`);
      });
    }
  });
});
