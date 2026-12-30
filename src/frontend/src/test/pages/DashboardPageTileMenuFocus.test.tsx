import { describe, it, expect, beforeEach, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import type { ComponentProps } from 'react';
import type { DashboardLayout, DashboardWidgetInstance } from '@/api/types';

/**
 * UI-NFR-002 — "Configure" is chosen in a tile's menu, which closes as the dialog opens. Closing the dialog must
 * give the focus back to the button that opened the menu, not to the menu item that is gone by then.
 *
 * The grid library needs a measured DOM; the real `WidgetFrame` with its menu is rendered without it.
 */
vi.mock('@/components/dashboard/DashboardEditGrid', async () => {
  const { default: WidgetFrame } = await import('@/components/dashboard/WidgetFrame');
  type Actions = Omit<ComponentProps<typeof WidgetFrame>, 'instance' | 'editMode'>;
  return {
    default: ({ layout, widgetProps }: {
      layout: DashboardLayout;
      widgetProps: (instance: DashboardWidgetInstance) => Actions;
    }) => layout.widgets.map((w) => <WidgetFrame key={w.instance_id} instance={w} editMode {...widgetProps(w)} />),
  };
});

import DashboardPage from '@/pages/DashboardPage';
import { createTestStore, loadedDashboards, renderWithProviders } from '@/test/helpers';

const LAYOUT: DashboardLayout = {
  schema_version: 2,
  widgets: [{ instance_id: 'w-wf', widget_key: 'weather_forecast', config: { location: 'Berlin' } }],
  placements: { lg: [{ instance_id: 'w-wf', x: 0, y: 0, w: 4, h: 3 }] },
};

beforeEach(() => {
  i18n.changeLanguage('de');
});

describe('DashboardPage — focus after "Configure" from the tile menu', () => {
  it.each([
    ['cancelled', async (user: ReturnType<typeof userEvent.setup>) => user.keyboard('{Escape}')],
    [
      'saved',
      async (user: ReturnType<typeof userEvent.setup>) => {
        await user.type(screen.getByTestId('config-field-location'), ' Mitte');
        await user.click(screen.getByTestId('widget-config-save'));
      },
    ],
  ])('returns to the menu button when the dialog is %s', async (_, finish) => {
    const user = userEvent.setup();
    const store = createTestStore({
      userPreferences: { preferences: null, loading: false, error: null, dashboards: loadedDashboards(LAYOUT) },
    });
    renderWithProviders(<DashboardPage />, { store });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('widget-menu-weather_forecast'));
    await user.click(await screen.findByTestId('widget-configure-weather_forecast'));
    expect(await screen.findByTestId('config-field-location')).toHaveFocus();

    await finish(user);

    await waitFor(() => expect(screen.queryByTestId('widget-config-dialog')).not.toBeInTheDocument());
    await waitFor(() => expect(screen.getByTestId('widget-menu-weather_forecast')).toHaveFocus());
  });
});
