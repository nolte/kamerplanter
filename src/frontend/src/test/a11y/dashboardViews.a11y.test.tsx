/**
 * Axe pass for choosing and managing dashboards and views (REQ-045 §3.10, F-23): the page, an open menu, the dialogs.
 */

import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, it } from 'vitest';
import i18n from 'i18next';
import DashboardPage from '@/pages/DashboardPage';
import {
  createStoreWithExpertise,
  createTestStore,
  dashboardsState,
  dashboardWithViews,
  renderWithProviders,
} from '@/test/helpers';
import { expectNoA11yViolations } from './expectNoA11yViolations';

function renderPage() {
  const items = [
    dashboardWithViews('dash-home', 'Zuhause', { v1: 'Alles', v2: 'Pflege' }, true),
    dashboardWithViews('dash-balcony', 'Balkon', { b1: null }),
  ];
  const seeded = createStoreWithExpertise('beginner').getState();
  return renderWithProviders(<DashboardPage />, {
    store: createTestStore({ ...seeded, dashboards: dashboardsState(items) }),
    route: '/dashboard',
    path: '/dashboard/:dashboardKey?/:viewId?',
  });
}

describe('Managing dashboards a11y', () => {
  beforeEach(() => i18n.changeLanguage('de'));

  it('the choice of dashboard and view', async () => {
    const { container } = renderPage();
    await screen.findByTestId('dashboard-manage-view');
    await expectNoA11yViolations(container, { minImpact: 'serious', minElements: 30 });
  });

  it('an open menu', async () => {
    renderPage();
    await userEvent.setup().click(await screen.findByTestId('dashboard-manage-dashboard'));
    await expectNoA11yViolations(await screen.findByRole('menu'), { minImpact: 'serious', minElements: 15 });
  });

  it.each(['create', 'rename'])('the name dialog (%s)', async (action) => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByTestId('dashboard-manage-view'));
    await user.click(await screen.findByTestId(`dashboard-manage-view-${action}`));
    await expectNoA11yViolations(await screen.findByTestId('dashboard-name-dialog'), {
      minImpact: 'serious',
      minElements: 12,
    });
  });

  it('the widget catalog', async () => {
    renderPage();
    await userEvent.setup().click(screen.getByTestId('dashboard-manage-link'));
    await expectNoA11yViolations(await screen.findByTestId('widget-catalog-dialog'), {
      minImpact: 'serious',
      minElements: 60,
    });
  });
});
