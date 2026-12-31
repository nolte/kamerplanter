import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { screen, within, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';

import TenantSwitcher from '@/components/layout/TenantSwitcher';
import { getActiveTenantSlug } from '@/api/client';
import { useLocation } from 'react-router-dom';
import { createTestStore, renderWithProviders } from '../../helpers';

function LocationProbe() {
  return <span data-testid="location-probe">{useLocation().pathname}</span>;
}

const personalTenant = {
  key: 'tenant-a',
  slug: 'mein-garten',
  name: 'Mein Garten',
  tenant_type: 'personal',
  role: 'lead',
};
const orgTenant = {
  key: 'tenant-b',
  slug: 'gemeinschaft',
  name: 'Gemeinschaftsgarten',
  tenant_type: 'organization',
  role: 'grower',
};

function storeWith(active: unknown, tenants: unknown[]) {
  return createTestStore({
    tenants: {
      activeTenant: active,
      myTenants: tenants,
      isLoading: false,
      error: null,
    },
  });
}

describe('TenantSwitcher', () => {
  let reloadMock: ReturnType<typeof vi.fn>;
  let originalLocation: Location;

  beforeEach(() => {
    i18n.changeLanguage('de');
    originalLocation = window.location;
    reloadMock = vi.fn();
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: { ...originalLocation, reload: reloadMock },
    });
  });

  afterEach(() => {
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: originalLocation,
    });
  });

  it('renders nothing when the user has no tenants', () => {
    const { container } = renderWithProviders(<TenantSwitcher />, {
      store: storeWith(null, []),
    });
    expect(container).toBeEmptyDOMElement();
  });

  it('shows the active tenant name and lists tenants with a check on the active one', async () => {
    const user = userEvent.setup();
    renderWithProviders(<TenantSwitcher />, {
      store: storeWith(personalTenant, [personalTenant, orgTenant]),
    });

    expect(screen.getByRole('button', { name: /Mein Garten/ })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Mein Garten/ }));

    const activeItem = screen.getByRole('menuitem', { name: /Mein Garten/ });
    expect(activeItem).toHaveClass('Mui-selected');
    expect(within(activeItem).getByTestId('CheckIcon')).toBeInTheDocument();
    expect(screen.getByRole('menuitem', { name: /Gemeinschaftsgarten/ })).toBeInTheDocument();
    expect(screen.getByRole('menuitem', { name: 'Organisation erstellen' })).toBeInTheDocument();
  });

  it('marks exactly the tenant entries with a slug-keyed test id, not the action entries', async () => {
    // The E2E page object counts tenants by this prefix. The action entries
    // after the divider (garden settings, create organization) must not carry
    // it, or a switcher test picks "Garten-Einstellungen" as a tenant.
    const user = userEvent.setup();
    renderWithProviders(<TenantSwitcher />, {
      store: storeWith(personalTenant, [personalTenant, orgTenant]),
    });

    await user.click(screen.getByRole('button', { name: /Mein Garten/ }));

    const menu = screen.getByRole('menu');
    const tenantItems = menu.querySelectorAll('[data-testid^="tenant-switcher-item-"]');
    expect(Array.from(tenantItems, (el) => el.getAttribute('data-testid'))).toEqual([
      'tenant-switcher-item-mein-garten',
      'tenant-switcher-item-gemeinschaft',
    ]);
    expect(screen.getByTestId('tenant-switcher-item-gemeinschaft')).toHaveTextContent(
      'Gemeinschaftsgarten',
    );
    expect(screen.getByTestId('tenant-switcher-garden-settings')).toHaveTextContent(
      'Garten-Einstellungen',
    );
    expect(screen.getByTestId('tenant-switcher-create-organization')).toHaveTextContent(
      'Organisation erstellen',
    );
  });

  it('falls back to the placeholder label when no tenant is active', () => {
    renderWithProviders(<TenantSwitcher />, {
      store: storeWith(null, [personalTenant]),
    });
    expect(screen.getByRole('button', { name: /Garten wählen/ })).toBeInTheDocument();
  });

  it('switches to another tenant and reloads the page', async () => {
    const user = userEvent.setup();
    const { store } = renderWithProviders(<TenantSwitcher />, {
      store: storeWith(personalTenant, [personalTenant, orgTenant]),
    });

    await user.click(screen.getByRole('button', { name: /Mein Garten/ }));
    await user.click(screen.getByRole('menuitem', { name: /Gemeinschaftsgarten/ }));

    await waitFor(() =>
      expect(store.getState().tenants.activeTenant?.slug).toBe('gemeinschaft'),
    );
    expect(reloadMock).toHaveBeenCalledTimes(1);
    // #1091 A-4 AC 5: the switch also moves the value the global client sends as
    // `X-Active-Tenant`, so the catalogues re-fetched after the reload are the
    // new tenant's. Redux state alone would leave the API layer on the old slug.
    expect(getActiveTenantSlug()).toBe('gemeinschaft');
  });

  it.each([
    ['/dashboard/dash-1/view-1', '/dashboard'],
    ['/standorte/sites', '/standorte/sites'],
  ])('reloads %s of one garden as %s of the other (REQ-045 §3.10)', async (open, reloaded) => {
    const user = userEvent.setup();
    const before = originalLocation.pathname;
    window.history.replaceState(null, '', open);
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: { ...originalLocation, pathname: open, reload: reloadMock },
    });
    renderWithProviders(<TenantSwitcher />, { store: storeWith(personalTenant, [personalTenant, orgTenant]) });

    await user.click(screen.getByRole('button', { name: /Mein Garten/ }));
    await user.click(screen.getByRole('menuitem', { name: /Gemeinschaftsgarten/ }));

    await waitFor(() => expect(reloadMock).toHaveBeenCalledTimes(1));
    expect(originalLocation.pathname).toBe(reloaded);
    window.history.replaceState(null, '', before);
  });

  it('does not reload when selecting the already-active tenant', async () => {
    const user = userEvent.setup();
    renderWithProviders(<TenantSwitcher />, {
      store: storeWith(personalTenant, [personalTenant, orgTenant]),
    });

    await user.click(screen.getByRole('button', { name: /Mein Garten/ }));
    await user.click(screen.getByRole('menuitem', { name: /Mein Garten/ }));

    expect(reloadMock).not.toHaveBeenCalled();
    // Menu closed again.
    await waitFor(() =>
      expect(screen.queryByRole('menuitem', { name: 'Organisation erstellen' })).toBeNull(),
    );
  });

  it('leads to the garden settings, where scheduled deletions are listed (#2166)', async () => {
    const user = userEvent.setup();
    const { container } = renderWithProviders(
      <>
        <TenantSwitcher />
        <LocationProbe />
      </>,
      { store: storeWith(personalTenant, [personalTenant, orgTenant]) },
    );

    await user.click(screen.getByRole('button', { name: /Mein Garten/ }));
    await user.click(screen.getByRole('menuitem', { name: 'Garten-Einstellungen' }));

    await waitFor(() => expect(container.querySelector('[data-testid="location-probe"]')).toHaveTextContent('/tenants/settings'));
    expect(reloadMock).not.toHaveBeenCalled();
  });

  it('navigates to the create-organization route and closes the menu', async () => {
    const user = userEvent.setup();
    renderWithProviders(<TenantSwitcher />, {
      store: storeWith(personalTenant, [personalTenant, orgTenant]),
    });

    await user.click(screen.getByRole('button', { name: /Mein Garten/ }));
    await user.click(screen.getByRole('menuitem', { name: 'Organisation erstellen' }));

    expect(reloadMock).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(screen.queryByRole('menuitem', { name: 'Organisation erstellen' })).toBeNull(),
    );
  });
});
