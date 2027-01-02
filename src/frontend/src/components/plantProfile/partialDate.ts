import { formatDate, formatDateWith } from '@/utils/formatting';

/** `2024`, `2024-03` or `2024-03-14`, as exact as the garden chose. */
export function partialDate(value: string): string {
  if (value.length === 4) return value;
  return value.length === 7
    ? formatDateWith(`${value}-01`, { month: 'long', year: 'numeric' })
    : formatDate(value);
}
