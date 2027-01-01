import i18n, { markFeatureLocaleLoaded, type SupportedLocale } from '@/i18n/i18n';
import deCore from '@/i18n/locales/de/core.json';
import dePages from '@/i18n/locales/de/pages.json';
import deEnums from '@/i18n/locales/de/enums.json';
import deGlossary from '@/i18n/locales/de/glossary.json';
import dePublic from '@/i18n/locales/de/publicProfile.json';
import enCore from '@/i18n/locales/en/core.json';
import enPages from '@/i18n/locales/en/pages.json';
import enEnums from '@/i18n/locales/en/enums.json';
import enGlossary from '@/i18n/locales/en/glossary.json';
import enPublic from '@/i18n/locales/en/publicProfile.json';

/**
 * #612 — in the app the feature namespaces (`pages`, `enums`, `glossary`) are
 * code-split and dynamically imported on demand. Tests render synchronously and
 * assert on translated text, so they need every key resolvable up front. This
 * helper registers all feature bundles synchronously and marks the locales as
 * loaded, which also prevents the `languageChanged` listener from firing a
 * dynamic import (and an out-of-`act` re-render) when a test switches language.
 */
export function loadFeatureNamespacesForTests(): void {
  const bundles: Record<SupportedLocale, ReadonlyArray<Record<string, unknown>>> = {
    de: [dePages, deEnums, deGlossary, dePublic],
    // #3023 — the English core is code-split like the feature namespaces, so it is registered here too.
    en: [enCore, enPages, enEnums, enGlossary, enPublic],
  };
  for (const locale of ['de', 'en'] as const) {
    for (const bundle of bundles[locale]) {
      i18n.addResourceBundle(locale, 'translation', bundle, true, true);
    }
    markFeatureLocaleLoaded(locale);
  }
  // `resolvedLanguage` was settled at init, before the English core existed, and
  // stays on the fallback until the language is resolved again — the same step
  // `initI18n` takes after its dynamic import (#3023).
  void i18n.changeLanguage(i18n.language);
}

/** Fully merged translation objects (core + features) for DE/EN parity tests. */
export const deFull: Record<string, unknown> = {
  ...deCore,
  ...dePages,
  ...deEnums,
  ...deGlossary,
  // In both files; `addResourceBundle` merges them deeply (error codes only a page meets stay out of the core).
  errors: { ...deCore.errors, ...dePages.errors },
  pages: { ...dePages.pages, ...dePublic.pages },
  enums: { ...deEnums.enums, ...dePublic.enums },
};

export const enFull: Record<string, unknown> = {
  ...enCore,
  ...enPages,
  ...enEnums,
  ...enGlossary,
  errors: { ...enCore.errors, ...enPages.errors },
  pages: { ...enPages.pages, ...enPublic.pages },
  enums: { ...enEnums.enums, ...enPublic.enums },
};
