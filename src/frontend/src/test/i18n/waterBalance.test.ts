import { describe, expect, it } from 'vitest';
import deEnums from '@/i18n/locales/de/enums.json';
import dePages from '@/i18n/locales/de/pages.json';
import enEnums from '@/i18n/locales/en/enums.json';
import enPages from '@/i18n/locales/en/pages.json';

/** F-31 acceptance-5 — every label of the water-balance widget exists in German and English. */

const placeholders = (text: string) =>
  [...text.matchAll(/\{\{(\w+)\}\}/g)].map((match) => match[1]).sort();

describe.each([
  [
    'pages.irrigation.waterBalance',
    dePages.pages.irrigation.waterBalance,
    enPages.pages.irrigation.waterBalance,
  ],
  ['enums.etMethod', deEnums.enums.etMethod, enEnums.enums.etMethod],
  ['enums.etQuality', deEnums.enums.etQuality, enEnums.enums.etQuality],
  ['enums.weatherDataKind', deEnums.enums.weatherDataKind, enEnums.enums.weatherDataKind],
  [
    'enums.weatherDataKindHint',
    deEnums.enums.weatherDataKindHint,
    enEnums.enums.weatherDataKindHint,
  ],
  ['enums.etQualityHint', deEnums.enums.etQualityHint, enEnums.enums.etQualityHint],
  [
    'enums.waterBalanceFallbackReason',
    deEnums.enums.waterBalanceFallbackReason,
    enEnums.enums.waterBalanceFallbackReason,
  ],
])('%s', (_name, de: Record<string, string>, en: Record<string, string>) => {
  it('has the same keys and placeholders in both languages, none empty', () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(de).sort());
    for (const [key, text] of Object.entries(de)) {
      expect(text.trim(), key).not.toBe('');
      expect(en[key].trim(), key).not.toBe('');
      expect(placeholders(en[key]), key).toEqual(placeholders(text));
    }
  });
});
