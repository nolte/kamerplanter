import type { TFunction } from 'i18next';
import type { CatalogueDuplicateRow } from '@/api/types';
import { formatDate, formatMonthName, formatNumber, formatWeekdayNames, humanizeSlug } from '@/utils/formatting';
import fields from './catalogueEntryFields.json';

/**
 * A shared catalogue entry in words (F-55). `catalogueEntryFields.json` says which translations the values of a field
 * have; `test_catalogue_entry_labels.py` in the backend compares it and the labels with the models.
 */
const VALUES: Record<string, string> = fields.values;
const KEYS: Record<string, string> = fields.keys;

/** A code no translation knows, e.g. a material someone entered: at least without underscores. */
const spoken = (code: string) => humanizeSlug(code.replace(/_/g, '-'));

export function fieldLabel(field: string, t: TFunction): string {
  // A field no model knows any more: say that there is one, not what the database calls it.
  return t([`pages.catalogueDuplicates.fields.${field}`, 'pages.catalogueDuplicates.fields.other']);
}

function objectText(field: string, value: object, t: TFunction): string {
  const base = KEYS[field];
  return Object.entries(value)
    .filter(([key, inner]) => !/_keys?$/.test(key) && inner !== null && inner !== '')
    .map(([key, inner]) => {
      const label = base ? t(`${base}.${key}`, { defaultValue: spoken(key) }) : fieldLabel(key, t);
      return `${label}: ${valueText(key, inner, t)}`;
    })
    .join(', ');
}

export function valueText(field: string, value: unknown, t: TFunction): string {
  const none = t('pages.catalogueDuplicates.noValue');
  if (value === null || value === undefined || value === '') return none;
  if (typeof value === 'boolean') return t(value ? 'common.yes' : 'common.no');
  if (typeof value === 'number') {
    if (field === 'months') return formatMonthName(value);
    if (field === 'weekday_schedule') return formatWeekdayNames('long')[value] ?? formatNumber(value);
    return field === 'breeding_year' ? String(value) : formatNumber(value);
  }
  if (Array.isArray(value)) {
    const nested = value.some((item) => typeof item === 'object');
    return value.map((item) => valueText(field, item, t)).join(nested ? '; ' : ', ') || none;
  }
  if (typeof value === 'object') return objectText(field, value, t) || none;
  const text = String(value);
  const base = VALUES[field];
  return base ? t(`${base}.${text}`, { defaultValue: spoken(text) }) : text;
}

/** "Entry 2 – created on 1/2/2026", the way the list numbers the entries of one name. */
export function entryName(row: CatalogueDuplicateRow, index: number, t: TFunction): string {
  const number = t('pages.catalogueDuplicates.entry', { number: index + 1 });
  return row.created_at
    ? `${number} – ${t('pages.catalogueDuplicates.createdAt', { date: formatDate(row.created_at) })}`
    : number;
}
