import { describe, it, expect } from 'vitest';
// The budget gate script is authored as an .mjs Node CLI; Vitest can import its
// pure, side-effect-free export directly (the CLI `main()` is guarded by an
// import.meta.url check, so importing it does not run the build measurement).
import { evaluateBudget, kib, lazyChunkClosure } from '../../scripts/check-bundle-budget.mjs';

/**
 * UI-NFR-003 R-013/R-014/R-015/R-028 — unit coverage for the bundle-budget
 * evaluation logic that decides whether CI fails. Exercises the pass path, the
 * hard-fail path (initial JS over budget), the CSS warn severity, and the
 * dedicated /dashboard route-chunk budget.
 */
const budget = {
  initialJsGzipKb: 490,
  initialCssGzipKb: 50,
  cssSeverity: 'error' as const,
  routeChunks: {
    dashboard: { source: 'src/pages/DashboardPage.tsx', gzipKb: 12 },
    gardenPlanner: { source: 'src/features/gardenPlanner/routes/GardenPlanRoute.tsx', gzipKb: 120 },
    gardenPlannerKonva: { source: 'src/features/gardenPlanner/renderer/KonvaPlanRenderer.tsx', gzipKb: 200 },
  },
};

const KB = 1024;

describe('the page for people without an account', () => {
  const measured = { initialJsBytes: 0, initialCssBytes: 0, dashboardBytes: null };

  it.each([
    [225, false],
    [226, true],
  ])('has a budget of its own: %i KB', (kb, failed) => {
    const result = evaluateBudget({
      ...measured,
      publicJsBytes: kb * KB,
      budget: { ...budget, publicInitialJsGzipKb: 225 },
    });
    expect(result.failed).toBe(failed);
    expect(result.checks.map((check) => check.label)).toContain('public.html initial JS (gzip)');
  });
});

describe('evaluateBudget', () => {
  it('passes when every measured payload is within budget', () => {
    const { checks, failed } = evaluateBudget({
      initialJsBytes: 400 * KB,
      initialCssBytes: 1 * KB,
      dashboardBytes: 3 * KB,
      budget,
    });
    expect(failed).toBe(false);
    expect(checks.every((c) => c.status === 'PASS')).toBe(true);
  });

  it('fails hard when the initial JS exceeds its budget (R-015)', () => {
    const { checks, failed } = evaluateBudget({
      initialJsBytes: 600 * KB,
      initialCssBytes: 1 * KB,
      dashboardBytes: 3 * KB,
      budget,
    });
    expect(failed).toBe(true);
    const jsCheck = checks.find((c) => c.requirement === 'R-013/R-015');
    expect(jsCheck?.status).toBe('FAIL');
  });

  it('fails when the /dashboard route chunk exceeds its dedicated budget (R-028)', () => {
    const { checks, failed } = evaluateBudget({
      initialJsBytes: 400 * KB,
      initialCssBytes: 1 * KB,
      dashboardBytes: 20 * KB,
      budget,
    });
    expect(failed).toBe(true);
    const dashCheck = checks.find((c) => c.requirement === 'R-028');
    expect(dashCheck?.status).toBe('FAIL');
  });

  it('omits the dashboard check when no route chunk is measured', () => {
    const { checks } = evaluateBudget({
      initialJsBytes: 400 * KB,
      initialCssBytes: 1 * KB,
      dashboardBytes: null,
      budget,
    });
    expect(checks.find((c) => c.requirement === 'R-028')).toBeUndefined();
  });

  it('fails when the garden-plan route chunk exceeds its budget (REQ-053 WP 2.3)', () => {
    const over = evaluateBudget({
      initialJsBytes: 400 * KB,
      initialCssBytes: 1 * KB,
      dashboardBytes: 3 * KB,
      gardenPlannerBytes: 130 * KB,
      budget,
    });
    expect(over.failed).toBe(true);
    expect(over.checks.find((c) => c.requirement === 'REQ-053 WP 2.3')?.status).toBe('FAIL');

    const within = evaluateBudget({
      initialJsBytes: 400 * KB,
      initialCssBytes: 1 * KB,
      dashboardBytes: 3 * KB,
      gardenPlannerBytes: 12 * KB,
      budget,
    });
    expect(within.failed).toBe(false);
  });

  it('omits the garden-plan check when its chunk is not measured', () => {
    const { checks } = evaluateBudget({
      initialJsBytes: 400 * KB,
      initialCssBytes: 1 * KB,
      dashboardBytes: 3 * KB,
      budget,
    });
    expect(checks.find((c) => c.requirement === 'REQ-053 WP 2.3')).toBeUndefined();
  });

  it('budgets the Konva renderer chunk on its own at 200 KB (REQ-053 WP 9.7, GP-NFR-003) without touching the route budget', () => {
    const base = { initialJsBytes: 400 * KB, initialCssBytes: 1 * KB, dashboardBytes: 3 * KB, gardenPlannerBytes: 110 * KB };
    const within = evaluateBudget({ ...base, konvaRendererBytes: 190 * KB, budget });
    expect(within.failed).toBe(false);
    expect(within.checks.find((c) => c.requirement === 'REQ-053 WP 9.7')?.budget).toBe(200 * KB);
    expect(within.checks.find((c) => c.requirement === 'REQ-053 WP 2.3')?.budget).toBe(120 * KB);
    const over = evaluateBudget({ ...base, konvaRendererBytes: 201 * KB, budget });
    expect(over.failed).toBe(true);
    expect(over.checks.find((c) => c.requirement === 'REQ-053 WP 9.7')?.status).toBe('FAIL');
    expect(evaluateBudget({ ...base, budget }).checks.find((c) => c.requirement === 'REQ-053 WP 9.7')).toBeUndefined();
  });

  it('measures a lazy chunk with the chunks it imports, minus what is loaded before it', () => {
    const manifest = {
      'konva.tsx': { file: 'assets/konva.js', css: ['assets/konva.css'], imports: ['_vendor-konva', 'route.tsx', '_shared'] },
      '_vendor-konva': { file: 'assets/vendor-konva.js', imports: ['_shared'] },
      'route.tsx': { file: 'assets/route.js', imports: ['_shared'] },
      _shared: { file: 'assets/shared.js' },
    };
    expect(lazyChunkClosure(manifest, 'konva.tsx', new Set(['assets/route.js', 'assets/shared.js']))?.sort()).toEqual([
      'assets/konva.css',
      'assets/konva.js',
      'assets/vendor-konva.js',
    ]);
    // Only the initial payload is certainly loaded (two pages import the chunk): the shared chunks count too.
    expect(lazyChunkClosure(manifest, 'konva.tsx', new Set(['assets/konva.css']))?.sort()).toEqual([
      'assets/konva.js',
      'assets/route.js',
      'assets/shared.js',
      'assets/vendor-konva.js',
    ]);
    expect(lazyChunkClosure(manifest, 'missing.tsx', new Set())).toBeNull();
  });

  it('treats a CSS overshoot as a non-blocking warning when cssSeverity is warn', () => {
    const warnBudget = { ...budget, cssSeverity: 'warn' as const };
    const { checks, failed } = evaluateBudget({
      initialJsBytes: 400 * KB,
      initialCssBytes: 60 * KB,
      dashboardBytes: 3 * KB,
      budget: warnBudget,
    });
    expect(failed).toBe(false);
    const cssCheck = checks.find((c) => c.requirement === 'R-014');
    expect(cssCheck?.status).toBe('WARN');
  });

  it('formats byte counts as KB', () => {
    expect(kib(1024)).toBe('1.0 KB');
    expect(kib(1536)).toBe('1.5 KB');
  });
});
