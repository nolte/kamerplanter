import { cleanup, fireEvent, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import { identity, serveProfile, storeAs } from '../pages/plantProfile/profileServer';
import { expectNoA11yViolations } from './expectNoA11yViolations';

vi.mock('@/utils/imageNormalization', async (original) => ({
  ...(await original<object>()),
  normalizeImage: (file: File) => Promise.resolve({ file, previewUrl: 'blob:preview' }),
}));

import PhotoToProfile from '@/pages/pflanzen/profile/PhotoToProfile';

/** F-45 — axe over „Foto zum Profil“: the button, the look at the photo, and what is said afterwards. */

beforeEach(async () => {
  await i18n.changeLanguage('de');
});
afterEach(cleanup);

describe('Accessibility — a photo for the profile', () => {
  it('has no violations from the button to the result', async () => {
    serveProfile({
      stored: identity({ visibility: 'unlisted', effective_visibility: 'unlisted' }),
    });
    server.use(
      http.post('/api/v1/t/test-tenant/plant-instances/plant-1/photos', () =>
        HttpResponse.json({
          attachment_id: 'new',
          profile_event: {
            event_key: 'e9',
            visibility: 'public',
            effective_visibility: 'public',
            hidden_because: null,
          },
        }),
      ),
    );
    const { container } = renderWithProviders(
      <PhotoToProfile plantInstanceKey="plant-1" onUploaded={() => undefined} />,
      { store: storeAs('grower') },
    );
    await screen.findByTestId('photo-to-profile');
    await expectNoA11yViolations(container, { minElements: 4 });
    fireEvent.change(screen.getByTestId('photo-to-profile-camera'), {
      target: { files: [new File(['x'], 'a.jpg', { type: 'image/jpeg' })] },
    });
    await screen.findByTestId('photo-alt-text');
    await expectNoA11yViolations(screen.getByTestId('plant-photo-upload-dialog'), {
      minElements: 12,
    });
    await userEvent.click(screen.getByTestId('plant-photo-upload-confirm'));
    await screen.findByTestId('photo-on-profile');
    await expectNoA11yViolations(container, { minElements: 10 });
  });
});
