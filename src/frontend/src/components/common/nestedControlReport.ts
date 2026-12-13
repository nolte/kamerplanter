/**
 * Development signal for a control nested in a linked mobile card (#3276).
 *
 * A `LinkedCard` is a `role="link"`; a button, field or second link inside it is nested interactive
 * content, and a screen reader folds its label into the card link's name. This module reports such a
 * control via `console.error` in development and tests. It is a **signal, not the enforcement**: tests do
 * not fail on `console.error`, and production builds skip the check. What enforces the rule is the static
 * guard `src/test/guards/linkedCardsHoldNoControls.test.ts`; this report covers what that scan cannot
 * resolve (components imported from another file, controls a renderer adds late).
 *
 * Lives outside `DataTableRowLink.tsx` so that file keeps exporting components only (fast refresh).
 */
import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';

/**
 * The attribute that marks an intended content link inside a linked card: a link to *another* page
 * that is part of what the card shows (a plant chip, a deep link behind a field value). Set it as
 * `data-card-content-link="true"` on the link element itself. Never for row actions — those go through
 * DataTable's `mobileCardActions`. The static guard accepts the marker only on an element that is a
 * link (`to` / `href`, or `Link` / `a`); it excuses that element alone, not what it contains.
 */
export const CARD_CONTENT_LINK_ATTRIBUTE = 'data-card-content-link';

/** Anything inside a row or card that handles its own activation (links, buttons, form fields). */
export const INTERACTIVE_DESCENDANT =
  'a[href],button,input,select,textarea,[role="button"],[role="link"],[data-row-link="true"]';

/**
 * What turns a linked card's content into nested interactive content: the selectors of
 * {@link INTERACTIVE_DESCENDANT} plus anything else in the tab order — except an element that itself
 * carries the content-link marker.
 */
const NESTED_CONTROL = [...INTERACTIVE_DESCENDANT.split(','), '[tabindex]:not([tabindex="-1"])']
  .map((selector) => `${selector}:not([${CARD_CONTENT_LINK_ATTRIBUTE}="true"])`)
  .join(',');

/** Outside a production build, a linked card that holds a control is reported (#3276). */
const REPORT_NESTED_CONTROLS = import.meta.env.DEV || import.meta.env.MODE === 'test';

/**
 * Shapes already reported: `pathname::tag`. One list page renders the same renderer for every row, so a
 * report per card would repeat the same message for every row of every list on every render.
 */
const reportedShapes = new Set<string>();

/** Forget the reported shapes — for tests that render the same shape in several cases. */
export function resetNestedControlReports(): void {
  reportedShapes.clear();
}

/**
 * Reports a control rendered inside a linked card's `role="link"`, at most once per page and offending
 * tag. Checked after every render, because a renderer may add its controls late (a permission that loads
 * after the rows). Returns the ref to put on the card element.
 */
export function useNestedControlReport(rowKey: string) {
  const ref = useRef<HTMLDivElement>(null);
  const { pathname } = useLocation();
  useEffect(() => {
    if (!REPORT_NESTED_CONTROLS || !ref.current) return;
    const nested = ref.current.querySelector(NESTED_CONTROL);
    if (!nested) return;
    const tag = nested.tagName.toLowerCase();
    const shape = `${pathname}::${tag}`;
    if (reportedShapes.has(shape)) return;
    reportedShapes.add(shape);
    console.error(
      `[DataTable] a linked mobile card on ${pathname} (first seen: row "${rowKey}") holds a <${tag}> ` +
        'inside its role="link" (nested interactive content). Render row actions through the ' +
        "DataTable's mobileCardActions prop, which places them beside the card; mark a link to another " +
        `page that is part of the card's content with ${CARD_CONTENT_LINK_ATTRIBUTE}="true" (#3276).`,
    );
  });
  return ref;
}
