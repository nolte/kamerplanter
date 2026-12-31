import type { TFunction } from 'i18next';
import type { CatalogueRefusal, CatalogueRefusalReason } from '@/api/types';

/** A shared catalogue entry in words: what it is and what it is called, never the collection's name. */
export function catalogueEntryText(catalogue: string, name: string, t: TFunction): string {
  return t('pages.tenantImports.status.catalogueEntry', {
    kind: t([`enums.catalogueEntryKind.${catalogue}`, 'enums.catalogueEntryKind.other']),
    name,
  });
}

/** The reasons of a list, each once, in the order they first occur. */
export function reasonsOf(refusals: readonly CatalogueRefusal[]): CatalogueRefusalReason[] {
  return [...new Set(refusals.map(({ reason }) => reason))];
}
