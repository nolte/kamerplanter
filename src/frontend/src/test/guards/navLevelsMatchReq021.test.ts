/// <reference types="node" />
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import type { ExperienceLevel } from '@/api/types';
import { navItemConfig, navSectionConfig } from '@/config/fieldConfigs';

/**
 * #3276 — the navigation levels of REQ-021 §3.3 and the code are one table, kept in two places.
 *
 * The spec said `/standorte/sites` and the Standorte section were beginner while `fieldConfigs.ts`
 * had both at intermediate, and the spec table did not list `/durchlaeufe/succession-plans`,
 * `/vermehrung`, `/aquaponik`, ... at all. Nothing failed: the drift was found by reading. This guard
 * reads the two tables of §3.3 and holds them against `navItemConfig` / `navSectionConfig`:
 *
 * - every path / section key in the code appears in the spec with exactly the code's level;
 * - a spec row the code has no entry for must say "visible at every level" — the sidebar treats an
 *   absent entry as always visible (`if (!minLevel) return true` in `Sidebar.tsx`, asserted below);
 * - a row's level is its first "Sichtbar" column, and once visible it stays visible to the right.
 */

const SPEC_PATH = join('spec', 'req', 'REQ-021_UI-Erfahrungsstufen.md');
const LEVELS: readonly ExperienceLevel[] = ['beginner', 'intermediate', 'expert'];
const SECTION_LEVEL_NAMES: Record<string, ExperienceLevel> = {
  Einsteiger: 'beginner',
  Fortgeschritten: 'intermediate',
  Experte: 'expert',
};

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

/** The text of `### 3.3` up to the next `###` heading. */
function section33(markdown: string): string {
  const start = markdown.search(/^### 3\.3\b/m);
  if (start < 0) throw new Error('REQ-021 has no "### 3.3" heading');
  const rest = markdown.slice(start + 1);
  const end = rest.search(/^### /m);
  return end < 0 ? rest : rest.slice(0, end);
}

function cells(row: string): string[] {
  return row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
}

/** Table rows (`| ... |`) that follow `marker` until the first non-table line after the table. */
function tableRowsAfter(text: string, marker: string): string[][] {
  const at = text.indexOf(marker);
  if (at < 0) throw new Error(`REQ-021 §3.3 has no "${marker}" table`);
  const rows: string[][] = [];
  let inTable = false;
  for (const line of text.slice(at + marker.length).split('\n')) {
    if (line.trim().startsWith('|')) {
      inTable = true;
      const row = cells(line);
      // header and separator rows
      if (row.every((c) => /^:?-+:?$/.test(c)) || row[0] === 'Pfad' || row[0] === 'Sektion') continue;
      rows.push(row);
    } else if (inTable) {
      break;
    }
  }
  return rows;
}

function backticked(cell: string): string | undefined {
  return /^`([^`]+)`$/.exec(cell)?.[1];
}

interface ParsedTables {
  paths: Map<string, ExperienceLevel>;
  sections: Map<string, ExperienceLevel>;
  problems: string[];
}

/** Parse both §3.3 tables; malformed rows are reported in `problems`, never silently skipped. */
function parseReq021Tables(markdown: string): ParsedTables {
  const text = section33(markdown);
  const problems: string[] = [];
  const paths = new Map<string, ExperienceLevel>();
  const sections = new Map<string, ExperienceLevel>();

  for (const row of tableRowsAfter(text, '**Referenztabelle')) {
    const path = backticked(row[0] ?? '');
    if (!path || row.length < 4) {
      problems.push(`path table: unreadable row "${row.join(' | ')}"`);
      continue;
    }
    const visibility = row.slice(1, 4);
    if (visibility.some((c) => c !== 'Sichtbar' && c !== '—')) {
      problems.push(`path table: ${path} has a cell other than "Sichtbar" / "—": ${visibility.join(', ')}`);
      continue;
    }
    const first = visibility.indexOf('Sichtbar');
    if (first < 0 || visibility.slice(first).some((c) => c !== 'Sichtbar')) {
      problems.push(`path table: ${path} is not visible from one level upwards: ${visibility.join(', ')}`);
      continue;
    }
    if (paths.has(path)) problems.push(`path table: ${path} is listed twice`);
    paths.set(path, LEVELS[first]);
  }

  for (const row of tableRowsAfter(text, '**Sektions-Sichtbarkeit')) {
    const key = backticked(row[1] ?? '');
    const level = SECTION_LEVEL_NAMES[row[2] ?? ''];
    if (!key || !level) {
      problems.push(`section table: unreadable row "${row.join(' | ')}"`);
      continue;
    }
    if (sections.has(key)) problems.push(`section table: ${key} is listed twice`);
    sections.set(key, level);
  }

  return { paths, sections, problems };
}

/** Code ↔ spec differences, one line each. An entry absent from `code` counts as beginner. */
function levelDrift(
  kind: string,
  code: Record<string, ExperienceLevel>,
  spec: Map<string, ExperienceLevel>,
): string[] {
  const drift: string[] = [];
  for (const [key, level] of Object.entries(code)) {
    const specLevel = spec.get(key);
    if (specLevel === undefined) drift.push(`${kind} ${key}: ${level} in code, missing in REQ-021 §3.3`);
    else if (specLevel !== level) drift.push(`${kind} ${key}: ${level} in code, ${specLevel} in REQ-021 §3.3`);
  }
  for (const [key, specLevel] of spec) {
    if (!(key in code) && specLevel !== 'beginner') {
      drift.push(`${kind} ${key}: ${specLevel} in REQ-021 §3.3, but no entry in code (= visible at every level)`);
    }
  }
  return drift;
}

const tables = parseReq021Tables(readFromCheckoutRoot(SPEC_PATH));

describe('REQ-021 §3.3 navigation levels match fieldConfigs.ts (#3276)', () => {
  it('parses both tables without unreadable rows', () => {
    expect(tables.problems).toEqual([]);
    // An empty parse would satisfy every comparison below.
    expect(tables.paths.size).toBeGreaterThanOrEqual(Object.keys(navItemConfig).length);
    expect(tables.sections.size).toBeGreaterThanOrEqual(Object.keys(navSectionConfig).length);
  });

  it('lists every navItemConfig path with the code level', () => {
    expect(levelDrift('path', navItemConfig, tables.paths)).toEqual([]);
  });

  it('lists every navSectionConfig section with the code level', () => {
    expect(levelDrift('section', navSectionConfig, tables.sections)).toEqual([]);
  });

  it('relies on the sidebar treating an absent entry as visible at every level', () => {
    // The "absent = beginner" rule above is the sidebar's; if it changed, the rule here would lie.
    const sidebar = readFromCheckoutRoot(join('src', 'frontend', 'src', 'layouts', 'Sidebar.tsx'));
    expect(sidebar).toMatch(/const minLevel = navItemConfig\[path\];\s*if \(!minLevel\) return true;/);
    expect(sidebar).toMatch(/const minLevel = navSectionConfig\[sectionKey\];\s*if \(!minLevel\) return true;/);
  });
});

describe('the REQ-021 table guard is not vacuous', () => {
  const sample = [
    '### 3.3 Navigations-Tiering',
    '**Referenztabelle — Pfade und minimales Level:**',
    '',
    '| Pfad | Einsteiger | Fortgeschritten | Experte | Begründung |',
    '|------|:----------:|:---------------:|:-------:|------------|',
    '| `/a` | Sichtbar | Sichtbar | Sichtbar | x |',
    '| `/b` | — | Sichtbar | Sichtbar | x |',
    '| `/c` | — | — | Sichtbar | x |',
    '| `/d` | Sichtbar | — | Sichtbar | x |',
    '',
    '**Sektions-Sichtbarkeit:**',
    '',
    '| Sektion | Schlüssel | Minimum-Level | Begründung |',
    '|---------|-----------|:------------:|------------|',
    '| A | `a` | Fortgeschritten | x |',
    '| B | b | Experte | x |',
    '',
    '### 3.4 Next',
    '| `/outside` | — | — | Sichtbar | x |',
  ].join('\n');
  const parsed = parseReq021Tables(sample);

  it('reads the first visible column as the minimal level', () => {
    expect(parsed.paths.get('/a')).toBe('beginner');
    expect(parsed.paths.get('/b')).toBe('intermediate');
    expect(parsed.paths.get('/c')).toBe('expert');
    expect(parsed.sections.get('a')).toBe('intermediate');
    expect(parsed.paths.has('/outside')).toBe(false);
  });

  it('reports a gap in the visibility and a section row without a key', () => {
    expect(parsed.problems).toHaveLength(2);
    expect(parsed.problems[0]).toContain('/d');
    expect(parsed.problems[1]).toContain('section table');
  });

  it('reports a differing level, a missing row and a gated row the code does not know', () => {
    const drift = levelDrift('path', { '/a': 'beginner', '/b': 'expert', '/z': 'expert' }, parsed.paths);
    expect(drift).toEqual([
      'path /b: expert in code, intermediate in REQ-021 §3.3',
      'path /z: expert in code, missing in REQ-021 §3.3',
      'path /c: expert in REQ-021 §3.3, but no entry in code (= visible at every level)',
    ]);
  });
});
