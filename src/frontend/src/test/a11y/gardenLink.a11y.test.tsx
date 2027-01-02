/**
 * Axe pass for `GardenLinkPage` (#3518), in its own file: it needs a route of its own and a person with gardens.
 *
 * It shows something in two states only, and both are scanned: the question before the garden is switched, and the
 * answer for a garden the person is not in.
 */

import { render, screen } from '@testing-library/react';
import i18n from 'i18next';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { beforeEach, describe, it } from 'vitest';

import GardenLinkPage from '@/pages/tenants/GardenLinkPage';

import { authState, createTestStore } from '../helpers';
import { expectNoA11yViolations } from './expectNoA11yViolations';

const garden = (key: string, slug: string, name: string) => ({
  key,
  slug,
  name,
  tenant_type: 'organization',
  role: 'grower',
});
const HOME = garden('t-1', 'mein-garten', 'Mein Garten');
const CLUB = garden('t-2', 'gemeinschaft', 'Gemeinschaftsgarten');

function open(slug: string) {
  const router = createMemoryRouter([{ path: 't/:slug/*', element: <GardenLinkPage /> }], {
    initialEntries: [`/t/${slug}/plants/4711`],
  });
  const store = createTestStore({
    ...authState(),
    tenants: {
      activeTenant: HOME,
      myTenants: [HOME, CLUB],
      isLoading: false,
      loaded: true,
      error: null,
    },
  });
  render(
    <Provider store={store}>
      <RouterProvider router={router} />
    </Provider>,
  );
}

describe('Accessibility — a link that names a garden', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
  });

  it('GardenLinkPage has no critical a11y violations while it asks to switch', async () => {
    open('gemeinschaft');
    await screen.findByRole('alertdialog');

    await expectNoA11yViolations(document.body, { minElements: 10 });
  });

  it('GardenLinkPage has no critical a11y violations for a garden of somebody else', async () => {
    open('fremder-garten');
    await screen.findByTestId('garden-link-unknown');

    await expectNoA11yViolations(document.body, { minElements: 8 });
  });
});
