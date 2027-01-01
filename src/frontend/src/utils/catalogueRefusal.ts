import type { TFunction } from 'i18next';
import type { CatalogueRefusal, CatalogueRefusalReason } from '@/api/types';
import { formatNumber } from '@/utils/formatting';

/** The most entries a record keeps (`MAX_FAILURE_ENTRIES` in the backend). */
const MAX_KEPT_ENTRIES = 200;

/** Failure codes whose `failure_entries` are `<collection>/<name>` of catalogue entries. */
const CATALOGUE_CODES: ReadonlySet<string> = new Set([
  'IMPORT_MISSING_CATALOG_ENTRIES',
  'IMPORT_AMBIGUOUS_CATALOG_ENTRIES',
  'IMPORT_SPECIES_ALREADY_EXISTS',
]);

/** What a refused record says; the import, its list entry and a record of any age have this much. */
export interface RefusedRecord {
  failure_reason: string | null;
  failure_entries: string[];
  missing_catalog_entries?: string[];
  failure_entries_total?: number | null;
  catalogue_refusals?: CatalogueRefusal[];
}

function kindText(catalogue: string, t: TFunction): string {
  return t([`enums.catalogueEntryKind.${catalogue}`, 'enums.catalogueEntryKind.other']);
}

/** A shared catalogue entry in words: what it is and what it is called, never the collection's name. */
export function catalogueEntryText(catalogue: string, name: string, t: TFunction): string {
  return t('pages.tenantImports.status.catalogueEntry', { kind: kindText(catalogue, t), name });
}

/** Whether `name` is a name; a record from before F-57 does not say so, and a bare number never is one. */
function isNamed({ name, named }: CatalogueRefusal): boolean {
  return named ?? !/^\d+$/.test(name);
}

/**
 * The entries in words, those of one catalogue together. Entries nothing names become one line with their number per
 * catalogue and reason: their key would tell nobody anything. `line` puts entry and reason together.
 */
export function refusalLines(
  refusals: readonly CatalogueRefusal[],
  t: TFunction,
  line: (entry: string, reason: CatalogueRefusalReason) => string,
): string[] {
  const catalogues = [...new Set(refusals.map(({ catalogue }) => catalogue))];
  return catalogues.flatMap((catalogue) => {
    const entries = refusals.filter((refusal) => refusal.catalogue === catalogue);
    const named = entries
      .filter(isNamed)
      .map((entry) =>
        withRecords(line(catalogueEntryText(catalogue, entry.name, t), entry.reason), entry, t),
      );
    const unnamed = entries.filter((entry) => !isNamed(entry));
    const reasons = [...new Set(unnamed.map(({ reason }) => reason))];
    return [
      ...named,
      ...reasons.map((reason) => {
        const count = unnamed.filter((entry) => entry.reason === reason).length;
        const entry = t('pages.tenantImports.status.catalogueUnnamed', {
          kind: kindText(catalogue, t),
          count,
        });
        // "without a name" already says it.
        return reason === 'unnamed' ? entry : line(entry, reason);
      }),
    ];
  });
}

function withRecords(
  text: string,
  { affected_records: count }: CatalogueRefusal,
  t: TFunction,
): string {
  return count
    ? `${text} · ${t('pages.tenantImports.status.affectedRecords', { count, formatted: formatNumber(count) })}`
    : text;
}

/** Entries that share a next step: one reason, or the care plans this installation can generate. */
export interface RefusalGroup {
  step: CatalogueRefusalReason | 'carePlan';
  refusals: CatalogueRefusal[];
}

/** The refusals by next step, in the order the steps first occur. */
export function refusalGroups(refusals: readonly CatalogueRefusal[]): RefusalGroup[] {
  const groups = new Map<RefusalGroup['step'], CatalogueRefusal[]>();
  for (const refusal of refusals) {
    const step = refusal.care_plan ? 'carePlan' : refusal.reason;
    groups.set(step, [...(groups.get(step) ?? []), refusal]);
  }
  return [...groups].map(([step, entries]) => ({ step, refusals: entries }));
}

/**
 * The catalogue entries a record was refused for; empty for any other failure. A record from before F-56 lists only
 * `<collection>/<key>`: its entries are read from there, and `legacy` says that they carry no reason of their own.
 */
export function catalogueRefusalsOf(record: RefusedRecord): {
  refusals: CatalogueRefusal[];
  legacy: boolean;
} {
  const stored = record.catalogue_refusals ?? [];
  if (stored.length > 0) return { refusals: stored, legacy: false };
  if (!CATALOGUE_CODES.has(record.failure_reason ?? '')) return { refusals: [], legacy: false };
  const refusals = rawEntriesOf(record).map((entry): CatalogueRefusal => {
    const slash = entry.indexOf('/');
    return {
      catalogue: entry.slice(0, Math.max(slash, 0)),
      name: entry.slice(slash + 1),
      reason:
        record.failure_reason === 'IMPORT_SPECIES_ALREADY_EXISTS' ? 'already_exists' : 'missing',
    };
  });
  return { refusals, legacy: refusals.length > 0 };
}

/** The entries as stored; an older record carries only the catalogue list. */
export function rawEntriesOf(record: RefusedRecord): string[] {
  return record.failure_entries.length > 0
    ? record.failure_entries
    : (record.missing_catalog_entries ?? []);
}

/** The heading over the entries: how many there are, and how many of them are listed (F-57 acceptance-5). */
export function entriesTitle(record: RefusedRecord, t: TFunction): string {
  const listed = rawEntriesOf(record).length || (record.catalogue_refusals ?? []).length;
  const total = record.failure_entries_total;
  if (total != null && total > listed) {
    return t('pages.tenantImports.status.failureEntriesOf', {
      listed: formatNumber(listed),
      total: formatNumber(total),
    });
  }
  if (total == null && listed >= MAX_KEPT_ENTRIES) {
    return t('pages.tenantImports.status.failureEntriesAtLeast', { listed: formatNumber(listed) });
  }
  return t('pages.tenantImports.status.failureEntriesTitle', { count: listed });
}
