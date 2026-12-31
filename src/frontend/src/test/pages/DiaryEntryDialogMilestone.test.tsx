import { describe, it, expect, beforeEach, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { http, HttpResponse } from 'msw';
import { server } from '@/test/mocks/server';
import { renderWithProviders, createTestStore } from '@/test/helpers';
import type { PlantDiaryEntry } from '@/api/types';
import DiaryEntryCard from '@/components/diary/DiaryEntryCard';
import DiaryEntryDialog from '@/pages/pflanzen/diary/DiaryEntryDialog';

/** REQ-051 v1.3 / REQ-055 PS-EVT-013 — what a milestone is about. */

const URL = '/api/v1/t/test-tenant/plant-instances/plant-1/diary';

function milestone(overrides: Partial<PlantDiaryEntry> = {}): PlantDiaryEntry {
  return {
    key: 'e1',
    plant_key: 'plant-1',
    entry_type: 'milestone',
    milestone_kind: 'new_leaf',
    title: 'Es wächst',
    text: 'Endlich.',
    photo_refs: [],
    tags: [],
    measurements: null,
    created_by: 'u1',
    created_at: '2026-08-03T18:22:11Z',
    updated_at: '2026-08-03T18:22:11Z',
    environment: [],
    environment_captured_at: null,
    environment_status: 'not_attempted',
    analysis_state: 'none',
    analysis_requested_at: null,
    analysis_requested_by: null,
    analysis_claimed_at: null,
    analysis_claimed_by: null,
    analysis_lease_expires_at: null,
    analysis: null,
    analysis_error: null,
    can_request_analysis: true,
    ...overrides,
  };
}

function renderDialog(entry: PlantDiaryEntry | null = null) {
  const sent: Record<string, unknown>[] = [];
  const record = async ({ request }: { request: Request }) => {
    sent.push((await request.json()) as Record<string, unknown>);
    return HttpResponse.json(milestone());
  };
  server.use(
    http.get('/api/v1/t/test-tenant/plant-instances/plant-1/environment', () =>
      HttpResponse.json(null, { status: 404 }),
    ),
    http.post(URL, record),
    http.put(`${URL}/e1`, record),
  );
  const store = createTestStore({
    tenants: {
      activeTenant: {
        key: 't1',
        name: 'Test',
        slug: 'test-tenant',
        tenant_type: 'personal',
        description: null,
        avatar_url: null,
        owner_key: 'u1',
        max_members: 5,
        created_at: null,
        updated_at: null,
        role: 'grower',
      },
      myTenants: [],
      isLoading: false,
      error: null,
    },
  });
  renderWithProviders(
    <DiaryEntryDialog
      open
      plantInstanceKey="plant-1"
      entry={entry}
      onSaved={vi.fn()}
      onClose={vi.fn()}
    />,
    { store },
  );
  return sent;
}

async function choose(user: ReturnType<typeof userEvent.setup>, field: string, option: string) {
  await user.click(await screen.findByRole('combobox', { name: field }));
  await user.click(await screen.findByRole('option', { name: option }));
}

describe('milestone kind', () => {
  beforeEach(() => i18n.changeLanguage('de'));

  it('is asked for on a milestone only, and saved with it', async () => {
    const user = userEvent.setup();
    const sent = renderDialog();
    await screen.findByRole('combobox', { name: 'Art des Eintrags' });
    expect(
      screen.queryByRole('combobox', { name: 'Art des Meilensteins' }),
    ).not.toBeInTheDocument();

    await choose(user, 'Art des Eintrags', 'Meilenstein');
    await choose(user, 'Art des Meilensteins', 'Neues Blatt');
    await user.type(screen.getByRole('textbox', { name: /Beschreibung/ }), 'Endlich.');
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({ entry_type: 'milestone', milestone_kind: 'new_leaf' });
  });

  it('can be taken back on an existing entry', async () => {
    const user = userEvent.setup();
    const sent = renderDialog(milestone());
    await choose(user, 'Art des Meilensteins', 'Keine Angabe');
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({ entry_type: 'milestone', milestone_kind: null });
  });

  it('is not sent once the entry is no milestone any more', async () => {
    const user = userEvent.setup();
    const sent = renderDialog(milestone());
    await choose(user, 'Art des Eintrags', 'Notiz');
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({ entry_type: 'note' });
    expect(sent[0]).not.toHaveProperty('milestone_kind');
  });

  it('is shown on the entry, and only when there is one', () => {
    const { rerender } = renderWithProviders(<DiaryEntryCard entry={milestone()} />);
    expect(screen.getByTestId('diary-entry-milestone-kind')).toHaveTextContent('Neues Blatt');
    rerender(<DiaryEntryCard entry={milestone({ milestone_kind: null })} />);
    expect(screen.queryByTestId('diary-entry-milestone-kind')).not.toBeInTheDocument();
  });
});
