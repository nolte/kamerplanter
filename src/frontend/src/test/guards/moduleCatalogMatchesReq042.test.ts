/// <reference types="node" />
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import type { ExperienceLevel } from '@/api/types';
import { moduleCatalog } from '@/config/moduleCatalog';

/**
 * #3318 — the module table in REQ-042 §1.3 and `moduleCatalog.ts` are one catalog, kept in two places.
 *
 * Nothing compared them, so the table listed modules the code never had (`care`, `sensors`,
 * `smart_home`), missed modules it does have (`aquaponics`, `overwintering`, `phases`, ...) and showed
 * example paths that are not routes. This guard fails on a difference in either direction:
 *
 * - every catalog entry has a row, and every row is a catalog entry;
 * - per module: default level, core flag, smart-home gate (`¹` = `requiresSmartHome`) and the set of
 *   navigation paths are equal. The path column holds nothing but the code's paths;
 * - a row marked "geplant (REQ-...), noch nicht im Code" is exempt, but only while the code really
 *   does not have the module.
 *
 * Label and category are not compared: the table shows German display text, the code i18n keys.
 */

const SPEC_PATH = join('spec', 'req', 'REQ-042_Modulare-Feature-Sichtbarkeit.md');
const LEVELS: readonly ExperienceLevel[] = ['beginner', 'intermediate', 'expert'];
/** Cells are read by position, so the whole header is pinned, not only the path column. */
const HEADER_CELLS = ['Modul-Key', 'Label', 'Kategorie', 'Default-Level', 'Core', 'Navigationspfade'];
const KEY_HEADER = HEADER_CELLS[0];
const COLUMN_COUNT = HEADER_CELLS.length;
const CORE_MARK = '✓';
const SMART_HOME_MARK = '¹';
/** The label of a row that is specified but not implemented yet; it must name its REQ. */
const PLANNED_MARKER = /geplant \(REQ-\d{3}\), noch nicht im Code/;
/**
 * The rows that carry the marker today. `social` (REQ-055) stays in the table by decision (#3318 D3);
 * when the module is registered, its marker goes and this list shrinks with it.
 */
const PLANNED_TODAY = ['social'];

/** Walk up from this file to the checkout root; a missing spec throws instead of skipping. */
function readFromCheckoutRoot(relative: string): string {
  let directory = dirname(fileURLToPath(import.meta.url));
  for (;;) {
    const candidate = join(directory, relative);
    if (existsSync(candidate)) return readFileSync(candidate, 'utf-8');
    const parent = dirname(directory);
    if (parent === directory) throw new Error(`checkout root not found; ${relative} is unreachable from here`);
    directory = parent;
  }
}

/** The text of `### 1.3` up to the next `##` or `###` heading. */
function section13(markdown: string): string {
  const start = markdown.search(/^### 1\.3\b/m);
  if (start < 0) throw new Error('REQ-042 has no "### 1.3" heading');
  // Skip the whole `### ` prefix: a leftover `## ` would match the end pattern at once.
  const rest = markdown.slice(start + '### '.length);
  const end = rest.search(/^#{2,3} /m);
  return end < 0 ? rest : rest.slice(0, end);
}

function cells(row: string): string[] {
  return row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
}

/**
 * The table whose first header cell is `Modul-Key`. Prose around it is not read, but a table line
 * that follows the table's end in §1.3 is `stray`: a module row behind a blank line, or a second
 * module table, would read as part of the catalog and be compared with nothing.
 */
function moduleTable(text: string): { header: string[]; rows: string[][]; stray: string[] } {
  const lines = text.split('\n');
  const at = lines.findIndex((line) => line.trim().startsWith('|') && cells(line)[0] === KEY_HEADER);
  if (at < 0) throw new Error(`REQ-042 §1.3 has no table with a "${KEY_HEADER}" header`);
  const rows: string[][] = [];
  const stray: string[] = [];
  let inTable = true;
  for (const line of lines.slice(at + 1)) {
    if (!line.trim().startsWith('|')) {
      inTable = false;
    } else if (!inTable) {
      stray.push(line.trim());
    } else {
      const row = cells(line);
      if (!row.every((c) => /^:?-+:?$/.test(c))) rows.push(row);
    }
  }
  return { header: cells(lines[at] ?? ''), rows, stray };
}

interface ModuleRow {
  key: string;
  level: ExperienceLevel;
  core: boolean;
  /** True when the level reads e.g. `beginner¹` — the module follows the smart-home switch. */
  smartHome: boolean;
  navPaths: string[];
  /** True when the label says the module is specified but not in the code yet. */
  planned: boolean;
}

interface ParsedCatalog {
  header: string[];
  rows: ModuleRow[];
  problems: string[];
}

/** Parse the §1.3 table; malformed cells are reported in `problems`, never silently skipped. */
function parseReq042Catalog(markdown: string): ParsedCatalog {
  const { header, rows: rawRows, stray } = moduleTable(section13(markdown));
  const problems = stray.map((line) => `table line after the end of the module table: "${line}"`);
  const rows: ModuleRow[] = [];

  for (const raw of rawRows) {
    const [keyCell = '', label = '', , levelCell = '', coreCell = '', pathCell = ''] = raw;
    const key = /^`([^`]+)`$/.exec(keyCell)?.[1];
    if (!key || raw.length !== COLUMN_COUNT) {
      problems.push(`unreadable row "${raw.join(' | ')}"`);
      continue;
    }
    if (rows.some((row) => row.key === key)) {
      problems.push(`${key}: listed twice`);
      continue;
    }
    const smartHome = levelCell.endsWith(SMART_HOME_MARK);
    const levelName = smartHome ? levelCell.slice(0, -SMART_HOME_MARK.length) : levelCell;
    const level = LEVELS.find((l) => l === levelName);
    if (!level) {
      problems.push(`${key}: unknown default level "${levelCell}"`);
      continue;
    }
    if (coreCell !== CORE_MARK && coreCell !== '') {
      problems.push(`${key}: the core cell is neither "${CORE_MARK}" nor empty: "${coreCell}"`);
    }
    const navPaths = Array.from(pathCell.matchAll(/`([^`]*)`/g), (match) => match[1] ?? '');
    const leftover = pathCell.replace(/`[^`]*`/g, '').replace(/[,\s]+/g, ' ').trim();
    if (leftover) problems.push(`${key}: the path column holds more than paths: "${leftover}"`);
    if (navPaths.length === 0) problems.push(`${key}: no navigation path`);
    for (const path of navPaths) {
      if (!path.startsWith('/')) problems.push(`${key}: "${path}" is not a path`);
    }
    rows.push({
      key,
      level,
      core: coreCell === CORE_MARK,
      smartHome,
      navPaths,
      planned: PLANNED_MARKER.test(label),
    });
  }

  return { header, rows, problems };
}

interface CatalogEntry {
  defaultLevel: ExperienceLevel;
  core: boolean;
  navPaths: readonly string[];
  requiresSmartHome?: boolean;
}

function asSet(paths: readonly string[]): string {
  return [...new Set(paths)].sort().join(', ');
}

/** Differences between the table and the catalog, one line per differing attribute. */
function catalogDrift(rows: readonly ModuleRow[], catalog: Record<string, CatalogEntry>): string[] {
  const drift: string[] = [];
  const code = new Map(Object.entries(catalog));
  const specKeys = new Set(rows.map((row) => row.key));

  for (const key of code.keys()) {
    if (!specKeys.has(key)) drift.push(`${key}: in moduleCatalog, no row in REQ-042 §1.3`);
  }
  for (const row of rows) {
    const { key } = row;
    const entry = code.get(key);
    if (row.planned) {
      if (entry) drift.push(`${key}: marked as planned in REQ-042 §1.3, but in moduleCatalog — remove the marker`);
      continue;
    }
    if (!entry) {
      drift.push(`${key}: row in REQ-042 §1.3, not in moduleCatalog`);
      continue;
    }
    const compare = (attribute: string, spec: string | boolean, actual: string | boolean): void => {
      if (spec !== actual) drift.push(`${key}: ${attribute} is ${spec} in REQ-042 §1.3, ${actual} in moduleCatalog`);
    };
    compare('default level', row.level, entry.defaultLevel);
    compare('core', row.core, entry.core);
    compare('smart-home gate', row.smartHome, Boolean(entry.requiresSmartHome));
    compare('path set', asSet(row.navPaths), asSet(entry.navPaths));
    const repeated = row.navPaths.filter((path, i) => row.navPaths.indexOf(path) !== i);
    if (repeated.length > 0) drift.push(`${key}: REQ-042 §1.3 repeats ${asSet(repeated)}`);
  }
  return drift;
}

describe('REQ-042 §1.3 module table matches moduleCatalog.ts (#3318)', () => {
  const parsed = parseReq042Catalog(readFromCheckoutRoot(SPEC_PATH));

  it('parses the table without unreadable cells', () => {
    expect(parsed.problems).toEqual([]);
    // An empty or truncated parse must not pass as "no problems".
    expect(parsed.rows.filter((row) => !row.planned).length).toBeGreaterThanOrEqual(25);
  });

  it('has the six columns the rows are read by, the last one the paths themselves, not examples', () => {
    expect(parsed.header).toEqual(HEADER_CELLS);
  });

  it('marks exactly the known rows as planned', () => {
    // A marker on any other row would exempt it from every comparison below.
    expect(parsed.rows.filter((row) => row.planned).map((row) => row.key)).toEqual(PLANNED_TODAY);
  });

  it('has the same modules with the same level, core flag, smart-home gate and paths', () => {
    expect(catalogDrift(parsed.rows, moduleCatalog)).toEqual([]);
  });
});

describe('the REQ-042 table guard is not vacuous', () => {
  const HEADER = [
    '| Modul-Key | Label | Kategorie | Default-Level | Core | Navigationspfade |',
    '|-----------|-------|-----------|---------------|:----:|------------------|',
  ];

  function parseRows(...rows: string[]): ParsedCatalog {
    return parseReq042Catalog(
      [
        '### 1.3 Modul-Katalog',
        '',
        '| Other | Table |',
        '|-------|-------|',
        '| `before` | x |',
        '',
        ...HEADER,
        ...rows,
        '',
        'Prose with `/a/path` in backticks.',
        '',
        '## 2 Next',
        ...HEADER,
        '| `outside` | O | K | expert | | `/outside` |',
      ].join('\n'),
    );
  }

  const sample = parseRows(
    '| `a` | A | K | beginner | ✓ | `/a`, `/a2` |',
    '| `b` | B | K | expert¹ | | `/b` |',
    '| `p` | P — geplant (REQ-999), noch nicht im Code | K | intermediate | | `/p` |',
  );
  const a: CatalogEntry = { defaultLevel: 'beginner', core: true, navPaths: ['/a2', '/a'] };
  const b: CatalogEntry = { defaultLevel: 'expert', core: false, navPaths: ['/b'], requiresSmartHome: true };

  it('reads every column of the module table and nothing around it', () => {
    expect(sample.problems).toEqual([]);
    expect(sample.header).toEqual(HEADER_CELLS);
    expect(sample.rows).toEqual([
      { key: 'a', level: 'beginner', core: true, smartHome: false, navPaths: ['/a', '/a2'], planned: false },
      { key: 'b', level: 'expert', core: false, smartHome: true, navPaths: ['/b'], planned: false },
      { key: 'p', level: 'intermediate', core: false, smartHome: false, navPaths: ['/p'], planned: true },
    ]);
  });

  it('accepts an equal catalog, whatever the path order, and skips the planned row', () => {
    expect(catalogDrift(sample.rows, { a, b })).toEqual([]);
  });

  it.each<[string, Record<string, CatalogEntry>, string]>([
    [
      'a level mismatch',
      { a: { ...a, defaultLevel: 'expert' }, b },
      'a: default level is beginner in REQ-042 §1.3, expert in moduleCatalog',
    ],
    ['a core mismatch', { a: { ...a, core: false }, b }, 'a: core is true in REQ-042 §1.3, false in moduleCatalog'],
    [
      'a missing ¹',
      { a: { ...a, requiresSmartHome: true }, b },
      'a: smart-home gate is false in REQ-042 §1.3, true in moduleCatalog',
    ],
    [
      'a ¹ the code does not have',
      { a, b: { ...b, requiresSmartHome: undefined } },
      'b: smart-home gate is true in REQ-042 §1.3, false in moduleCatalog',
    ],
    [
      'a different path set',
      { a: { ...a, navPaths: ['/a'] }, b },
      'a: path set is /a, /a2 in REQ-042 §1.3, /a in moduleCatalog',
    ],
    ['a module only the code has', { a, b, c: b }, 'c: in moduleCatalog, no row in REQ-042 §1.3'],
    ['a module only the table has', { a }, 'b: row in REQ-042 §1.3, not in moduleCatalog'],
    [
      'a planned module the code already has',
      { a, b, p: b },
      'p: marked as planned in REQ-042 §1.3, but in moduleCatalog — remove the marker',
    ],
  ])('reports %s', (_name, catalog, line) => {
    expect(catalogDrift(sample.rows, catalog)).toEqual([line]);
  });

  it('reports a path repeated within a row', () => {
    const { rows } = parseRows('| `b` | B | K | expert¹ | | `/b`, `/b` |');
    expect(catalogDrift(rows, { b })).toEqual(['b: REQ-042 §1.3 repeats /b']);
  });

  it.each([
    ['half a marker', 'P — geplant (REQ-999)'],
    ['the other half', 'P — noch nicht im Code'],
    ['a marker without its REQ', 'P — geplant (irgendwann), noch nicht im Code'],
  ])('does not take %s for a planned row', (_name, label) => {
    const { rows } = parseRows(`| \`p\` | ${label} | K | expert | | \`/p\` |`);
    expect(catalogDrift(rows, {})).toEqual(['p: row in REQ-042 §1.3, not in moduleCatalog']);
  });

  it('reports a module row detached from the table instead of ignoring it', () => {
    const detached = '| `late` | L | K | expert | | `/late` |';
    const { rows, problems } = parseRows('| `a` | A | K | beginner | ✓ | `/a` |', '', detached);
    expect(rows.map((row) => row.key)).toEqual(['a']);
    expect(problems).toEqual([`table line after the end of the module table: "${detached}"`]);
  });

  it.each([
    ['prose in the path column', '| `x` | X | K | expert | | `/x` (nur ein Beispiel) |', 'more than paths'],
    ['a path without a leading slash', '| `x` | X | K | expert | | `x/y` |', '"x/y" is not a path'],
    ['an empty path column', '| `x` | X | K | expert | | |', 'no navigation path'],
    ['an unknown level', '| `x` | X | K | Experte | | `/x` |', 'unknown default level "Experte"'],
    ['an unknown core mark', '| `x` | X | K | expert | ja | `/x` |', 'core cell'],
    ['a key without backticks', '| x | X | K | expert | | `/x` |', 'unreadable row'],
    ['a missing column', '| `x` | X | K | expert | `/x` |', 'unreadable row'],
  ])('the parser reports %s', (_name, row, problem) => {
    const { problems } = parseRows(row);
    expect(problems).toHaveLength(1);
    expect(problems[0]).toContain(problem);
  });

  it('the parser reports a duplicate key', () => {
    const row = '| `x` | X | K | expert | | `/x` |';
    expect(parseRows(row, row).problems).toEqual(['x: listed twice']);
  });
});
