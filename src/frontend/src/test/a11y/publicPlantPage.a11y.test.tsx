/**
 * Axe pass for the page of a plant profile for people without an account (REQ-055 §23.6, F-42, #1094). Its behaviour
 * is covered in `pages/public/PublicPlantPage.test.tsx`.
 */

import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import { describe, it } from 'vitest';
import i18n from 'i18next';
import type { PublicPlant } from '@/api/types';
import PublicPlantPage from '@/pages/public/PublicPlantPage';
import { server } from '@/test/mocks/server';
import { ThemeContextProvider } from '@/theme';
import { expectNoA11yViolations } from './expectNoA11yViolations';

const PLANT: PublicPlant = {
  slug: 'mona',
  language: 'en',
  allow_indexing: false,
  can_report: true,
  shows_footer: true,
  profile: {
    display_name: 'Mona',
    scientific_name: 'Monstera deliciosa',
    common_name: 'Swiss cheese plant',
    cultivar: 'Thai Constellation',
    bio: 'First line',
    ambience_text: 'East window',
    origin_text: 'A cutting from a friend',
    since: '2023-04',
    location_label: 'Hamburg',
    links: [{ label: 'Blog', url: 'https://plants.example/mona' }],
    avatar_url: '/api/v1/public/media/avatar',
    header_url: '/api/v1/public/media/header',
    lifespan: null,
  },
};

async function open(answer: () => Response, shown: string) {
  server.use(http.get('*/api/v1/public/plants/:address', answer));
  const router = createMemoryRouter([{ path: '/p/:address', element: <PublicPlantPage /> }], {
    initialEntries: ['/p/mona'],
  });
  render(
    <ThemeContextProvider>
      <RouterProvider router={router} />
    </ThemeContextProvider>,
  );
  await screen.findByTestId(shown);
}

describe.each(['de', 'en'])('PublicPlantPage a11y (%s)', (language) => {
  it('profile and report form have no violations', async () => {
    await act(() => i18n.changeLanguage(language));
    await open(() => HttpResponse.json(PLANT), 'public-profile');
    await expectNoA11yViolations(document.body);
    await userEvent.click(screen.getByTestId('public-report'));
    await screen.findByTestId('public-report-dialog');
    await expectNoA11yViolations(document.body);
  });

  it.each([
    [404, 'public-not-found'],
    [502, 'public-failed'],
  ])('neither has the page without a profile (%s)', async (status, shown) => {
    await act(() => i18n.changeLanguage(language));
    await open(() => HttpResponse.json({}, { status }), shown);
    await expectNoA11yViolations(document.body);
  });
});
