import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import EnvironmentControlPage from '@/pages/environment/EnvironmentControlPage';
import {
  createStoreWithSmartHome,
  createTestStore,
  renderWithProviders,
  smartHomeState,
  tenantState,
} from '../helpers';
import { server } from '../mocks/server';

// Issue #587: the environment-control page is only reachable when smart home is
// enabled (route guard), and the actuator dialog now derives HA availability from
// that flag — so render it with smart home enabled.
const renderPage = () =>
  renderWithProviders(<EnvironmentControlPage />, { store: createStoreWithSmartHome() });

const T = '/api/v1/t/:tenant';

const ACTUATOR = {
  key: 'act1',
  tenant_key: 't1',
  location_key: 'loc1',
  name: 'Hauptlicht Zelt 1',
  actuator_type: 'light',
  protocol: 'home_assistant',
  ha_entity_id: 'light.growzelt_1',
  mqtt_command_topic: null,
  mqtt_state_topic: null,
  capabilities: ['on_off', 'dimmable'],
  min_value: 0,
  max_value: 100,
  unit: '%',
  current_state: 'off',
  current_value: null,
  last_state_change: null,
  is_online: true,
  last_seen: null,
  power_watts: 480,
  fail_safe_state: 'last',
  fail_safe_value: null,
  conflict_group: null,
  installed_on: null,
  notes: null,
};

function mockActuators(actuators: unknown[]) {
  server.use(http.get(`${T}/actuators`, () => HttpResponse.json(actuators)));
}

function field(scope: HTMLElement, name: string): HTMLInputElement {
  const input = within(scope).getByTestId(`form-field-${name}`).querySelector('input');
  if (!input) throw new Error(`input for ${name} not found`);
  return input as HTMLInputElement;
}

describe('EnvironmentControlPage', () => {
  beforeEach(() => {
    i18n.changeLanguage('de');
    mockActuators([]);
  });

  it('renders the title, intro and create button', async () => {
    renderPage();
    await waitFor(() =>
      expect(screen.getByTestId('create-actuator-button')).toBeInTheDocument(),
    );
    expect(screen.getByTestId('page-title')).toHaveTextContent('Umgebungssteuerung');
    expect(screen.getByText(/Aktoren/)).toBeInTheDocument();
  });

  it('shows the empty state with no actuators', async () => {
    renderPage();
    await waitFor(() =>
      expect(screen.getByText(/Noch kein Aktor angelegt/)).toBeInTheDocument(),
    );
    // The emergency-stop button is disabled while there are no actuators.
    expect(screen.getByTestId('emergency-stop-button')).toBeDisabled();
  });

  it('lists actuators with type, protocol and online chips', async () => {
    mockActuators([ACTUATOR]);
    renderPage();
    await waitFor(() =>
      expect(screen.getByTestId('actuator-card-act1')).toBeInTheDocument(),
    );
    const card = screen.getByTestId('actuator-card-act1');
    expect(within(card).getByText('Hauptlicht Zelt 1')).toBeInTheDocument();
    expect(within(card).getByText('Licht')).toBeInTheDocument();
    expect(within(card).getByText('Home Assistant')).toBeInTheDocument();
    expect(within(card).getByText('Online')).toBeInTheDocument();
    expect(within(card).getByText(/480 W/)).toBeInTheDocument();
  });

  it('sends a turn-on command', async () => {
    const user = userEvent.setup();
    mockActuators([ACTUATOR]);
    const commanded = vi.fn();
    server.use(
      http.post(`${T}/actuators/:key/command`, async ({ request }) => {
        commanded(await request.json());
        return HttpResponse.json({ key: 'ev1', success: true, new_state: 'on' });
      }),
    );
    renderPage();
    await waitFor(() => expect(screen.getByTestId('turn-on-act1')).toBeInTheDocument());
    await user.click(screen.getByTestId('turn-on-act1'));
    await waitFor(() => expect(commanded).toHaveBeenCalled());
    expect(commanded.mock.calls[0][0]).toMatchObject({ command: 'turn_on' });
  });

  it('shows the manual-task fallback message when the dispatch is queued, not sent', async () => {
    const user = userEvent.setup();
    mockActuators([ACTUATOR]);
    server.use(
      http.post(`${T}/actuators/:key/command`, () =>
        // Home Assistant unreachable — backend still returns 201 but success:false,
        // degrading gracefully to a manual fallback task (REQ-018 §6).
        // `event_source` says that the task exists.
        HttpResponse.json({ key: 'ev1', success: false, event_source: 'fallback_task', new_state: 'off' }),
      ),
    );
    renderPage();
    await waitFor(() => expect(screen.getByTestId('turn-on-act1')).toBeInTheDocument());
    await user.click(screen.getByTestId('turn-on-act1'));
    await waitFor(() =>
      expect(screen.getByText(/hinterlegt/)).toBeInTheDocument(),
    );
  });

  it('does not claim a task when none could be stored (#3463)', async () => {
    const user = userEvent.setup();
    mockActuators([ACTUATOR]);
    server.use(
      http.post(`${T}/actuators/:key/command`, () =>
        HttpResponse.json({ key: 'ev1', success: false, event_source: 'manual', new_state: 'off' }),
      ),
    );
    renderPage();
    await user.click(await screen.findByTestId('turn-on-act1'));
    expect(await screen.findByText(/wurde nicht geschaltet/)).toHaveTextContent(/keine Aufgabe/);
    expect(screen.queryByText(/hinterlegt/)).toBeNull();
  });

  it('reports a network error when a command fails to send', async () => {
    const user = userEvent.setup();
    mockActuators([ACTUATOR]);
    server.use(http.post(`${T}/actuators/:key/command`, () => HttpResponse.error()));
    renderPage();
    await waitFor(() => expect(screen.getByTestId('turn-on-act1')).toBeInTheDocument());
    await user.click(screen.getByTestId('turn-on-act1'));
    // The button becomes usable again instead of staying stuck disabled/busy.
    await waitFor(() => expect(screen.getByTestId('turn-on-act1')).toBeEnabled());
  });

  it('shows a fault icon and label for a faulted actuator', async () => {
    mockActuators([{ ...ACTUATOR, current_state: 'fault' }]);
    renderPage();
    await waitFor(() =>
      expect(screen.getByTestId('actuator-card-act1')).toBeInTheDocument(),
    );
    expect(screen.getByText(/Störung/)).toBeInTheDocument();
  });

  it('falls back to the raw value for an unrecognized current_state', async () => {
    mockActuators([{ ...ACTUATOR, current_state: 'dimming_42' }]);
    renderPage();
    await waitFor(() =>
      expect(screen.getByTestId('actuator-card-act1')).toBeInTheDocument(),
    );
    expect(screen.getByText(/dimming_42/)).toBeInTheDocument();
  });

  it('shows the unknown-state label when current_state is null', async () => {
    mockActuators([{ ...ACTUATOR, current_state: null }]);
    renderPage();
    await waitFor(() =>
      expect(screen.getByTestId('actuator-card-act1')).toBeInTheDocument(),
    );
    expect(screen.getByText(/Unbekannt/)).toBeInTheDocument();
  });

  it('opens the create dialog from the empty state action', async () => {
    const user = userEvent.setup();
    mockActuators([]);
    renderPage();
    await waitFor(() =>
      expect(screen.getByText(/Noch kein Aktor angelegt/)).toBeInTheDocument(),
    );
    await user.click(screen.getAllByText('Aktor anlegen')[0]);
    expect(await screen.findByRole('dialog')).toBeInTheDocument();
  });

  it('closes the create dialog on cancel', async () => {
    const user = userEvent.setup();
    mockActuators([]);
    renderPage();
    await user.click(await screen.findByTestId('create-actuator-button'));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByTestId('form-cancel-button'));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('runs an emergency stop after confirmation', async () => {
    const user = userEvent.setup();
    mockActuators([ACTUATOR]);
    const stopped = vi.fn();
    server.use(
      http.post(`${T}/emergency-stop`, async ({ request }) => {
        stopped(await request.json());
        return HttpResponse.json({
          scenario: 'fire_alarm',
          stopped: ['act1'],
          forced_on: [],
          failed: [],
        });
      }),
    );
    renderPage();
    await waitFor(() =>
      expect(screen.getByTestId('emergency-stop-button')).toBeEnabled(),
    );
    await user.click(screen.getByTestId('emergency-stop-button'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    await waitFor(() => expect(stopped).toHaveBeenCalled());
    expect(stopped.mock.calls[0][0]).toMatchObject({ scenario: 'fire_alarm' });
  });

  it('reports actuators the emergency stop could not reach (bulkhead isolation)', async () => {
    const user = userEvent.setup();
    mockActuators([ACTUATOR, { ...ACTUATOR, key: 'act2', name: 'Abluft' }]);
    server.use(
      http.post(`${T}/emergency-stop`, () =>
        HttpResponse.json({
          scenario: 'fire_alarm',
          stopped: ['act1'],
          forced_on: [],
          failed: ['act2'],
        }),
      ),
    );
    renderPage();
    await waitFor(() =>
      expect(screen.getByTestId('emergency-stop-button')).toBeEnabled(),
    );
    await user.click(screen.getByTestId('emergency-stop-button'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    // The failed actuator's name (not just its key) MUST be surfaced so the
    // user knows exactly which device still needs manual attention — it now
    // appears twice: once on its card, once in the failure notification.
    await waitFor(() =>
      expect(screen.getAllByText(/Abluft/).length).toBeGreaterThan(1),
    );
    expect(screen.getByText(/konnten NICHT abgeschaltet werden/)).toBeInTheDocument();
    // No manual actuator among them, so no hint about manual ones.
    expect(screen.queryByText(/Manuelle Aktoren:/)).toBeNull();
  });

  it('keeps every device to switch by hand on the page and says whether a task exists (#3463)', async () => {
    const user = userEvent.setup();
    mockActuators([
      ACTUATOR,
      { ...ACTUATOR, key: 'act2', name: 'Abluft', protocol: 'manual' },
      { ...ACTUATOR, key: 'act3', name: 'Pumpe', protocol: 'mqtt' },
    ]);
    server.use(
      http.post(`${T}/emergency-stop`, () =>
        HttpResponse.json({
          scenario: 'fire_alarm',
          stopped: ['act1'],
          forced_on: [],
          failed: ['act2', 'act3'],
          task_created: ['act2'],
        }),
      ),
    );
    renderPage();
    await waitFor(() => expect(screen.getByTestId('emergency-stop-button')).toBeEnabled());
    await user.click(screen.getByTestId('emergency-stop-button'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));

    const result = await screen.findByTestId('emergency-stop-result');
    expect(result).toHaveAttribute('role', 'alert');
    expect(result).toHaveTextContent(/2 Aktor\(en\) konnten NICHT abgeschaltet werden/);
    expect(within(result).getByTestId('emergency-failed-act2')).toHaveTextContent('Abluft (Aufgabe angelegt)');
    expect(within(result).getByTestId('emergency-failed-act3')).toHaveTextContent('Pumpe (keine Aufgabe angelegt)');
    expect(within(result).queryByText(/Hauptlicht/)).toBeNull();

    // Only the manual device keeps its state until the user reports the switch.
    expect(result).toHaveTextContent(/Manuelle Aktoren: .*„Ausschalten“/);

    // While the confirm dialog fades out, the page behind it is aria-hidden and an alert is not announced:
    // focus moves to the result once the dialog is gone.
    await waitFor(() => expect(result).toHaveFocus());
    expect(result.closest('[aria-hidden="true"]')).toBeNull();
    expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument();
    await user.click(within(result).getByRole('button', { name: 'Schließen' }));
    expect(screen.queryByTestId('emergency-stop-result')).toBeNull();
  });

  it('does not call a command "sent" when it only created a task for a manual actuator (#3463)', async () => {
    const user = userEvent.setup();
    mockActuators([{ ...ACTUATOR, protocol: 'manual' }]);
    server.use(
      http.post(`${T}/actuators/:key/command`, () =>
        HttpResponse.json({ key: 'ev1', success: true, event_source: 'fallback_task', new_state: 'on' }),
      ),
    );
    renderPage();
    await user.click(await screen.findByTestId('turn-on-act1'));
    expect(await screen.findByText(/hinterlegt/)).toBeInTheDocument();
    expect(screen.queryByText('Befehl gesendet.')).toBeNull();
  });

  it('does not claim that MQTT and manual actuators are online (#3463)', async () => {
    mockActuators([
      ACTUATOR,
      { ...ACTUATOR, key: 'act2', name: 'Pumpe', protocol: 'mqtt' },
      { ...ACTUATOR, key: 'act3', name: 'Abluft', protocol: 'manual' },
    ]);
    renderPage();
    const mqtt = await screen.findByTestId('actuator-card-act2');
    const manual = screen.getByTestId('actuator-card-act3');
    expect(within(mqtt).queryByText('Online')).toBeNull();
    expect(within(mqtt).getByText(/MQTT-Steuerung ist noch nicht verfügbar/)).toBeInTheDocument();
    expect(within(manual).queryByText('Online')).toBeNull();
    expect(within(manual).queryByText(/noch nicht verfügbar/)).toBeNull();
    expect(within(screen.getByTestId('actuator-card-act1')).getByText('Online')).toBeInTheDocument();
    expect(screen.getByText('3 Aktor(en), davon 1 online.')).toBeInTheDocument();
  });

  it('reports a network error on emergency stop', async () => {
    const user = userEvent.setup();
    mockActuators([ACTUATOR]);
    server.use(http.post(`${T}/emergency-stop`, () => HttpResponse.error()));
    renderPage();
    await waitFor(() =>
      expect(screen.getByTestId('emergency-stop-button')).toBeEnabled(),
    );
    await user.click(screen.getByTestId('emergency-stop-button'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    await waitFor(() =>
      expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument(),
    );
  });

  it('cancels the emergency-stop confirmation without sending a command', async () => {
    const user = userEvent.setup();
    mockActuators([ACTUATOR]);
    const stopped = vi.fn();
    server.use(http.post(`${T}/emergency-stop`, () => (stopped(), HttpResponse.json({}))));
    renderPage();
    await waitFor(() =>
      expect(screen.getByTestId('emergency-stop-button')).toBeEnabled(),
    );
    await user.click(screen.getByTestId('emergency-stop-button'));
    await user.click(await screen.findByTestId('confirm-dialog-cancel'));
    await waitFor(() =>
      expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument(),
    );
    expect(stopped).not.toHaveBeenCalled();
  });

  it('renders an offline actuator and sends a turn-off command', async () => {
    const user = userEvent.setup();
    mockActuators([
      { ...ACTUATOR, key: 'act2', name: 'Abluft', is_online: false, current_state: 'on', power_watts: null },
    ]);
    const commanded = vi.fn();
    server.use(
      http.post(`${T}/actuators/:key/command`, async ({ request }) => {
        commanded(await request.json());
        return HttpResponse.json({ key: 'ev2', success: true, new_state: 'off' });
      }),
    );
    renderPage();
    await waitFor(() => expect(screen.getByTestId('actuator-card-act2')).toBeInTheDocument());
    const card = screen.getByTestId('actuator-card-act2');
    expect(within(card).getByText('Offline')).toBeInTheDocument();
    await user.click(screen.getByTestId('turn-off-act2'));
    await waitFor(() => expect(commanded).toHaveBeenCalled());
    expect(commanded.mock.calls[0][0]).toMatchObject({ command: 'turn_off' });
  });

  it('shows the MQTT topic field for the mqtt protocol', async () => {
    const user = userEvent.setup();
    mockActuators([]);
    server.use(http.get(`${T}/sites`, () => HttpResponse.json([{ key: 'site1', name: 'Growroom' }])));
    renderPage();
    await user.click(await screen.findByTestId('create-actuator-button'));
    const dialog = await screen.findByRole('dialog');

    const protocolSelect = within(dialog).getByTestId('form-field-protocol');
    await user.click(within(protocolSelect).getByRole('combobox'));
    await user.click(await screen.findByRole('option', { name: 'MQTT' }));
    await waitFor(() =>
      expect(within(dialog).getByTestId('form-field-mqtt_command_topic')).toBeInTheDocument(),
    );
    // #3463: no broker client exists, so the form says so where MQTT is chosen.
    expect(within(dialog).getByTestId('mqtt-protocol-hint')).toHaveTextContent(/noch nicht verfügbar/);
    // The HA entity field is hidden for non-HA protocols.
    expect(within(dialog).queryByTestId('form-field-ha_entity_id')).toBeNull();
  });

  it('shows the manual-protocol hint instead of a protocol-specific field', async () => {
    const user = userEvent.setup();
    mockActuators([]);
    server.use(http.get(`${T}/sites`, () => HttpResponse.json([{ key: 'site1', name: 'Growroom' }])));
    renderPage();
    await user.click(await screen.findByTestId('create-actuator-button'));
    const dialog = await screen.findByRole('dialog');

    const protocolSelect = within(dialog).getByTestId('form-field-protocol');
    await user.click(within(protocolSelect).getByRole('combobox'));
    await user.click(await screen.findByRole('option', { name: 'Manuell' }));
    await waitFor(() =>
      expect(within(dialog).getByTestId('manual-protocol-hint')).toBeInTheDocument(),
    );
    expect(within(dialog).queryByTestId('form-field-ha_entity_id')).toBeNull();
    expect(within(dialog).queryByTestId('form-field-mqtt_command_topic')).toBeNull();
  });

  it('creates an actuator with the mqtt protocol and topic', async () => {
    const user = userEvent.setup();
    mockActuators([]);
    const created = vi.fn();
    server.use(
      http.get(`${T}/sites`, () => HttpResponse.json([{ key: 'site1', name: 'Growroom' }])),
      http.get(`${T}/locations`, () => HttpResponse.json([{ key: 'loc1', name: 'Zelt 1' }])),
      http.post(`${T}/locations/:key/actuators`, async ({ request }) => {
        created(await request.json());
        return HttpResponse.json({ ...ACTUATOR, key: 'new2', protocol: 'mqtt' }, { status: 201 });
      }),
    );
    renderPage();
    await user.click(await screen.findByTestId('create-actuator-button'));
    const dialog = await screen.findByRole('dialog');

    const siteSelect = within(dialog).getByTestId('form-field-site_key');
    await user.click(within(siteSelect).getByRole('combobox'));
    await user.click(await screen.findByRole('option', { name: 'Growroom' }));
    await waitFor(() =>
      expect(within(dialog).getByTestId('form-field-location_key')).toBeInTheDocument(),
    );
    const locSelect = within(dialog).getByTestId('form-field-location_key');
    await user.click(within(locSelect).getByRole('combobox'));
    await user.click(await screen.findByRole('option', { name: 'Zelt 1' }));
    await user.type(field(dialog, 'name'), 'MQTT-Pumpe');

    const protocolSelect = within(dialog).getByTestId('form-field-protocol');
    await user.click(within(protocolSelect).getByRole('combobox'));
    await user.click(await screen.findByRole('option', { name: 'MQTT' }));
    await user.type(field(dialog, 'mqtt_command_topic'), 'growroom1/pump1/set');

    await user.click(within(dialog).getByTestId('form-submit-button'));
    await waitFor(() => expect(created).toHaveBeenCalled());
    expect(created.mock.calls[0][0]).toMatchObject({
      name: 'MQTT-Pumpe',
      protocol: 'mqtt',
      mqtt_command_topic: 'growroom1/pump1/set',
    });
  });

  it('creates an actuator through the dialog', async () => {
    const user = userEvent.setup();
    mockActuators([]);
    const created = vi.fn();
    server.use(
      http.get(`${T}/sites`, () => HttpResponse.json([{ key: 'site1', name: 'Growroom' }])),
      http.get(`${T}/locations`, () =>
        HttpResponse.json([{ key: 'loc1', name: 'Zelt 1' }]),
      ),
      http.post(`${T}/locations/:key/actuators`, async ({ request }) => {
        created(await request.json());
        return HttpResponse.json({ ...ACTUATOR, key: 'new1' }, { status: 201 });
      }),
    );
    renderPage();
    await waitFor(() =>
      expect(screen.getByTestId('create-actuator-button')).toBeInTheDocument(),
    );
    await user.click(screen.getByTestId('create-actuator-button'));
    const dialog = await screen.findByRole('dialog');

    // Pick site -> location.
    const siteSelect = within(dialog).getByTestId('form-field-site_key');
    await user.click(within(siteSelect).getByRole('combobox'));
    await user.click(await screen.findByRole('option', { name: 'Growroom' }));
    await waitFor(() =>
      expect(within(dialog).getByTestId('form-field-location_key')).toBeInTheDocument(),
    );
    const locSelect = within(dialog).getByTestId('form-field-location_key');
    await user.click(within(locSelect).getByRole('combobox'));
    await user.click(await screen.findByRole('option', { name: 'Zelt 1' }));

    await user.type(field(dialog, 'name'), 'Neues Licht');
    await user.type(field(dialog, 'ha_entity_id'), 'light.new');

    await user.click(within(dialog).getByTestId('form-submit-button'));
    await waitFor(() => expect(created).toHaveBeenCalled());
    expect(created.mock.calls[0][0]).toMatchObject({
      name: 'Neues Licht',
      actuator_type: 'light',
      protocol: 'home_assistant',
    });
  });

  it('shows an error notification when the site list fails to load', async () => {
    const user = userEvent.setup();
    mockActuators([]);
    server.use(http.get(`${T}/sites`, () => HttpResponse.error()));
    renderPage();
    await user.click(await screen.findByTestId('create-actuator-button'));
    const dialog = await screen.findByRole('dialog');
    // The dialog stays open and usable — a failed site lookup must not crash it.
    expect(within(dialog).getByTestId('form-field-site_key')).toBeInTheDocument();
  });

  it('shows an error notification when the location list fails to load', async () => {
    const user = userEvent.setup();
    mockActuators([]);
    server.use(
      http.get(`${T}/sites`, () => HttpResponse.json([{ key: 'site1', name: 'Growroom' }])),
      http.get(`${T}/locations`, () => HttpResponse.error()),
    );
    renderPage();
    await user.click(await screen.findByTestId('create-actuator-button'));
    const dialog = await screen.findByRole('dialog');
    const siteSelect = within(dialog).getByTestId('form-field-site_key');
    await user.click(within(siteSelect).getByRole('combobox'));
    await user.click(await screen.findByRole('option', { name: 'Growroom' }));
    // The dialog stays open and usable — a failed location lookup must not crash it.
    await waitFor(() =>
      expect(within(dialog).getByTestId('form-field-location_key')).toBeInTheDocument(),
    );
  });

  it('shows an error notification when actuator creation fails', async () => {
    const user = userEvent.setup();
    mockActuators([]);
    server.use(
      http.get(`${T}/sites`, () => HttpResponse.json([{ key: 'site1', name: 'Growroom' }])),
      http.get(`${T}/locations`, () => HttpResponse.json([{ key: 'loc1', name: 'Zelt 1' }])),
      http.post(`${T}/locations/:key/actuators`, () => HttpResponse.error()),
    );
    renderPage();
    await user.click(await screen.findByTestId('create-actuator-button'));
    const dialog = await screen.findByRole('dialog');

    const siteSelect = within(dialog).getByTestId('form-field-site_key');
    await user.click(within(siteSelect).getByRole('combobox'));
    await user.click(await screen.findByRole('option', { name: 'Growroom' }));
    await waitFor(() =>
      expect(within(dialog).getByTestId('form-field-location_key')).toBeInTheDocument(),
    );
    const locSelect = within(dialog).getByTestId('form-field-location_key');
    await user.click(within(locSelect).getByRole('combobox'));
    await user.click(await screen.findByRole('option', { name: 'Zelt 1' }));
    await user.type(field(dialog, 'name'), 'Neues Licht');
    await user.type(field(dialog, 'ha_entity_id'), 'light.new');

    await user.click(within(dialog).getByTestId('form-submit-button'));
    // The dialog stays open on failure instead of silently closing.
    await waitFor(() => expect(screen.getByRole('dialog')).toBeInTheDocument());
  });
});

describe('EnvironmentControlPage: active emergency stop (REQ-018 §1, #3471)', () => {
  const STOP = { key: 's1', scenario: 'fire_alarm', triggered_at: '2026-12-31T10:15:00Z' };
  const INACTIVE = { active: false, stops: [], devices: [] };

  function status(extra: Record<string, unknown> = {}) {
    return {
      active: true,
      stops: [STOP, { ...STOP, key: 's2' }],
      devices: [{ actuator_key: 'act1', name: 'Hauptlicht Zelt 1', demand: 'off', fulfilled: true }],
      ...extra,
    };
  }

  function mockStatus(body: unknown) {
    server.use(http.get(`${T}/emergency-stop`, () => HttpResponse.json(body as Record<string, unknown>)));
  }

  beforeEach(() => {
    i18n.changeLanguage('de');
    mockActuators([ACTUATOR]);
  });

  it('shows scenario, time and every device, and which one still has to be switched', async () => {
    mockStatus(
      status({
        devices: [
          { actuator_key: 'act1', name: 'Licht', demand: 'off', fulfilled: true },
          { actuator_key: 'act2', name: 'Pumpe', demand: 'off', fulfilled: false },
          { actuator_key: 'act3', name: 'Dach', demand: 'hold', fulfilled: true },
          { actuator_key: 'act4', name: 'Abluft', demand: 'on', fulfilled: false },
        ],
      }),
    );
    renderPage();

    const banner = await screen.findByTestId('emergency-stop-banner');
    expect(banner).toHaveAttribute('role', 'alert');
    // Triggered twice: one line, with the first time.
    expect(within(banner).getAllByTestId('emergency-stop-scenario-fire_alarm')).toHaveLength(1);
    expect(within(banner).getByTestId('emergency-stop-scenario-fire_alarm')).toHaveTextContent(
      /^Brand, ausgelöst am .*2026/,
    );
    expect(within(banner).getByTestId('emergency-locked-act1')).toHaveTextContent('Licht: ausgeschaltet');
    expect(within(banner).getByTestId('emergency-locked-act2')).toHaveTextContent(
      'Pumpe: nicht als ausgeschaltet bestätigt, prüfe es und schalte es von Hand aus',
    );
    expect(within(banner).getByTestId('emergency-locked-act3')).toHaveTextContent('Dach: bleibt, wie es ist');
    expect(within(banner).getByTestId('emergency-locked-act4')).toHaveTextContent(/schalte es von Hand ein/);
    expect(await screen.findByTestId('actuator-locked-act1')).toHaveTextContent('Gesperrt (Notabschaltung)');
  });

  it.each([
    ['off', false, 'Zustand: Unbekannt'],
    ['off', true, 'Zustand: Aus'],
    ['on', false, 'Zustand: Ein'],
  ])('shows a stored %s on the card, confirmed: %s, as "%s"', async (stored, fulfilled, shown) => {
    mockActuators([{ ...ACTUATOR, current_state: stored }]);
    mockStatus(status({ devices: [{ actuator_key: 'act1', name: 'Licht', demand: 'off', fulfilled }] }));
    renderPage();

    await screen.findByTestId('actuator-locked-act1');
    expect(screen.getByTestId('actuator-card-act1')).toHaveTextContent(shown);
  });

  it('shows no banner and no lock without an active stop', async () => {
    renderPage();
    await screen.findByTestId('actuator-card-act1');
    expect(screen.queryByTestId('emergency-stop-banner')).toBeNull();
    expect(screen.queryByTestId('actuator-locked-act1')).toBeNull();
  });

  it('lifts the stops the person saw, only after a confirmation', async () => {
    const user = userEvent.setup();
    const lifted: unknown[] = [];
    mockStatus(status());
    server.use(
      http.post(`${T}/emergency-stop/lift`, async ({ request }) => {
        lifted.push(await request.json());
        mockStatus(INACTIVE);
        return HttpResponse.json(INACTIVE);
      }),
    );
    renderPage();
    await user.click(await screen.findByTestId('emergency-stop-lift-button'));
    expect(lifted).toEqual([]);
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));

    await waitFor(() => expect(screen.queryByTestId('emergency-stop-banner')).toBeNull());
    expect(lifted).toEqual([{ stop_keys: ['s1', 's2'] }]);
    expect(screen.getByText(/Notabschaltung aufgehoben/)).toBeInTheDocument();
  });

  it('says that the lock stays when another stop came in meanwhile', async () => {
    const user = userEvent.setup();
    mockStatus(status());
    server.use(http.post(`${T}/emergency-stop/lift`, () => HttpResponse.json(status({ stops: [STOP] }))));
    renderPage();
    await user.click(await screen.findByTestId('emergency-stop-lift-button'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    expect(await screen.findByText(/weitere Notabschaltung/)).toBeInTheDocument();
  });

  it('names the reason when the stop is still running', async () => {
    const user = userEvent.setup();
    mockStatus(status());
    server.use(
      http.post(`${T}/emergency-stop/lift`, () =>
        HttpResponse.json(
          { error_id: 'e', error_code: 'EMERGENCY_STOP_IN_PROGRESS', message: 'x', details: [] },
          { status: 409 },
        ),
      ),
    );
    renderPage();
    await user.click(await screen.findByTestId('emergency-stop-lift-button'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    expect(await screen.findByText(/läuft noch/)).toBeInTheDocument();
  });

  it('shows a viewer the stop but no release', async () => {
    mockStatus(status());
    renderWithProviders(<EnvironmentControlPage />, {
      store: createTestStore({ ...tenantState('viewer'), ...smartHomeState() }),
    });
    expect(await screen.findByTestId('emergency-stop-lift-hint')).toHaveTextContent(/Gärtner/);
    expect(screen.queryByTestId('emergency-stop-lift-button')).toBeNull();
  });

  it('asks before switching a locked device, and not for what the stop asks anyway', async () => {
    const user = userEvent.setup();
    const commands: unknown[] = [];
    mockStatus(status());
    server.use(
      http.post(`${T}/actuators/:key/command`, async ({ request }) => {
        commands.push(await request.json());
        return HttpResponse.json({ key: 'ev1', success: true, event_source: 'manual' });
      }),
    );
    renderPage();
    await screen.findByTestId('actuator-locked-act1');
    await user.click(screen.getByTestId('turn-off-act1'));
    await waitFor(() => expect(commands).toEqual([{ command: 'turn_off', value: null }]));

    await user.click(await screen.findByTestId('turn-on-act1'));
    expect(await screen.findByText(/Für „Hauptlicht Zelt 1“ gilt eine aktive Notabschaltung/)).toBeInTheDocument();
    expect(commands).toHaveLength(1);
    await user.click(screen.getByTestId('confirm-dialog-confirm'));
    await waitFor(() =>
      expect(commands[1]).toEqual({ command: 'turn_on', value: null, confirm_locked: true }),
    );
  });

  it('asks as well when the stop came in after the page was loaded', async () => {
    const user = userEvent.setup();
    const commands: { confirm_locked?: boolean }[] = [];
    server.use(
      http.post(`${T}/actuators/:key/command`, async ({ request }) => {
        const body = (await request.json()) as { confirm_locked?: boolean };
        commands.push(body);
        return body.confirm_locked
          ? HttpResponse.json({ key: 'ev1', success: true, event_source: 'manual' })
          : HttpResponse.json(
              { error_id: 'e', error_code: 'ACTUATOR_LOCKED', message: 'x', details: [] },
              { status: 409 },
            );
      }),
    );
    renderPage();
    await user.click(await screen.findByTestId('turn-on-act1'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    await waitFor(() => expect(commands).toHaveLength(2));
    expect(commands[1].confirm_locked).toBe(true);
  });

  it('says so when it cannot tell whether a stop is active', async () => {
    server.use(http.get(`${T}/emergency-stop`, () => HttpResponse.error()));
    renderPage();
    expect(await screen.findByTestId('emergency-stop-unknown')).toBeInTheDocument();
    expect(await screen.findByTestId('actuator-card-act1')).toBeInTheDocument();
  });

  it('warns when the devices are off but the lock could not be stored', async () => {
    const user = userEvent.setup();
    server.use(
      http.post(`${T}/emergency-stop`, () =>
        HttpResponse.json({
          scenario: 'fire_alarm',
          stopped: ['act1'],
          forced_on: [],
          failed: [],
          automation_locked: false,
        }),
      ),
    );
    renderPage();
    await waitFor(() => expect(screen.getByTestId('emergency-stop-button')).toBeEnabled());
    await user.click(screen.getByTestId('emergency-stop-button'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    expect(await screen.findByTestId('emergency-stop-not-locked')).toHaveTextContent(/noch einmal aus/);
    expect(screen.queryByText(/konnten NICHT/)).toBeNull();
  });
});
