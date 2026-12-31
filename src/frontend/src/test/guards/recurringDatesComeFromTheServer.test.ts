import ts from 'typescript';
import { describe, expect, it } from 'vitest';
import { resolveDeclaration } from './astScope';

/**
 * #1061, ADR-008 boundary 1 — the server says when something recurs; no page adds an interval to a date.
 *
 * The plant page added the watering interval to the last answer itself. After a postponement it counted the
 * interval from the postponement and showed another date than the reminder. The backend twin of this guard is
 * `scripts/check_recurrence_boundary.py`.
 *
 * **What is refused** in production code: days that carry the name of a cadence (`interval`, `cadence`,
 * `frequency`, `recurrence`, `recurring`, `snooze`, `repeat`), also behind a `const` of the
 * same file,
 * - multiplied into milliseconds or seconds (`interval_days * 86_400_000`, `* MS_PER_DAY`, `* 24 * 60 * 60 * 1000`);
 * - put into a date part (`d.setDate(d.getDate() + interval_days)`, also month, year and UTC);
 * - handed to a helper that adds days, weeks, months or years (`addDays(last, interval_days)`).
 *
 * **What it cannot see:** a cadence under a name that says nothing (`n` as a parameter), and a due date derived
 * without a cadence. Counting how many intervals fit a span (division) and polling intervals in milliseconds are
 * no dates and stay allowed.
 */

const SOURCES = import.meta.glob(['/src/**/*.ts', '/src/**/*.tsx'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

const CADENCE = /interval|cadence|frequency|recurrence|recurring|snooze|repeat/i;
const DAY_CONSTANT = /^(?:MS|MILLIS|MILLISECONDS|SECONDS)_(?:PER|IN|A)_(?:A_)?DAY$|^(?:ONE_)?DAY_(?:IN_)?(?:MS|MILLIS|SECONDS)$/i;
const DATE_PART = /^set(?:UTC)?(?:Date|Month|FullYear)$/;
const DATE_ADDER = /^add(?:Days|Weeks|Months|Years)$/;

function isProductionSource(path: string): boolean {
  return !/\.(test|spec)\.tsx?$/.test(path) && !path.endsWith('.d.ts') && !path.startsWith('/src/test/');
}

/** Whether `node` names a cadence, itself or through the `const` a name in it is bound to. */
function namesACadence(node: ts.Node, seen = new Set<string>()): boolean {
  if (ts.isIdentifier(node) || ts.isStringLiteral(node)) {
    if (CADENCE.test(node.text)) return true;
    if (!ts.isIdentifier(node) || seen.has(node.text)) return false;
    if (ts.isPropertyAccessExpression(node.parent) && node.parent.name === node) return false;
    seen.add(node.text);
    const bound = resolveDeclaration(node.text, node);
    return bound !== undefined && !ts.isFunctionLike(bound) && namesACadence(bound, seen);
  }
  return ts.forEachChild(node, (child) => namesACadence(child, seen) || undefined) ?? false;
}

/** The factors of `a * b * c`, parentheses removed. */
function factors(node: ts.Expression): ts.Expression[] {
  if (ts.isParenthesizedExpression(node)) return factors(node.expression);
  if (ts.isBinaryExpression(node) && node.operatorToken.kind === ts.SyntaxKind.AsteriskToken) {
    return [...factors(node.left), ...factors(node.right)];
  }
  return [node];
}

function isADay(parts: ts.Expression[]): boolean {
  const numbers = parts.filter(ts.isNumericLiteral).map((part) => Number(part.text));
  if (numbers.some((n) => n === 86_400_000 || n === 86_400) || (numbers.includes(24) && numbers.includes(60))) return true;
  return parts.some((part) => ts.isIdentifier(part) && DAY_CONSTANT.test(part.text));
}

function cadenceAdvances(path: string, source: string): string[] {
  if (!CADENCE.test(source)) return [];
  const file = ts.createSourceFile(path, source, ts.ScriptTarget.Latest, true, path.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
  const hits: string[] = [];
  const report = (node: ts.Node) => {
    const line = file.getLineAndCharacterOfPosition(node.getStart()).line + 1;
    hits.push(`${line}: ${node.getText().replace(/\s+/g, ' ')}`);
  };
  const visit = (node: ts.Node): void => {
    if (ts.isBinaryExpression(node) && node.operatorToken.kind === ts.SyntaxKind.AsteriskToken) {
      const parts = factors(node);
      if (isADay(parts) && parts.some((part) => namesACadence(part))) {
        report(node);
        return;
      }
    }
    if (ts.isCallExpression(node)) {
      const callee = ts.isPropertyAccessExpression(node.expression) ? node.expression.name : node.expression;
      const name = ts.isIdentifier(callee) ? callee.text : '';
      if ((DATE_PART.test(name) || DATE_ADDER.test(name)) && node.arguments.some((arg) => namesACadence(arg))) {
        report(node);
        return;
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(file);
  return hits;
}

describe('recurring dates come from the server (#1061)', () => {
  it('scans a realistic number of production sources (the glob is not empty)', () => {
    const production = Object.keys(SOURCES).filter(isProductionSource);
    expect(production.length).toBeGreaterThan(200);
    expect(production).toContain('/src/pages/pflanzen/PlantInstanceDetailPage.tsx');
  });

  it('no production source adds a cadence to a date', () => {
    const offenders = Object.entries(SOURCES)
      .filter(([path]) => isProductionSource(path))
      .flatMap(([path, source]) => cadenceAdvances(path, source).map((hit) => `${path}:${hit}`));
    expect(offenders).toEqual([]);
  });

  describe('detector', () => {
    it.each([
      'new Date(new Date(last.confirmed_at).getTime() + profile.watering_interval_days_now * 86400000);',
      'const next = last + 86_400_000 * profile.interval_days;',
      'const next = last + profile.interval_days * MS_PER_DAY;',
      'const next = last + profile.interval_days * 24 * 60 * 60 * 1000;',
      "const next = last + (profile['interval_days'] ?? 7) * DAY_MS;",
      'const n = profile.interval_days; const next = last + n * MS_PER_DAY;',
      'd.setDate(d.getDate() + profile.interval_days);',
      'd.setUTCMonth(d.getUTCMonth() + repotting_interval_months);',
      'const next = addDays(last, snooze_days);',
    ])('flags %j', (snippet) => {
      expect(cadenceAdvances('/src/x.ts', snippet)).toHaveLength(1);
    });

    it.each([
      'const end = start + phase.typical_duration_days * MS_PER_DAY;',
      'const batches = Math.floor(span / MS_PER_DAY / interval_days);',
      'const refetchInterval = 5 * 60 * 1000;',
      'setInterval(tick, 24 * 60 * 60 * 1000);',
      'd.setDate(d.getDate() + 7); const interval = 3;',
    ])('leaves %j alone', (snippet) => {
      expect(cadenceAdvances('/src/x.ts', snippet)).toEqual([]);
    });
  });
});
