import { describe, expect, it } from 'vitest';

/**
 * F-42 — `public.html`, the page for people without an account, carries nothing of the signed-in app.
 *
 * Followed are the static imports from `src/public.tsx`: what a browser loads before the first paint. A type-only import
 * is erased and does not count. The report form comes later and brings the shared form fields with it.
 */
const SOURCES = import.meta.glob(['/src/**/*.ts', '/src/**/*.tsx', '!/src/test/**'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

const IMPORT = /(?:^|\n)\s*(?:import|export)\s+(?!type\b)(?:[^'";]*?\sfrom\s+)?['"]([^'"]+)['"]/g;

function resolve(from: string, target: string): string | undefined {
  const base = target.startsWith('@/')
    ? `/src/${target.slice(2)}`
    : target.startsWith('.')
      ? new URL(target, `file://${from}`).pathname
      : undefined;
  return (
    base &&
    ['', '.ts', '.tsx', '/index.ts', '/index.tsx']
      .map((end) => base + end)
      .find((path) => path in SOURCES)
  );
}

/** Every module the entry reaches, with the one that brought it. */
function reachedFrom(entry: string): Map<string, string> {
  const reached = new Map([[entry, '']]);
  for (const path of reached.keys())
    for (const match of SOURCES[path].matchAll(IMPORT)) {
      const next = resolve(path, match[1]);
      if (next && !reached.has(next)) reached.set(next, path);
    }
  return reached;
}

const SIGNED_IN =
  /^\/src\/(store|routes|layouts|features)\/|^\/src\/api\/client\.ts$|^\/src\/App\.tsx$|serviceWorkerRegistration/;

describe('the bundle for people without an account', () => {
  it('reaches nothing of the signed-in app', () => {
    const reached = reachedFrom('/src/public.tsx');
    expect(reached.has('/src/pages/public/PublicPlantPage.tsx')).toBe(true);
    expect([...reached].filter(([path]) => SIGNED_IN.test(path))).toEqual([]);
  });

  it('never starts error tracking: an event would carry the secret part of the address', () => {
    for (const path of reachedFrom('/src/public.tsx').keys())
      if (!path.startsWith('/src/observability/'))
        expect(SOURCES[path]).not.toMatch(/\binitErrorTracking\b/);
  });

  it('would find it: the app reaches the store', () => {
    expect(
      [...reachedFrom('/src/main.tsx').keys()].some((path) => path.startsWith('/src/store/')),
    ).toBe(true);
  });
});
