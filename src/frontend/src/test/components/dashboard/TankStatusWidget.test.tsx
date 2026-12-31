import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { TankOverview, TankOverviewItem } from '@/api/types';
import TankStatusWidget from '@/components/dashboard/widgets/TankStatusWidget';
import { formatDateTime } from '@/utils/formatting';
import { renderWithProviders } from '../../helpers';

/** F-54 (REQ-009 §1.9) — the tanks of the garden with fill level and next maintenance step. */
const api = vi.hoisted(() => ({ getTankOverview: vi.fn() }));
vi.mock('@/api/endpoints/tanks', () => api);
const permissions = vi.hoisted(() => ({ canEdit: true }));
vi.mock('@/hooks/useTenantPermissions', () => ({ useTenantPermissions: () => permissions }));

const AT = '2026-04-28T09:00:00Z';
const EARLIER = '2026-04-20T07:30:00Z';

const tank = (fields: Partial<TankOverviewItem> = {}): TankOverviewItem => ({
  tank_key: 't1',
  tank_name: 'Zisterne',
  is_low: false,
  fill_level_percent: 72,
  fill_percent_at: AT,
  fill_level_liters: null,
  fill_liters_at: null,
  next_step: null,
  ...fields,
});
const overview = (items: TankOverviewItem[], counts: Partial<TankOverview> = {}): TankOverview => ({
  items,
  total: items.length,
  tanks_total: items.length,
  ...counts,
});

function show(configs: Record<string, unknown>[] = [{}], editMode = false) {
  return renderWithProviders(
    <>
      {configs.map((config, i) => (
        <div key={i} data-testid={`instance-${i}`}>
          <TankStatusWidget instanceId={`w${i}`} widgetKey="tank_status" config={config} editMode={editMode} />
        </div>
      ))}
    </>,
  );
}
const row = (key = 't1') => screen.findByTestId(`tank-row-${key}`);
const text = (key: string, values = {}) => i18n.t(`dashboard.widgets.tank_status.${key}`, values);

beforeEach(async () => {
  vi.clearAllMocks();
  await i18n.changeLanguage('de');
  permissions.canEdit = true;
});

describe('a tank', () => {
  it('shows percent and litres, each with the time of its own reading, and opens its page', async () => {
    api.getTankOverview.mockResolvedValue(overview([tank({ fill_level_liters: 60.5, fill_liters_at: EARLIER })]));
    show();

    const shown = await row();
    expect(shown).toHaveTextContent('Zisterne');
    expect(shown).toHaveTextContent(`72 % · ${formatDateTime(AT)}`);
    expect(shown).toHaveTextContent(`60,5 l · ${formatDateTime(EARLIER)}`);
    expect(within(shown).getByRole('link')).toHaveAttribute('href', '/standorte/tanks/t1');
    expect(within(shown).queryByText(text('low'))).not.toBeInTheDocument();
  });

  it('is marked as low by a word, not by colour alone', async () => {
    api.getTankOverview.mockResolvedValue(overview([tank({ is_low: true })]));
    show();
    expect(within(await row()).getByText(text('low'))).toBeVisible();
  });

  it('says so without a reading and without a maintenance schedule', async () => {
    api.getTankOverview.mockResolvedValue(overview([tank({ fill_level_percent: null, fill_percent_at: null })]));
    show();
    const shown = await row();
    expect(shown).toHaveTextContent('Kein Messwert');
    expect(shown).toHaveTextContent('Kein Wartungsplan');
  });

  it.each([
    ['ok', AT, 'Wasserwechsel: fällig am 28.04.2026'],
    ['due_soon', AT, 'Wasserwechsel: fällig am 28.04.2026'],
    ['overdue', AT, 'Wasserwechsel: überfällig seit 28.04.2026'],
    ['never_performed', null, 'Wasserwechsel: noch nie ausgeführt'],
  ] as const)('names its next step (%s)', async (status, next_due, expected) => {
    const next_step = { schedule_key: 's1', maintenance_type: 'water_change' as const, next_due, status };
    api.getTankOverview.mockResolvedValue(overview([tank({ next_step })]));
    show();
    expect(await row()).toHaveTextContent(expected);
  });

  it('is no link while the dashboard is arranged', async () => {
    api.getTankOverview.mockResolvedValue(overview([tank()], { total: 12, tanks_total: 12 }));
    show([{}], true);
    await row();
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
  });
});

describe('the list', () => {
  it('names how many tanks there are beyond the shown ones and leads to them', async () => {
    api.getTankOverview.mockResolvedValue(overview([tank()], { total: 12, tanks_total: 12 }));
    show();
    expect(await screen.findByRole('link', { name: text('more', { count: 11 }) })).toHaveAttribute(
      'href',
      '/standorte/tanks',
    );
  });

  it('is asked for with the setting of each instance', async () => {
    api.getTankOverview.mockImplementation(async ({ only_conspicuous }: { only_conspicuous: boolean }) =>
      only_conspicuous ? overview([], { tanks_total: 1 }) : overview([tank()]),
    );
    show([{}, { only_conspicuous: true }]);

    expect(await within(screen.getByTestId('instance-0')).findByTestId('tank-row-t1')).toBeInTheDocument();
    const quiet = screen.getByTestId('instance-1');
    expect(await within(quiet).findByText(text('nothingConspicuous'))).toBeInTheDocument();
    expect(within(quiet).queryByText(text('empty'))).not.toBeInTheDocument();
    expect(api.getTankOverview.mock.calls.map(([params]) => params)).toEqual([
      { only_conspicuous: false },
      { only_conspicuous: true },
    ]);
  });
});

describe('without tanks', () => {
  it('leads to creating one, for those who may', async () => {
    api.getTankOverview.mockResolvedValue(overview([]));
    const { unmount } = show();
    expect(await screen.findByRole('link', { name: text('add') })).toHaveAttribute('href', '/standorte/tanks');
    unmount();

    permissions.canEdit = false;
    show();
    expect(await screen.findByText(text('empty'))).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: text('add') })).not.toBeInTheDocument();
  });
});

it('waits visibly and offers a failed read again', async () => {
  const user = userEvent.setup();
  api.getTankOverview.mockRejectedValueOnce(new Error('offline')).mockResolvedValue(overview([tank()]));
  show();
  expect(screen.getByTestId('widget-tank_status-loading')).toBeInTheDocument();
  await user.click(await screen.findByRole('button', { name: i18n.t('common.retry') }));
  expect(await row()).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByTestId('widget-tank_status-error')).not.toBeInTheDocument());
});
