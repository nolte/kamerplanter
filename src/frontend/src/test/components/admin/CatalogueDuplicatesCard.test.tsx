import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import CatalogueDuplicatesCard from '@/components/admin/CatalogueDuplicatesCard';
import i18n, { SUPPORTED_LOCALES } from '@/i18n';
import type { CatalogueDuplicateGroup } from '@/api/types';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import de from '@/i18n/locales/de/enums.json';
import en from '@/i18n/locales/en/enums.json';

/** F-55 acceptance-4 and -6: the platform admin sees duplicated shared catalogue entries and resolves them. */

const URL = '/api/v1/admin/catalogue-duplicates';

const CULTIVAR: CatalogueDuplicateGroup = {
  catalogue: 'cultivars',
  label: 'Solanum lycopersicum / Roma',
  resolved_by: 'rename',
  rows: [
    { key: 'a', name: 'Roma', created_at: '2026-01-02T10:00:00Z', dependents: null, differences: { breeder: 'Heinz', traits: ['early'] } },
    { key: 'b', name: 'roma', created_at: null, dependents: null, differences: { breeder: null, traits: [] } },
  ],
};
const LIFECYCLE: CatalogueDuplicateGroup = {
  catalogue: 'lifecycle_configs',
  label: 'Ocimum basilicum',
  resolved_by: 'remove',
  rows: [
    { key: 'l1', name: null, created_at: null, dependents: 5, differences: {} },
    { key: 'l2', name: null, created_at: null, dependents: 1, differences: {} },
  ],
};

let groups: CatalogueDuplicateGroup[];

function refusal(errorCode: string, detail: Record<string, unknown>) {
  return HttpResponse.json(
    {
      error_id: 'err_1',
      error_code: errorCode,
      message: 'refused',
      details: [{ reason: 'refused', ...detail }],
      timestamp: '2026-01-01T00:00:00Z',
      path: '/',
      method: 'PATCH',
    },
    { status: 409 },
  );
}

beforeEach(async () => {
  await i18n.changeLanguage('de');
  groups = [CULTIVAR, LIFECYCLE];
  server.use(http.get(URL, () => HttpResponse.json(groups)));
});

afterEach(async () => {
  await i18n.changeLanguage('en');
});

describe('CatalogueDuplicatesCard — F-55', () => {
  it('lists each duplicate with its catalogue, name and differing details', async () => {
    renderWithProviders(<CatalogueDuplicatesCard />);

    const group = await screen.findByTestId('catalogue-duplicate-cultivars');
    expect(within(group).getByText('Sorten')).toBeInTheDocument();
    expect(within(group).getByRole('heading', { name: 'Solanum lycopersicum / Roma' })).toBeInTheDocument();
    const first = within(group).getByTestId('catalogue-duplicate-row-a');
    expect(first).toHaveTextContent('Züchter');
    expect(first).toHaveTextContent('Heinz');
    expect(within(group).getByTestId('catalogue-duplicate-row-b')).toHaveTextContent('keine Angabe');
    expect(screen.getByTestId('catalogue-duplicate-row-l1')).toHaveTextContent('5 Einträge hängen daran');
    expect(screen.getByTestId('catalogue-duplicate-row-l1')).toHaveTextContent('Keine abweichenden Angaben.');
  });

  it('says so when there is nothing to resolve', async () => {
    groups = [];
    renderWithProviders(<CatalogueDuplicatesCard />);

    expect(await screen.findByTestId('catalogue-duplicates-empty')).toHaveTextContent(
      'Kein gemeinsamer Katalogeintrag trägt einen Namen doppelt.',
    );
  });

  it('offers a retry when the list does not load', async () => {
    server.use(http.get(URL, () => HttpResponse.json({}, { status: 500 }), { once: true }));
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-duplicates-error-retry'));

    expect(await screen.findByTestId('catalogue-duplicate-cultivars')).toBeInTheDocument();
    expect(screen.queryByTestId('catalogue-duplicates-error')).not.toBeInTheDocument();
  });

  it('renames an entry, which then leaves the list', async () => {
    const sent: unknown[] = [];
    server.use(
      http.patch(`${URL}/cultivars/b`, async ({ request }) => {
        sent.push(await request.json());
        groups = [LIFECYCLE];
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-rename-b'));
    const input = within(await screen.findByTestId('catalogue-rename-dialog')).getByRole('textbox');
    await userEvent.clear(input);
    await userEvent.type(input, 'Roma alt');
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Umbenennen' }));

    await waitFor(() => expect(screen.queryByTestId('catalogue-duplicate-cultivars')).not.toBeInTheDocument());
    expect(sent).toEqual([{ name: 'Roma alt' }]);
  });

  it('marks the name field when the name is taken', async () => {
    server.use(
      http.patch(`${URL}/cultivars/b`, () => refusal('DUPLICATE_ENTRY', { field: 'name', code: 'DUPLICATE_ENTRY' })),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-rename-b'));
    await userEvent.type(within(await screen.findByRole('dialog')).getByRole('textbox'), ' VF');
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Umbenennen' }));

    expect(await screen.findByText('Diesen Namen trägt schon ein gemeinsamer Eintrag.')).toBeInTheDocument();
  });

  it('removes a duplicate only after a confirmation that names what goes with it', async () => {
    server.use(
      http.delete(`${URL}/lifecycle_configs/l2`, () => {
        groups = [CULTIVAR];
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-remove-l2'));
    const confirm = await screen.findByTestId('confirm-dialog-confirm');
    expect(screen.getByRole('alertdialog')).toHaveTextContent('mit seinen Wachstumsphasen');
    expect(screen.getByTestId('catalogue-duplicate-lifecycle_configs')).toBeInTheDocument();
    await userEvent.click(confirm);

    await waitFor(() =>
      expect(screen.queryByTestId('catalogue-duplicate-lifecycle_configs')).not.toBeInTheDocument(),
    );
  });

  it('says how many entries of gardens hold a duplicate', async () => {
    server.use(
      http.delete(`${URL}/lifecycle_configs/l2`, () =>
        refusal('RESOURCE_IN_USE', { field: 'key', code: 'catalogue_entry_in_use', references: 3 }),
      ),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-remove-l2'));
    await userEvent.click(await screen.findByTestId('confirm-dialog-confirm'));

    expect(
      await screen.findByText('Nicht entfernt: 3 Einträge in Gärten verweisen noch darauf.'),
    ).toBeInTheDocument();
    expect(screen.getByTestId('catalogue-duplicate-lifecycle_configs')).toBeInTheDocument();
  });

  it('names every catalogue in both languages', () => {
    expect(SUPPORTED_LOCALES).toEqual(['de', 'en']);
    expect(Object.keys(en.enums.sharedCatalogue)).toEqual(Object.keys(de.enums.sharedCatalogue));
    expect(Object.keys(de.enums.sharedCatalogue)).toHaveLength(9);
  });
});
