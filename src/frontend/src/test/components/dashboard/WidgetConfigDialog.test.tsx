import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import WidgetConfigDialog from '@/components/dashboard/WidgetConfigDialog';
import { dashboardWidgetCatalog } from '@/config/dashboardWidgetCatalog';
import { renderWithProviders } from '@/test/helpers';

/**
 * REQ-045 — per-widget configuration dialog. Covers the schema-driven field
 * rendering (text vs number, none), the draft state, and the save/cancel paths.
 */

beforeEach(() => {
  i18n.changeLanguage('de');
});

describe('WidgetConfigDialog', () => {
  it('renders a text field pre-filled from config and saves the edited draft', async () => {
    const onSave = vi.fn();
    const onClose = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <WidgetConfigDialog
        open
        widgetKey="weather_forecast"
        config={{ location: 'Berlin' }}
        onSave={onSave}
        onClose={onClose}
      />,
    );

    const input = screen.getByTestId('config-field-location') as HTMLInputElement;
    expect(input.value).toBe('Berlin');

    await user.clear(input);
    await user.type(input, 'Hamburg');
    await user.click(screen.getByTestId('widget-config-save'));

    expect(onSave).toHaveBeenCalledWith({ location: 'Hamburg' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('coerces a numeric field to a number on save', async () => {
    const onSave = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <WidgetConfigDialog
        open
        widgetKey="harvest_forecast"
        config={{}}
        onSave={onSave}
        onClose={vi.fn()}
      />,
    );

    const input = screen.getByTestId('config-field-timeframe_days') as HTMLInputElement;
    expect(input.type).toBe('number');
    await user.type(input, '14');
    await user.click(screen.getByTestId('widget-config-save'));

    expect(onSave).toHaveBeenCalledWith({ timeframe_days: 14 });
  });

  it('shows a disabled "no options" field for widgets without a config schema', async () => {
    const onSave = vi.fn();
    const onClose = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <WidgetConfigDialog
        open
        widgetKey="quick_actions"
        config={{}}
        onSave={onSave}
        onClose={onClose}
      />,
    );

    expect(
      screen.getByLabelText(i18n.t('dashboard.config.noOptions')),
    ).toBeInTheDocument();
    expect(screen.queryByTestId('config-field-location')).not.toBeInTheDocument();

    // Saving an unconfigurable widget passes the untouched config back through.
    await user.click(screen.getByTestId('widget-config-save'));
    expect(onSave).toHaveBeenCalledWith({});
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('cancel closes without saving', async () => {
    const onSave = vi.fn();
    const onClose = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <WidgetConfigDialog
        open
        widgetKey="weather_forecast"
        config={{ location: 'Berlin' }}
        onSave={onSave}
        onClose={onClose}
      />,
    );

    await user.click(screen.getByRole('button', { name: i18n.t('common.cancel') }));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(onSave).not.toHaveBeenCalled();
  });

  it('does not save a value the server would refuse, and says why', async () => {
    const onSave = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <WidgetConfigDialog open widgetKey="harvest_forecast" config={{}} onSave={onSave} onClose={vi.fn()} />,
    );
    const input = screen.getByTestId('config-field-timeframe_days');
    const max = dashboardWidgetCatalog.harvest_forecast.configSchema.timeframe_days.maximum;

    await user.type(input, String((max ?? 0) + 1));

    expect(screen.getByText(i18n.t('dashboard.config.errors.integer', { min: 1, max }))).toBeInTheDocument();
    expect(screen.getByTestId('widget-config-save')).toBeDisabled();
  });

  it('an emptied field removes the setting instead of saving 0', async () => {
    const onSave = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <WidgetConfigDialog
        open
        widgetKey="harvest_forecast"
        config={{ timeframe_days: 14 }}
        onSave={onSave}
        onClose={vi.fn()}
      />,
    );

    await user.clear(screen.getByTestId('config-field-timeframe_days'));
    await user.click(screen.getByTestId('widget-config-save'));

    expect(onSave).toHaveBeenCalledWith({});
  });

  it('keeps the dialog open with the error while the number field holds text the browser cannot read', async () => {
    const onSave = vi.fn();
    const onClose = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <WidgetConfigDialog
        open
        widgetKey="harvest_forecast"
        config={{ timeframe_days: 14 }}
        onSave={onSave}
        onClose={onClose}
      />,
    );
    const input = screen.getByTestId('config-field-timeframe_days') as HTMLInputElement;
    // "1e" in a number field: the browser reports an empty value and `badInput`, which jsdom does not implement.
    let badInput = true;
    Object.defineProperty(input, 'validity', { get: () => ({ badInput }) });

    fireEvent.input(input, { target: { value: '' } });

    expect(screen.getByText(i18n.t('dashboard.config.errors.integer', { min: 1, max: 365 }))).toBeInTheDocument();
    expect(input).toBeInvalid();
    expect(screen.getByTestId('widget-config-save')).toBeDisabled();
    await user.type(input, '{Enter}');
    expect(onSave).not.toHaveBeenCalled();
    expect(onClose).not.toHaveBeenCalled();

    badInput = false;
    fireEvent.input(input, { target: { value: '30' } });
    await user.click(screen.getByTestId('widget-config-save'));
    expect(onSave).toHaveBeenCalledWith({ timeframe_days: 30 });
  });

  it('names the allowed range before anything is wrong', () => {
    renderWithProviders(
      <WidgetConfigDialog open widgetKey="harvest_forecast" config={{}} onSave={vi.fn()} onClose={vi.fn()} />,
    );
    const input = screen.getByTestId('config-field-timeframe_days');
    expect(input).toHaveAccessibleDescription(i18n.t('dashboard.config.range', { min: 1, max: 365 }));
    expect(input).toHaveAccessibleDescription(/365/);
    expect(input).toBeValid();
  });
});
