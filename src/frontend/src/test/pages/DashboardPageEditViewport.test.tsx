import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import type { DashboardLayout, DashboardWidgetInstance, WidgetPlacement } from '@/api/types';
import { resizeViewport, restoreViewport, stubViewport } from '@/test/viewport';

/**
 * REQ-045 §3.8 / #3360 — the dashboard edit mode is withheld below 600px
 * (UI-NFR-001 mobile breakpoint), and a session that is open when the viewport
 * drops below it never loses unsaved changes silently.
 *
 * The viewport is driven through `matchMedia`, the path `useMediaQuery` reads in
 * production. The edit grid is stubbed as in DashboardPageEdit.test.tsx:
 * react-grid-layout needs a measured DOM.
 */

interface EditGridStub {
  layout: DashboardLayout;
  onChange: (placements: WidgetPlacement[]) => void;
  widgetProps: (instance: DashboardWidgetInstance) => {
    hasConfig: boolean;
    onRemove: () => void;
    onConfigure: () => void;
  };
}

vi.mock('@/components/dashboard/DashboardEditGrid', () => ({
  default: ({ layout, widgetProps, onChange }: EditGridStub) => (
    <div data-testid="edit-grid-stub">
      {/* What react-grid-layout reports on a drag stop: every tile's placement. */}
      <button data-testid="grid-click-without-move" onClick={() => onChange(layout.placements.lg ?? [])}>
        click
      </button>
      <button
        data-testid="grid-drag"
        onClick={() => onChange((layout.placements.lg ?? []).map((p, i) => (i === 0 ? { ...p, x: p.x + 1 } : p)))}
      >
        drag
      </button>
      {layout.widgets.map((w) => {
        const p = widgetProps(w);
        return (
          <div key={w.instance_id}>
            <button data-testid={`remove-${w.widget_key}`} onClick={p.onRemove}>
              remove
            </button>
            {p.hasConfig && (
              <button data-testid={`config-${w.widget_key}`} onClick={p.onConfigure}>
                cfg
              </button>
            )}
          </div>
        );
      })}
    </div>
  ),
}));

import DashboardPage from '@/pages/DashboardPage';
import { renderWithProviders, createTestStore } from '@/test/helpers';

const LAYOUT: DashboardLayout = {
  schema_version: 2,
  widgets: [
    { instance_id: 'w-qa', widget_key: 'quick_actions', config: {} },
    { instance_id: 'w-wf', widget_key: 'weather_forecast', config: { location: 'Berlin' } },
  ],
  placements: {
    lg: [
      { instance_id: 'w-qa', x: 0, y: 0, w: 6, h: 4 },
      { instance_id: 'w-wf', x: 6, y: 0, w: 4, h: 3 },
    ],
  },
};

function storeWithLayout(layout: DashboardLayout) {
  return createTestStore({
    userPreferences: {
      preferences: {
        key: 'pref-1',
        user_key: 'user-1',
        experience_level: 'beginner',
        onboarding_completed: true,
        locale: 'de',
        theme: 'light',
        watering_can_liters: 5,
        smart_home_enabled: false,
        module_visibility: {},
        dashboard_layout: layout,
      },
      loading: false,
      error: null,
    },
  });
}

const PHONE = 599; // the widest viewport below the 600px breakpoint
const TABLET = 600; // the narrowest one at it

function shrinkTo(width: number) {
  act(() => resizeViewport(width));
}

beforeEach(async () => {
  await i18n.changeLanguage('de');
});

afterEach(() => {
  restoreViewport();
});

describe('DashboardPage — edit mode below 600px (#3360)', () => {
  it('does not offer the edit entry point and points to the settings controls', async () => {
    stubViewport({ width: PHONE });
    renderWithProviders(<DashboardPage />, { store: storeWithLayout(LAYOUT) });

    const hint = await screen.findByTestId('dashboard-edit-phone-hint');
    expect(hint).toHaveTextContent('Einstellungen');
    // The hint names the control it points to by that control's own label.
    expect(hint).toHaveTextContent(i18n.t('dashboard.manageWidgets'));
    expect(screen.getByTestId('dashboard-manage-link')).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-edit-toggle')).not.toBeInTheDocument();
  });

  it('translates the hint (EN)', async () => {
    await i18n.changeLanguage('en');
    stubViewport({ width: PHONE });
    renderWithProviders(<DashboardPage />, { store: storeWithLayout(LAYOUT) });

    const hint = await screen.findByTestId('dashboard-edit-phone-hint');
    expect(hint).toHaveTextContent('settings');
    expect(hint).toHaveTextContent(i18n.t('dashboard.manageWidgets'));
    expect(hint).not.toHaveTextContent('Einstellungen');
  });

  it('offers the edit mode unchanged at 600px', async () => {
    const user = userEvent.setup();
    stubViewport({ width: TABLET });
    renderWithProviders(<DashboardPage />, { store: storeWithLayout(LAYOUT) });

    await user.click(await screen.findByTestId('dashboard-edit-toggle'));

    expect(await screen.findByTestId('edit-grid-stub')).toBeInTheDocument();
    expect(screen.getByLabelText(i18n.t('dashboard.edit.tablet'))).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-edit-phone-hint')).not.toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-edit-paused')).not.toBeInTheDocument();
  });
});

describe('DashboardPage — viewport shrinks below 600px during an edit session (#3360)', () => {
  it('ends a session without changes', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    renderWithProviders(<DashboardPage />, { store: storeWithLayout(LAYOUT) });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await screen.findByTestId('edit-grid-stub');

    shrinkTo(PHONE);

    expect(screen.queryByTestId('edit-grid-stub')).not.toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-edit-save')).not.toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-edit-paused')).not.toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-phone-hint')).toBeInTheDocument();

    // The session is over, not parked: widening does not reopen it.
    shrinkTo(1024);
    expect(screen.queryByTestId('edit-grid-stub')).not.toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-toggle')).toBeInTheDocument();
  });

  it('ends a session in which a tile was only clicked, not moved', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    renderWithProviders(<DashboardPage />, { store: storeWithLayout(LAYOUT) });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('grid-click-without-move'));

    shrinkTo(PHONE);

    expect(screen.queryByTestId('dashboard-edit-paused')).not.toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-phone-hint')).toBeInTheDocument();
  });

  it('pauses a session in which a tile was dragged', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    renderWithProviders(<DashboardPage />, { store: storeWithLayout(LAYOUT) });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('grid-drag'));

    shrinkTo(PHONE);

    expect(screen.getByTestId('dashboard-edit-paused')).toBeInTheDocument();
  });

  it('keeps unsaved changes and lets the user save them', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    const store = storeWithLayout(LAYOUT);
    renderWithProviders(<DashboardPage />, { store });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('remove-weather_forecast'));

    shrinkTo(PHONE);

    // The edit surface is gone, the decision is the user's.
    expect(screen.queryByTestId('edit-grid-stub')).not.toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-paused')).toHaveTextContent('nicht gespeichert');
    expect(screen.getByTestId('dashboard-edit-cancel')).toBeInTheDocument();
    // The read-only grid previews the working copy, not the stored layout.
    expect(screen.getByTestId('dashboard-readonly-grid')).toBeInTheDocument();
    expect(screen.queryByTestId('widget-frame-weather_forecast')).not.toBeInTheDocument();
    // Nothing was written behind the user's back.
    expect(store.getState().userPreferences.preferences?.dashboard_layout?.widgets).toHaveLength(2);

    await user.click(screen.getByTestId('dashboard-edit-save'));

    await waitFor(() =>
      expect(store.getState().userPreferences.preferences?.dashboard_layout?.widgets).toHaveLength(1),
    );
    expect(screen.queryByTestId('dashboard-edit-paused')).not.toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-phone-hint')).toBeInTheDocument();
  });

  it('keeps unsaved changes and lets the user discard them', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    const store = storeWithLayout(LAYOUT);
    renderWithProviders(<DashboardPage />, { store });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('remove-weather_forecast'));

    shrinkTo(PHONE);
    await user.click(screen.getByTestId('dashboard-edit-cancel'));

    expect(screen.queryByTestId('dashboard-edit-paused')).not.toBeInTheDocument();
    expect(await screen.findByTestId('widget-frame-weather_forecast')).toBeInTheDocument();
    expect(store.getState().userPreferences.preferences?.dashboard_layout?.widgets).toHaveLength(2);
  });

  it('resumes the session with its changes when the viewport widens again', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    renderWithProviders(<DashboardPage />, { store: storeWithLayout(LAYOUT) });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('remove-weather_forecast'));

    shrinkTo(PHONE);
    expect(screen.getByTestId('dashboard-edit-paused')).toBeInTheDocument();
    shrinkTo(1024);

    expect(await screen.findByTestId('edit-grid-stub')).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-edit-paused')).not.toBeInTheDocument();
    expect(screen.queryByTestId('remove-weather_forecast')).not.toBeInTheDocument();
    expect(screen.getByTestId('remove-quick_actions')).toBeInTheDocument();
  });

  it('asks before a navigation drops the paused changes', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    const store = storeWithLayout(LAYOUT);
    const { router } = renderWithProviders(<DashboardPage />, { store });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('remove-weather_forecast'));
    shrinkTo(PHONE);

    // The gear is where the phone hint sends the user; the preview's tiles are
    // links again. Either would unmount the page and with it the working copy.
    await user.click(screen.getByTestId('dashboard-manage-link'));

    expect(await screen.findByTestId('confirm-dialog')).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/');
    await user.click(screen.getByTestId('confirm-dialog-cancel'));
    expect(screen.getByTestId('dashboard-edit-paused')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-save')).toBeInTheDocument();
  });

  it('keeps a session whose config dialog is open, so its save stays staged', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    const store = storeWithLayout(LAYOUT);
    const storedLocation = () =>
      store
        .getState()
        .userPreferences.preferences?.dashboard_layout?.widgets.find((w) => w.instance_id === 'w-wf')
        ?.config?.location;
    renderWithProviders(<DashboardPage />, { store });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('config-weather_forecast'));
    const dialog = await screen.findByTestId('widget-config-dialog');

    shrinkTo(PHONE);

    const input = within(dialog).getByTestId('config-field-location');
    await user.clear(input);
    await user.type(input, 'Hamburg');
    await user.click(within(dialog).getByTestId('widget-config-save'));

    // Staged in the working copy, not written: the session is paused now.
    expect(await screen.findByTestId('dashboard-edit-paused')).toBeInTheDocument();
    expect(storedLocation()).toBe('Berlin');

    await user.click(screen.getByTestId('dashboard-edit-save'));
    await waitFor(() => expect(storedLocation()).toBe('Hamburg'));
  });
});

describe('DashboardPage — leaving an edit session with unsaved changes at 600px and above (#3363)', () => {
  // UI-NFR-008 R-007. The gear is a real in-page navigation (`useNavigate`),
  // the same router transition a sidebar link triggers.
  const SETTINGS_HASH = '#dashboard';

  async function openDirtySession(width: number) {
    const user = userEvent.setup();
    stubViewport({ width });
    const store = storeWithLayout(LAYOUT);
    const { router } = renderWithProviders(<DashboardPage />, { store });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('grid-drag'));
    return { user, router, store };
  }

  it.each([TABLET, 1024])('asks before a navigation drops the changes (%ipx)', async (width) => {
    const { user, router } = await openDirtySession(width);

    await user.click(screen.getByTestId('dashboard-manage-link'));

    expect(await screen.findByTestId('confirm-dialog')).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/');
    // Staying keeps the session and its working copy.
    await user.click(screen.getByTestId('confirm-dialog-cancel'));
    expect(router.state.location.pathname).toBe('/');
    expect(screen.getByTestId('edit-grid-stub')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-save')).toBeInTheDocument();
    // This is an edit session in progress, not one paused below 600px.
    expect(screen.queryByTestId('dashboard-edit-paused')).not.toBeInTheDocument();
  });

  it('leaves once the user confirms, without asking a second time', async () => {
    const { user, router } = await openDirtySession(1024);

    await user.click(screen.getByTestId('dashboard-manage-link'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));

    await waitFor(() => expect(router.state.location.hash).toBe(SETTINGS_HASH));
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument());
  });

  it('does not ask for a navigation that stays on the dashboard', async () => {
    const { router } = await openDirtySession(1024);

    // The sidebar's dashboard entry while the dashboard is open: same page.
    await act(() => router.navigate('/#top'));

    expect(router.state.location.hash).toBe('#top');
    expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument();
    expect(screen.getByTestId('edit-grid-stub')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-save')).toBeInTheDocument();
  });

  it('does not ask after the changes were saved', async () => {
    const { user, router } = await openDirtySession(1024);

    await user.click(screen.getByTestId('dashboard-edit-save'));
    await user.click(screen.getByTestId('dashboard-manage-link'));

    await waitFor(() => expect(router.state.location.hash).toBe(SETTINGS_HASH));
    expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument();
  });

  it('does not ask after the changes were discarded', async () => {
    const { user, router } = await openDirtySession(1024);

    await user.click(screen.getByTestId('dashboard-edit-cancel'));
    await user.click(screen.getByTestId('dashboard-manage-link'));

    await waitFor(() => expect(router.state.location.hash).toBe(SETTINGS_HASH));
    expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument();
  });

  it('does not ask when the session holds no changes', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    const { router } = renderWithProviders(<DashboardPage />, { store: storeWithLayout(LAYOUT) });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('grid-click-without-move'));

    await user.click(screen.getByTestId('dashboard-manage-link'));

    await waitFor(() => expect(router.state.location.hash).toBe(SETTINGS_HASH));
    expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument();
  });
});
