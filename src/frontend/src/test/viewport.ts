import { vi } from 'vitest';

/** The stubbed width and the `change` listeners of every media query list handed out, see {@link resizeViewport}. */
let currentWidth = 0;
const changeListeners = new Set<() => void>();
type ChangeListener = (event: MediaQueryListEvent) => void;

/**
 * A width-driven `matchMedia` stub (jsdom has none). MUI's `useMediaQuery` only asks `matchMedia` whether a
 * query matches, so evaluating `(min-width: …)` / `(max-width: …)` against a fixed width is enough to put the
 * shell into its phone (< md) or desktop layout. `prefers-reduced-motion` answers `reducedMotion`.
 *
 * Undo with {@link restoreViewport} in `afterEach`.
 */
export function stubViewport({ width, reducedMotion = false }: { width: number; reducedMotion?: boolean }): void {
  currentWidth = width;
  changeListeners.clear();
  window.innerWidth = width;
  window.matchMedia = ((query: string) => {
    // Evaluated on every read, so a list created before `resizeViewport` answers for the new width.
    const evaluate = (): boolean => {
      if (query.includes('prefers-reduced-motion')) {
        return reducedMotion === query.includes('reduce');
      }
      const min = /\(min-width:\s*([\d.]+)px\)/.exec(query);
      const max = /\(max-width:\s*([\d.]+)px\)/.exec(query);
      return (min === null || currentWidth >= Number(min[1])) && (max === null || currentWidth <= Number(max[1]));
    };
    // Each listener is told what a browser tells it: the list's new `matches`.
    const notifiers = new Map<ChangeListener, () => void>();
    return {
      get matches() {
        return evaluate();
      },
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: (type: string, listener: ChangeListener) => {
        if (type !== 'change' || notifiers.has(listener)) return;
        const notify = () => listener({ matches: evaluate(), media: query } as MediaQueryListEvent);
        notifiers.set(listener, notify);
        changeListeners.add(notify);
      },
      removeEventListener: (type: string, listener: ChangeListener) => {
        const notify = notifiers.get(listener);
        if (type !== 'change' || !notify) return;
        notifiers.delete(listener);
        changeListeners.delete(notify);
      },
      dispatchEvent: vi.fn(),
    } as unknown as MediaQueryList;
  }) as typeof window.matchMedia;
}

/**
 * Change the width of a viewport stubbed with {@link stubViewport} and tell every subscribed media query list,
 * the way a rotated phone or a narrowed window does. Call it inside `act`.
 */
export function resizeViewport(width: number): void {
  currentWidth = width;
  window.innerWidth = width;
  for (const listener of [...changeListeners]) listener();
}

const ORIGINAL_INNER_WIDTH = window.innerWidth;

/** Drop the stub so the next suite sees jsdom's own (absent) `matchMedia` again. */
export function restoreViewport(): void {
  window.innerWidth = ORIGINAL_INNER_WIDTH;
  // @ts-expect-error — jsdom ships no matchMedia; the stub is removed, not reset.
  delete window.matchMedia;
  changeListeners.clear();
}
