import { cleanup, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import i18n from 'i18next';
import type { PlantIdentity, PlantIdentityPreview } from '@/api/types';
import PlantIdentityTab from '@/pages/pflanzen/profile/PlantIdentityTab';
import table from '@/test/fixtures/plantProfileVisibility.json';
import { renderWithProviders } from '@/test/helpers';
import { identity, serveProfile, storeAs } from './profileServer';

/**
 * F-43 — who can see a profile, in every combination. The table is what the server answers
 * (`test_plant_profile_visibility_table.py` holds it against the service); here the card has to say the same. A new
 * status is a row without an entry in `BANNER` first.
 */

interface Row {
  seen_by: 'nobody' | 'garden' | 'link' | 'everybody';
  status_reason: PlantIdentity['status_reason'];
  effective_visibility: PlantIdentity['visibility'];
  visibility_restriction: PlantIdentity['visibility_restriction'];
  preview_hidden_because: PlantIdentityPreview['hidden_because'];
  withheld_names: string[];
  link: string | null;
}

const LEVEL = {
  internal: 'Nur in diesem Garten',
  unlisted: 'Jeder mit dem Link',
  public: 'Für alle im Netz auffindbar',
};
const BANNER: Record<string, string | null> = {
  active: null,
  paused: 'identity-paused-banner',
  archived: 'identity-archive-banner',
  suspended: 'identity-suspended-banner',
};

beforeEach(async () => {
  await i18n.changeLanguage('de');
});
afterEach(cleanup);

describe('who can see the profile', () => {
  it.each(Object.entries(table) as [string, Row][])('%s', async (combination, row) => {
    const [status, visibility, what] = combination.split(' ') as [
      PlantIdentity['status'] | 'deleted',
      PlantIdentity['visibility'],
      string,
    ];
    if (status === 'deleted') {
      expect(row.seen_by).toBe('nobody');
      return;
    }
    expect(BANNER, `what the card says about "${status}"`).toHaveProperty(status);
    const preview: Partial<PlantIdentityPreview> = {
      hidden_because: row.preview_hidden_because,
      withheld_names: row.withheld_names as PlantIdentityPreview['withheld_names'],
      ...(row.preview_hidden_because ? { profile: null } : {}),
    };
    const { status_reason, effective_visibility, visibility_restriction } = row;
    serveProfile({
      preview,
      stored: identity({
        status,
        status_reason,
        visibility,
        effective_visibility,
        visibility_restriction,
      }),
    });
    renderWithProviders(
      <PlantIdentityTab plantInstanceKey="plant-1" removed={what === 'removed_plant'} />,
      { store: storeAs('grower') },
    );
    await screen.findByTestId('identity-preview');

    const isSeen = row.seen_by === 'link' || row.seen_by === 'everybody';
    expect(row.link !== null, 'a link exactly where somebody can open it').toBe(isSeen);
    const isShared = visibility !== 'internal';
    const canBeShared = row.preview_hidden_because === null && visibility_restriction === null;
    const text = () => screen.getByTestId('identity-card').textContent;
    const says = (words: RegExp) => words.test(text());
    await waitFor(() =>
      expect({
        level: screen.getByTestId('identity-level-chip').textContent,
        link: screen.queryByTestId('identity-link') !== null,
        preview: /So sehen es andere|So würde es|So sieht es dein Garten/.exec(text())?.[0],
        othersSeeIt: says(/kann das Profil sehen|funktioniert weiter|sieht es weiter/),
        othersDoNot: says(/Andere sehen es|sieht (es )?nur dein Garten/),
        asksToConfirm: screen.queryByTestId('identity-confirm-level') !== null,
        namesMissing: screen.queryByTestId('identity-withheld-names') !== null,
        banners: Object.values(BANNER).filter((id) => id !== null && screen.queryByTestId(id)),
      }).toEqual({
        level: LEVEL[effective_visibility],
        link: isSeen,
        preview: isSeen
          ? 'So sehen es andere'
          : !isShared && canBeShared
            ? 'So würde es'
            : 'So sieht es dein Garten',
        othersSeeIt: isSeen,
        othersDoNot: !isSeen && (isShared || status === 'suspended'),
        asksToConfirm: visibility_restriction === 'not_confirmed' && status !== 'suspended',
        namesMissing: isSeen && row.withheld_names.length > 0,
        banners: [BANNER[status]].filter((id) => id !== null),
      }),
    );
  });
});
