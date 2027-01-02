import { cleanup, screen, waitFor } from '@testing-library/react';
import { readFileSync } from 'node:fs';
import { useState } from 'react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import { isProfileNudgeEnabled } from '@/config/runtimeConfig';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import ProfileNudge from '@/pages/pflanzen/profile/ProfileNudge';
import { storeAs } from './profileServer';

/** REQ-055 PS-UX-014 (F-43) — when it is due is the server's answer (`test_plant_profile_start.py`). */

const NUDGE = '/api/v1/t/test-tenant/plant-instances/plant-1/identity/nudge';

function serve(answers: boolean[], dismissed: Response = new HttpResponse(null, { status: 204 })) {
  const seen = { asked: 0, dismissed: 0 };
  server.use(
    http.get(NUDGE, () =>
      HttpResponse.json({ is_due: answers[Math.min(seen.asked++, answers.length - 1)] }),
    ),
    http.post(`${NUDGE}/dismiss`, () => {
      seen.dismissed += 1;
      return dismissed;
    }),
    http.get('/api/v1/t/test-tenant/plant-instances/plant-1/photos', () =>
      HttpResponse.json({ photos: [], cover_photo_ref: null }),
    ),
  );
  return seen;
}

const onOpen = vi.fn();
const nudge = (occasion = '0') => (
  <ProfileNudge plantInstanceKey="plant-1" name="Mona" occasion={occasion} onOpen={onOpen} />
);

beforeEach(async () => {
  await i18n.changeLanguage('de');
  onOpen.mockReset();
});
afterEach(() => {
  cleanup();
  delete window.__RUNTIME_CONFIG__;
});

describe('the hint that a plant can have a profile', () => {
  it('shows the plant and leads to its profile', async () => {
    serve([true]);
    renderWithProviders(nudge(), { store: storeAs('grower') });
    expect(await screen.findByTestId('identity-nudge')).toHaveTextContent(
      'Gib Mona ein Profil und teil es mit Freunden.',
    );
    expect(screen.getByTestId('plant-cover-preview')).toBeVisible();
    await userEvent.click(screen.getByTestId('identity-nudge-open'));
    expect(onOpen).toHaveBeenCalledOnce();
  });

  it('is gone after "not now", which the server keeps', async () => {
    const seen = serve([true]);
    renderWithProviders(nudge(), { store: storeAs('grower') });
    await userEvent.click(await screen.findByTestId('identity-nudge-dismiss'));
    expect(screen.queryByTestId('identity-nudge')).toBeNull();
    await waitFor(() => expect(seen.dismissed).toBe(1));
  });

  it('comes back when "not now" could not be kept', async () => {
    serve([true], HttpResponse.json({}, { status: 500 }));
    renderWithProviders(nudge(), { store: storeAs('grower') });
    await userEvent.click(await screen.findByTestId('identity-nudge-dismiss'));
    expect(await screen.findByTestId('identity-nudge')).toBeVisible();
  });

  it('asks again when the plant was photographed or watered', async () => {
    const seen = serve([false, true]);
    function Page() {
      const [occasion, setOccasion] = useState(0);
      return (
        <>
          <button onClick={() => setOccasion(1)}>Foto</button>
          {nudge(String(occasion))}
        </>
      );
    }
    renderWithProviders(<Page />, { store: storeAs('grower') });
    await waitFor(() => expect(seen.asked).toBe(1));
    expect(screen.queryByTestId('identity-nudge')).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: 'Foto' }));
    expect(await screen.findByTestId('identity-nudge')).toBeVisible();
  });

  it('can be switched off by the operator', () => {
    expect(isProfileNudgeEnabled()).toBe(true);
    for (const [value, on] of [
      ['true', true],
      ['', true],
      ['false', false],
      ['False', false],
    ] as const) {
      window.__RUNTIME_CONFIG__ = { SOCIAL_NUDGE_ENABLED: value };
      expect(isProfileNudgeEnabled(), value).toBe(on);
    }
  });

  it.each([
    'docker-entrypoint.d/10-runtime-config.sh',
    'docker-entrypoint.dev.sh',
    '../../helm/kamerplanter/values.yaml',
  ])('is on by default in what %s writes', (file) => {
    expect(readFileSync(file, 'utf8')).toContain(
      'SOCIAL_NUDGE_ENABLED: "${SOCIAL_NUDGE_ENABLED:-true}"',
    );
  });
});
