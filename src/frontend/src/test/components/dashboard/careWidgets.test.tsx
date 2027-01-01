import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import type { ComponentType } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/api/errors';
import type { CareDashboardEntry, DashboardDueTasks, DashboardPlantsOverview } from '@/api/types';
import ActivePlantsWidget from '@/components/dashboard/widgets/ActivePlantsWidget';
import CareRemindersWidget from '@/components/dashboard/widgets/CareRemindersWidget';
import TasksTodayWidget from '@/components/dashboard/widgets/TasksTodayWidget';
import type { WidgetComponentProps } from '@/components/dashboard/widgetRegistry';
import { renderWithProviders } from '../../helpers';

/**
 * F-24 (REQ-009 §1.8) — the widgets that load their own data and act on it. The API modules are doubled, the shared
 * request store, the rights and the notices are the real ones.
 */
const api = vi.hoisted(() => ({
  getDueTasks: vi.fn(),
  getPlantsOverview: vi.fn(),
  getDashboard: vi.fn(),
  confirmReminder: vi.fn(),
  snoozeReminder: vi.fn(),
  completeTask: vi.fn(),
}));
vi.mock('@/api/endpoints/dashboard', () => api);
vi.mock('@/api/endpoints/careReminders', () => api);
vi.mock('@/api/endpoints/tasks', () => api);
const permissions = vi.hoisted(() => ({ canEdit: true }));
vi.mock('@/hooks/useTenantPermissions', () => ({ useTenantPermissions: () => permissions }));

const DUE: DashboardDueTasks = {
  items: [
    {
      key: 't1',
      name: 'Prune',
      name_de: 'Schneiden',
      due_date: '2026-04-20',
      urgency: 'overdue',
      plant_key: 'p1',
      plant_name: 'Aloe',
      location_key: 'bed',
      location_name: 'Beet',
    },
    {
      key: 't2',
      name: 'Clean',
      name_de: 'Putzen',
      due_date: '2026-04-29',
      urgency: 'due_today',
      plant_key: null,
      plant_name: null,
      location_key: 'bed',
      location_name: 'Beet',
    },
  ],
  has_more: false,
};

const OVERVIEW: DashboardPlantsOverview = {
  plants_active: 4,
  groups: [
    { key: 'vegetative', name: 'Vegetative', count: 3 },
    { key: null, name: null, count: 1 },
  ],
  attention_total: 1,
  attention: [{ plant_key: 'p1', plant_name: 'Aloe', overdue_tasks: 2, overdue_care: ['watering'] }],
};

const reminder = (fields: Partial<CareDashboardEntry> = {}): CareDashboardEntry => ({
  plant_key: 'p1',
  plant_name: 'Aloe',
  species_name: null,
  reminder_type: 'watering',
  urgency: 'overdue',
  due_date: '2026-04-20',
  care_profile_key: 'cp',
  task_key: null,
  location_key: 'bed',
  location_name: 'Beet',
  photo_uri: null,
  rain_deferred: false,
  occurrence: 'watering:first',
  ...fields,
});

const failure = (status: number, code: string) =>
  new ApiError(
    {
      error_id: 'e',
      error_code: code,
      message: 'x',
      details: [],
      timestamp: '',
      path: '/',
      method: 'POST',
    },
    status,
  );

type Settings = Record<string, unknown>;
function show(
  Widget: ComponentType<WidgetComponentProps>,
  widgetKey: string,
  configs: Settings[] = [{}],
  editMode = false,
) {
  return renderWithProviders(
    <>
      {configs.map((config, i) => (
        <div key={i} data-testid={`instance-${i}`}>
          <Widget instanceId={`w${i}`} widgetKey={widgetKey} config={config} editMode={editMode} />
        </div>
      ))}
    </>,
  );
}
const showTasks = (configs?: Settings[], editMode?: boolean) =>
  show(TasksTodayWidget, 'tasks_today', configs, editMode);
const showCare = (configs?: Settings[], editMode?: boolean) =>
  show(CareRemindersWidget, 'care_reminders', configs, editMode);
const showPlants = (configs?: Settings[], editMode?: boolean) =>
  show(ActivePlantsWidget, 'active_plants_summary', configs, editMode);

beforeEach(async () => {
  vi.clearAllMocks();
  await i18n.changeLanguage('de');
  permissions.canEdit = true;
  api.getDueTasks.mockResolvedValue(DUE);
  api.getPlantsOverview.mockResolvedValue(OVERVIEW);
  api.getDashboard.mockResolvedValue([reminder()]);
  api.completeTask.mockResolvedValue({});
  api.confirmReminder.mockResolvedValue({});
  api.snoozeReminder.mockResolvedValue({});
});

describe('TasksTodayWidget', () => {
  it('lists the task with plant, location, due date and urgency, and links to it', async () => {
    showTasks();

    const row = await screen.findByTestId('due-task-t1');
    expect(row).toHaveTextContent('Aloe');
    expect(row).toHaveTextContent('Beet');
    expect(row).toHaveTextContent('20.04.2026');
    expect(row).toHaveTextContent('Überfällig');
    expect(within(row).getByRole('link', { name: /Schneiden/ })).toHaveAttribute('href', '/aufgaben/tasks/t1');
    expect(screen.getByTestId('due-task-t2')).toHaveTextContent('Heute fällig');
  });

  it('asks for the settings of the instance, and for the defaults without any', async () => {
    showTasks([{}, { location_key: 'bed', limit: 3, include_overdue: false }]);

    await screen.findAllByTestId('due-task-t1');
    expect(api.getDueTasks).toHaveBeenCalledWith({ limit: 5, include_overdue: true });
    expect(api.getDueTasks).toHaveBeenCalledWith({
      location_key: 'bed',
      limit: 3,
      include_overdue: false,
    });
  });

  it('ticks a task off and loads again', async () => {
    showTasks();
    const row = await screen.findByTestId('due-task-t1');
    api.getDueTasks.mockResolvedValue({ items: [DUE.items[1]], has_more: false });

    await userEvent.click(within(row).getByRole('button', { name: /Erledigt.*Schneiden/ }));

    expect(api.completeTask).toHaveBeenCalledWith('t1', {});
    await waitFor(() => expect(screen.queryByTestId('due-task-t1')).not.toBeInTheDocument());
    expect(screen.getByTestId('due-task-t2')).toBeInTheDocument();
  });

  it('says that there are more tasks than it shows', async () => {
    api.getDueTasks.mockResolvedValue({ ...DUE, has_more: true });
    showTasks();

    expect(await screen.findByTestId('widget-tasks_today-more')).toHaveAttribute('href', '/aufgaben/queue');
  });

  it.each([
    [409, 'task.already_closed'],
    [404, 'task.missing'],
  ])('takes a task somebody else closed or deleted (%i) calmly', async (status, code) => {
    api.completeTask.mockRejectedValue(failure(status, code));
    showTasks();
    const row = await screen.findByTestId('due-task-t1');
    api.getDueTasks.mockResolvedValue({ items: [], has_more: false });

    await userEvent.click(within(row).getByRole('button', { name: /Schneiden/ }));

    expect(await screen.findByText(/inzwischen schon erledigt/)).toBeInTheDocument();
    expect(await screen.findByTestId('widget-tasks_today-empty')).toBeInTheDocument();
  });

  it('tells about any other failure and keeps the task', async () => {
    api.completeTask.mockRejectedValue(failure(500, 'INTERNAL_ERROR'));
    showTasks();
    const row = await screen.findByTestId('due-task-t1');

    await userEvent.click(within(row).getByRole('button', { name: /Schneiden/ }));

    expect(await screen.findByText(i18n.t('errors.server'))).toBeInTheDocument();
    expect(screen.getByTestId('due-task-t1')).toBeInTheDocument();
  });

  it('gives the focus back to the button after a failed action', async () => {
    let fail: (error: Error) => void = () => {};
    api.completeTask.mockReturnValue(new Promise((_, reject) => (fail = reject)));
    showTasks();
    const done = within(await screen.findByTestId('due-task-t1')).getByRole('button', {
      name: /Schneiden/,
    });
    await userEvent.click(done);
    // A browser takes the focus from a button that gets disabled, jsdom does not.
    act(() => done.blur());

    await act(async () => fail(failure(500, 'INTERNAL_ERROR')));

    await waitFor(() => expect(done).toHaveFocus());
  });

  it('names a planned watering after its run, not by its technical name', async () => {
    const planned = {
      ...DUE.items[0],
      name: 'watering:42:drip:2026-04-20',
      name_de: null,
      plant_name: null,
      location_name: 'Balkon, Beet',
      is_planned_watering: true,
      planned_run: 'Tomaten',
      planned_channel: 'drip',
    };
    api.getDueTasks.mockResolvedValue({ items: [planned], has_more: false });
    showTasks();

    const row = await screen.findByTestId('due-task-t1');
    expect(row).toHaveTextContent('Gießen nach Plan – Tomaten');
    expect(row).toHaveTextContent('Balkon, Beet · drip');
    expect(row).not.toHaveTextContent('watering:');
  });
});

describe('CareRemindersWidget', () => {
  it('lets its two buttons wrap in a narrow widget', async () => {
    showCare();
    const row = await screen.findByTestId('care-reminder-p1-watering');

    expect(within(row).getByTestId('care-reminder-confirm').parentElement).toHaveStyle({
      flexWrap: 'wrap',
    });
  });

  it('asks for the settings of the instance', async () => {
    showCare([{}, { location_key: 'bed', reminder_type: 'repotting', range_days: 7 }]);

    await screen.findAllByTestId('care-reminder-p1-watering');
    expect(api.getDashboard).toHaveBeenCalledWith({
      reminder_type: ['watering', 'fertilizing', 'repotting'],
      range_days: 3,
    });
    expect(api.getDashboard).toHaveBeenCalledWith({
      location_key: 'bed',
      reminder_type: ['repotting'],
      range_days: 7,
    });
  });

  it('confirms the reminder it shows and loads again', async () => {
    showCare();
    const row = await screen.findByTestId('care-reminder-p1-watering');
    api.getDashboard.mockResolvedValue([]);

    await userEvent.click(within(row).getByRole('button', { name: /Erledigt.*Gießen.*Aloe/ }));

    expect(api.confirmReminder).toHaveBeenCalledWith('p1', 'watering', {
      occurrence: 'watering:first',
    });
    expect(await screen.findByTestId('widget-care_reminders-empty')).toBeInTheDocument();
  });

  it('completes the open task of a reminder instead of confirming beside it', async () => {
    api.getDashboard.mockResolvedValue([reminder({ task_key: 't9' })]);
    showCare();
    const row = await screen.findByTestId('care-reminder-p1-watering');

    await userEvent.click(within(row).getByRole('button', { name: /Erledigt/ }));

    expect(api.completeTask).toHaveBeenCalledWith('t9', {});
    expect(api.confirmReminder).not.toHaveBeenCalled();
  });

  it('postpones by one day', async () => {
    showCare();
    const row = await screen.findByTestId('care-reminder-p1-watering');

    await userEvent.click(within(row).getByRole('button', { name: /Später.*Gießen.*Aloe/ }));

    expect(api.snoozeReminder).toHaveBeenCalledWith('p1', 'watering', 1, 'watering:first');
  });

  it('offers no postponing for what is not due yet', async () => {
    api.getDashboard.mockResolvedValue([reminder({ urgency: 'upcoming' })]);
    showCare();
    const row = await screen.findByTestId('care-reminder-p1-watering');

    expect(within(row).getByRole('button', { name: /Erledigt/ })).toBeInTheDocument();
    expect(within(row).queryByRole('button', { name: /Später/ })).not.toBeInTheDocument();
  });

  it('does not show a rain-deferred watering, not even as upcoming', async () => {
    api.getDashboard.mockResolvedValue([reminder({ urgency: 'upcoming', rain_deferred: true })]);
    showCare();

    expect(await screen.findByTestId('widget-care_reminders-empty')).toBeInTheDocument();
    expect(screen.queryByTestId('care-reminder-p1-watering')).not.toBeInTheDocument();
  });

  it('sends a double tap once and takes the answer of the slower one calmly', async () => {
    let finish: (value: unknown) => void = () => {};
    api.confirmReminder.mockReturnValue(new Promise((resolve) => (finish = resolve)));
    showCare([{}, {}]);
    const confirm = () => screen.getAllByRole('button', { name: /Erledigt/ });
    await waitFor(() => expect(confirm()).toHaveLength(2));

    await userEvent.click(confirm()[0]);

    // The other instance shows the same reminder: its button is off as well.
    confirm().forEach((button) => expect(button).toBeDisabled());
    api.getDashboard.mockResolvedValue([]);
    await act(async () => finish({}));
    await waitFor(() => expect(screen.getAllByTestId('widget-care_reminders-empty')).toHaveLength(2));
    expect(api.confirmReminder).toHaveBeenCalledTimes(1);
  });

  it('refreshes every instance when the reminder was answered elsewhere', async () => {
    api.confirmReminder.mockRejectedValue(failure(409, 'care_reminder.already_answered'));
    showCare([{}, { range_days: 7 }]);
    await screen.findAllByTestId('care-reminder-p1-watering');
    api.getDashboard.mockResolvedValue([]);

    await userEvent.click(screen.getAllByRole('button', { name: /Erledigt/ })[0]);

    await waitFor(() => expect(screen.getAllByTestId('widget-care_reminders-empty')).toHaveLength(2));
    expect(screen.getByText(/inzwischen schon erledigt/)).toBeInTheDocument();
  });
});

describe('an answer refused for a damaged record', () => {
  it('is an error, not "already done" (409 STORED_DOCUMENT_INVALID, #3496)', async () => {
    api.confirmReminder.mockRejectedValue(failure(409, 'STORED_DOCUMENT_INVALID'));
    showCare([{}]);
    await screen.findAllByTestId('care-reminder-p1-watering');

    await userEvent.click(screen.getAllByRole('button', { name: /Erledigt/ })[0]);

    expect(await screen.findByText(/Ein gespeicherter Datensatz ist ungültig/)).toBeInTheDocument();
    expect(screen.queryByText(/inzwischen schon erledigt/)).not.toBeInTheDocument();
  });
});

describe('ActivePlantsWidget', () => {
  it('counts per phase and links to the filtered list', async () => {
    showPlants();

    const group = await screen.findByTestId('plant-group-vegetative');
    expect(group).toHaveTextContent('Vegetativ');
    expect(group).toHaveTextContent('3');
    expect(within(group).getByRole('link')).toHaveAttribute('href', '/pflanzen/plant-instances?q=Vegetativ');
    expect(within(screen.getByTestId('plant-group-none')).queryByRole('link')).not.toBeInTheDocument();
  });

  it('names the plants that need attention, why, and links to them', async () => {
    showPlants();

    const plant = await screen.findByTestId('plant-attention-p1');
    expect(plant).toHaveTextContent('2 überfällige Aufgaben');
    expect(plant).toHaveTextContent('Gießen');
    expect(within(plant).getByRole('link', { name: /Aloe/ })).toHaveAttribute('href', '/pflanzen/plant-instances/p1');
  });

  it('groups as set', async () => {
    api.getPlantsOverview.mockResolvedValue({
      ...OVERVIEW,
      groups: [{ key: 'bed', name: 'Beet', count: 4 }],
    });
    showPlants([{ group_by: 'location' }]);

    expect(await screen.findByTestId('plant-group-bed')).toHaveTextContent('Beet');
    expect(api.getPlantsOverview).toHaveBeenCalledWith({ group_by: 'location' });
  });
});

describe('instances', () => {
  it('load the data of their own location', async () => {
    api.getDueTasks.mockImplementation(async ({ location_key }: { location_key?: string }) => ({
      items: [DUE.items[location_key === 'bed' ? 0 : 1]],
      has_more: false,
    }));
    showTasks([{ location_key: 'bed' }, { location_key: 'balcony' }]);

    expect(await within(screen.getByTestId('instance-0')).findByTestId('due-task-t1')).toBeInTheDocument();
    expect(await within(screen.getByTestId('instance-1')).findByTestId('due-task-t2')).toBeInTheDocument();
    expect(api.getDueTasks).toHaveBeenCalledTimes(2);
  });

  it('share one request when they ask the same', async () => {
    showTasks([{}, { limit: 5 }]);

    expect(await screen.findAllByTestId('due-task-t1')).toHaveLength(2);
    expect(api.getDueTasks).toHaveBeenCalledTimes(1);
  });
});

describe.each([
  ['tasks_today', showTasks, api.getDueTasks, { items: [], has_more: false }],
  ['care_reminders', showCare, api.getDashboard, []],
  [
    'active_plants_summary',
    showPlants,
    api.getPlantsOverview,
    { plants_active: 0, groups: [], attention_total: 0, attention: [] },
  ],
] as const)('%s', (widgetKey, render, load, nothing) => {
  it('tells loading, nothing to do and a failure apart, and tries again', async () => {
    load.mockReturnValueOnce(new Promise(() => {}));
    const { unmount } = render();
    expect(screen.getByTestId(`widget-${widgetKey}-loading`)).toHaveAttribute('aria-busy', 'true');
    unmount();
    await act(async () => {}); // the answer is dropped once React is done with the widget

    load.mockRejectedValueOnce(failure(500, 'INTERNAL_ERROR')).mockResolvedValue(nothing);
    render();
    await screen.findByTestId(`widget-${widgetKey}-error`);
    expect(screen.queryByTestId(`widget-${widgetKey}-empty`)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Erneut versuchen' }));
    expect(await screen.findByTestId(`widget-${widgetKey}-empty`)).toBeInTheDocument();
  });

  it('gives a viewer no action', async () => {
    permissions.canEdit = false;
    render();

    await waitFor(() => expect(screen.queryByTestId(`widget-${widgetKey}-loading`)).not.toBeInTheDocument());
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    expect(screen.getByTestId(`widget-${widgetKey}`)).toHaveTextContent('Aloe');
  });

  it('has neither links nor usable buttons while the dashboard is edited', async () => {
    render([{}], true);

    await waitFor(() => expect(screen.queryByTestId(`widget-${widgetKey}-loading`)).not.toBeInTheDocument());
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
    screen.queryAllByRole('button').forEach((button) => expect(button).toBeDisabled());
  });
});

it.each([
  ['tasks_today', showTasks, api.getDueTasks],
  ['care_reminders', showCare, api.getDashboard],
] as const)('%s says that its location is gone instead of showing everything', async (widgetKey, render, load) => {
  load.mockRejectedValue(failure(404, 'ENTITY_NOT_FOUND'));
  render([{ location_key: 'deleted' }]);

  expect(await screen.findByTestId(`widget-${widgetKey}-location-gone`)).toHaveTextContent('Standort');
  expect(screen.queryByTestId(`widget-${widgetKey}-empty`)).not.toBeInTheDocument();
});
