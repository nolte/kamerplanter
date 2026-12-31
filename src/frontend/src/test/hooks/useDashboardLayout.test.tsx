import { describe, it, expect } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';
import { Provider } from 'react-redux';
import type { ReactNode } from 'react';
import { http, HttpResponse } from 'msw';
import { server } from '@/test/mocks/server';
import { switchTenant } from '@/store/slices/tenantSlice';
import { gateTankWidgetBehindSmartHome } from '@/test/smartHomeWidget';
import { useDashboardLayout } from '@/hooks/useDashboardLayout';
import { createStoreWithExpertise, createStoreWithModuleOverrides, createTestStore, userDashboard } from '../helpers';

/**
 * REQ-045 §4.3 — useDashboardLayout hook tests.
 *
 * Covers default layout derivation from experience_level and gating logic
 * (server availability + module visibility).
 */

describe('useDashboardLayout', () => {
  it('should derive default layout from beginner experience level when no stored layout exists', () => {
    const store = createStoreWithExpertise('beginner');
    const wrapper = ({ children }: { children: ReactNode }) => (
      <Provider store={store}>{children}</Provider>
    );

    const { result } = renderHook(() => useDashboardLayout(), { wrapper });

    // Default layout should include beginner widgets
    expect(result.current.layout.widgets.length).toBeGreaterThan(0);
    const widgetKeys = result.current.layout.widgets.map((w) => w.widget_key);
    expect(widgetKeys).toContain('quick_actions');
    expect(widgetKeys).toContain('tasks_today');

    // Default layout should use deterministic instance ids (d-<key> format)
    expect(result.current.layout.widgets[0].instance_id).toMatch(/^d-/);

    // isCustomized should be false (no stored layout)
    expect(result.current.isCustomized).toBe(false);
  });

  it('should include expert widgets when experience level is expert', () => {
    const store = createStoreWithExpertise('expert');
    const wrapper = ({ children }: { children: ReactNode }) => (
      <Provider store={store}>{children}</Provider>
    );

    const { result } = renderHook(() => useDashboardLayout(), { wrapper });

    // Expert layout should include expert-only widgets
    const widgetKeys = result.current.layout.widgets.map((w) => w.widget_key);
    expect(widgetKeys).toContain('phase_timeline');
    expect(widgetKeys).toContain('ipm_alerts');
  });

  it('should mark widget as not-renderable when module is hidden (REQ-042)', () => {
    // Create store with tasks module hidden
    const store = createStoreWithModuleOverrides('beginner', { tasks: 'disabled' });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <Provider store={store}>{children}</Provider>
    );

    const { result } = renderHook(() => useDashboardLayout(), { wrapper });

    // tasks_today widget requires 'tasks' module; when hidden, should not be renderable
    expect(result.current.isWidgetRenderable('tasks_today')).toBe(false);

    // quick_actions has no requiredModule — should be renderable
    expect(result.current.isWidgetRenderable('quick_actions')).toBe(true);
  });

  it('needs no smart home for the tank widget, only its module (F-54)', () => {
    const reasonWith = (tanks: 'enabled' | 'disabled') => {
      const store = createStoreWithModuleOverrides('beginner', { tanks });
      const wrapper = ({ children }: { children: ReactNode }) => <Provider store={store}>{children}</Provider>;
      return renderHook(() => useDashboardLayout(), { wrapper }).result.current.widgetUnavailableReason('tank_status');
    };
    expect(reasonWith('enabled')).toBeNull();
    expect(reasonWith('disabled')).toBe('dashboard.gate.moduleHidden');
  });

  it('names why a widget is not available (REQ-045 §3.6)', () => {
    gateTankWidgetBehindSmartHome();
    const store = createStoreWithModuleOverrides('beginner', { tasks: 'disabled' });
    const wrapper = ({ children }: { children: ReactNode }) => <Provider store={store}>{children}</Provider>;

    const { result } = renderHook(() => useDashboardLayout(), { wrapper });

    expect(result.current.widgetUnavailableReason('tasks_today')).toBe('dashboard.gate.moduleHidden');
    expect(result.current.widgetUnavailableReason('tank_status')).toBe('dashboard.gate.smartHomeOff');
    expect(result.current.widgetUnavailableReason('experimental_x')).toBe('dashboard.gate.unknownWidget');
    expect(result.current.widgetUnavailableReason('quick_actions')).toBeNull();
  });

  it('loads the dashboards of the active tenant, and again after a tenant switch', async () => {
    const loads: string[] = [];
    server.use(
      http.get('/api/v1/t/:tenant/dashboards', () => {
        loads.push('load');
        return HttpResponse.json([userDashboard(null)]);
      }),
    );
    const garden = (slug: string) => ({ key: slug, slug, name: slug });
    const store = createTestStore({
      tenants: { myTenants: [garden('a'), garden('club')], activeTenant: garden('a'), isLoading: false, error: null },
    });
    const wrapper = ({ children }: { children: ReactNode }) => <Provider store={store}>{children}</Provider>;

    const { result } = renderHook(() => useDashboardLayout(), { wrapper });
    await waitFor(() => expect(result.current.status).toBe('ready'));
    expect(loads).toHaveLength(1);

    act(() => {
      store.dispatch(switchTenant('club'));
    });
    await waitFor(() => expect(loads).toHaveLength(2));
    await waitFor(() => expect(result.current.status).toBe('ready'));
  });
});
