import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import deEnums from '@/i18n/locales/de/enums.json';
import dePages from '@/i18n/locales/de/pages.json';
import dePublic from '@/i18n/locales/de/publicProfile.json';
import enEnums from '@/i18n/locales/en/enums.json';
import enPages from '@/i18n/locales/en/pages.json';
import enPublic from '@/i18n/locales/en/publicProfile.json';

/**
 * PS-ACC-078 (REQ-055 §25.1, Annex M) — the way to a shared link uses everyday words.
 *
 * The groups below are the path: the tab with all its steps and dialogs, the names of the levels and tones, and the
 * page behind the link. A text for this path that is added elsewhere has to be added here too.
 */
const PATH = {
  'pages.plantIdentity': [dePages.pages.plantIdentity, enPages.pages.plantIdentity],
  'pages.publicProfile': [dePublic.pages.publicProfile, enPublic.pages.publicProfile],
  'enums.identityVisibility': [deEnums.enums.identityVisibility, enEnums.enums.identityVisibility],
  'enums.eventMode': [deEnums.enums.eventMode, enEnums.enums.eventMode],
  'pages.plantTimeline.visibility': [
    dePages.pages.plantTimeline.visibility,
    enPages.pages.plantTimeline.visibility,
  ],
  'pages.plantTimeline.hiddenBecause': [
    dePages.pages.plantTimeline.hiddenBecause,
    enPages.pages.plantTimeline.hiddenBecause,
  ],
  'enums.personalityPreset': [deEnums.enums.personalityPreset, enEnums.enums.personalityPreset],
  'enums.sincePrecision': [deEnums.enums.sincePrecision, enEnums.enums.sincePrecision],
  'enums.locationDisclosure': [deEnums.enums.locationDisclosure, enEnums.enums.locationDisclosure],
} as const;

const FORBIDDEN = [
  'Mastodon',
  'Provider',
  'Policy',
  'Timeline',
  'Handle',
  'Slug',
  'Identität',
  'unlisted',
  'Allowlist',
  'Admin',
  'Mitglied',
  'Nutzer',
];
/** Also inside a compound ("Administrator", "Nutzerkonto"), but not the verbs "handeln" or "benutzen". */
const forbidden = new RegExp(
  `(?<!\\p{L})(?:${FORBIDDEN.filter((word) => word !== 'Handle').join('|')})|(?<!\\p{L})Handles?(?!\\p{L})`,
  'iu',
);

function texts(tree: unknown, path: string): [string, string][] {
  return typeof tree === 'string'
    ? [[path, tree]]
    : Object.entries(tree as Record<string, unknown>).flatMap(([key, value]) =>
        texts(value, `${path}.${key}`),
      );
}
const german = Object.entries(PATH).flatMap(([path, [de]]) => texts(de, path));

describe('the words on the way to the link', () => {
  it('finds the words it looks for', () => {
    for (const word of FORBIDDEN) expect(`Dein ${word} hier`).toMatch(forbidden);
    expect('Der Administrator und das Nutzerkonto').toMatch(forbidden);
    expect('So handelst du, benutze das Profil').not.toMatch(forbidden);
    expect(german.length).toBeGreaterThan(200);
  });

  it('are everyday words in German', () => {
    expect(german.filter(([, text]) => forbidden.test(text))).toEqual([]);
  });

  it('address the reader as "du"', () => {
    const formal = /(?<!\p{L})(?:Ihr(?:e[nmrs]?)?|Ihnen)(?!\p{L})|(?:^|[.!?] )Sie /u;
    expect(german.filter(([, text]) => formal.test(text))).toEqual([]);
  });

  it.each(Object.entries(PATH))('exist in both languages (%s)', (path, [de, en]) => {
    expect(texts(en, path).map(([key]) => key)).toEqual(texts(de, path).map(([key]) => key));
    expect(texts(en, path).filter(([, text]) => text.trim() === '')).toEqual([]);
  });

  it('names the levels as the spec does', () => {
    expect(deEnums.enums.identityVisibility).toEqual({
      internal: 'Nur in diesem Garten',
      unlisted: 'Jeder mit dem Link',
      public: 'Für alle im Netz auffindbar',
    });
  });

  it('names what a profile does with a kind of event as the spec does', () => {
    expect(deEnums.enums.eventMode).toEqual({
      none: 'Nicht erzählen',
      review: 'Erst fragen',
      auto: 'Gleich erzählen',
    });
  });

  it.each(['de', 'en'])('are explained in the user guide (%s)', (language) => {
    const page = readFileSync(
      join(process.cwd(), `../../docs/${language}/user-guide/plant-profiles.md`),
      'utf8',
    );
    const [de, en] = PATH['enums.identityVisibility'];
    for (const level of Object.values(language === 'de' ? de : en)) expect(page).toContain(level);
    const [deModes, enModes] = PATH['enums.eventMode'];
    for (const mode of Object.values(language === 'de' ? deModes : enModes))
      expect(page).toContain(mode);
  });
});
