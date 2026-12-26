/// <reference types="node" />
import { createElement } from 'react';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import type { ExperienceLevel } from '@/api/types';
import { navItemConfig, navSectionConfig } from '@/config/fieldConfigs';
import { findModuleByPath } from '@/config/moduleCatalog';
import Sidebar from '@/layouts/Sidebar';
import { fetchAiStatus } from '@/store/slices/aiStatusSlice';
import { createStoreWithExpertise, renderWithProviders } from '../helpers';

/**
 * #3276 / #3315 / #3316 — REQ-021 §3.3 and the rendered sidebar are one table, kept in two places.
 *
 * The first version of this guard compared the table with `navItemConfig` alone, so the table showed
 * the item's own level: `/inventree` stood at "Sichtbar" for a beginner, which was true, and
 * `/ernte/nachernte` stood at "Sichtbar" for a beginner, which was not (section and module hide it).
 * The table now shows the EFFECTIVE visibility — the strictest of the item level (`navItemConfig`),
 * the section level (`navSectionConfig`) and the module default level (`moduleCatalog.ts`) — and this
 * guard asks the rendered `Sidebar` itself, per level, instead of re-reading a config:
 *
 * - every entry the sidebar renders has a row, and every row is an entry the sidebar renders;
 * - per level, the rendered entries are exactly the rows marked visible at that level, with the
 *   smart-home switch on and off (`Sichtbar¹` = only with the switch);
 * - with the AI feature flag off, exactly the rows whose note names the flag disappear;
 * - each row's level is the strictest of the three sources, and its note names the deciding one.
 */

const SPEC_PATH = join('spec', 'req', 'REQ-021_UI-Erfahrungsstufen.md');
const LEVELS: readonly ExperienceLevel[] = ['beginner', 'intermediate', 'expert'];
const RANK: Record<ExperienceLevel, number> = { beginner: 0, intermediate: 1, expert: 2 };
const SECTION_LEVEL_NAMES: Record<string, ExperienceLevel> = {
  Einsteiger: 'beginner',
  Fortgeschritten: 'intermediate',
  Experte: 'expert',
};
/** Cell values of the path table. */
const VISIBLE = 'Sichtbar';
const VISIBLE_WITH_SMART_HOME = 'Sichtbar¹';
const HIDDEN = '—';
/** The marker a row's note carries when the entry follows the server-side AI feature flag. */
const AI_FLAG_NOTE = 'folgt dem KI-Feature-Flag';
const SMART_HOME_NOTE = 'Smart-Home-Schalter';
/** How a note names the item's own `navItemConfig` level. */
const OWN_LEVEL = 'Eigenes Level';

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

interface PathRow {
  /** The minimal level at which the entry is visible. */
  level: ExperienceLevel;
  /** True when the visible cells read `Sichtbar¹` — only with the smart-home switch on. */
  smartHomeOnly: boolean;
  note: string;
}

interface ParsedTables {
  paths: Map<string, PathRow>;
  sections: Map<string, ExperienceLevel>;
  problems: string[];
}

/** Parse both §3.3 tables; malformed rows are reported in `problems`, never silently skipped. */
function parseReq021Tables(markdown: string): ParsedTables {
  const text = section33(markdown);
  const problems: string[] = [];
  const paths = new Map<string, PathRow>();
  const sections = new Map<string, ExperienceLevel>();

  for (const row of tableRowsAfter(text, '**Referenztabelle')) {
    const path = backticked(row[0] ?? '');
    if (!path || row.length < 5) {
      problems.push(`path table: unreadable row "${row.join(' | ')}"`);
      continue;
    }
    const visibility = row.slice(1, 4);
    if (visibility.some((c) => c !== VISIBLE && c !== VISIBLE_WITH_SMART_HOME && c !== HIDDEN)) {
      problems.push(`path table: ${path} has a cell other than "Sichtbar" / "Sichtbar¹" / "—": ${visibility.join(', ')}`);
      continue;
    }
    const first = visibility.findIndex((c) => c !== HIDDEN);
    if (first < 0 || visibility.slice(first).some((c) => c === HIDDEN)) {
      problems.push(`path table: ${path} is not visible from one level upwards: ${visibility.join(', ')}`);
      continue;
    }
    const kinds = new Set(visibility.slice(first));
    if (kinds.size > 1) {
      problems.push(`path table: ${path} mixes "Sichtbar" and "Sichtbar¹": ${visibility.join(', ')}`);
      continue;
    }
    if (paths.has(path)) problems.push(`path table: ${path} is listed twice`);
    paths.set(path, {
      level: LEVELS[first],
      smartHomeOnly: kinds.has(VISIBLE_WITH_SMART_HOME),
      note: row[4] ?? '',
    });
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

/** The rows the table marks visible at `level`, with the smart-home switch in the given state. */
function rowsVisibleAt(paths: Map<string, PathRow>, level: ExperienceLevel, smartHome: boolean): string[] {
  return [...paths]
    .filter(([, row]) => RANK[level] >= RANK[row.level] && (smartHome || !row.smartHomeOnly))
    .map(([path]) => path)
    .sort();
}

/** Section ↔ spec differences, one line each. A section absent from `code` counts as beginner. */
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

function strictest(levels: readonly ExperienceLevel[]): ExperienceLevel {
  return levels.reduce<ExperienceLevel>((a, b) => (RANK[b] > RANK[a] ? b : a), 'beginner');
}

interface Source {
  /** How a note names this source, e.g. "Modul `inventory`". */
  name: string;
  level: ExperienceLevel;
}

/** The three sources REQ-021 §3.3 combines for one sidebar entry. */
function sourcesOf(path: string, section: string | undefined): Source[] {
  const sources: Source[] = [{ name: OWN_LEVEL, level: navItemConfig[path] ?? 'beginner' }];
  if (section) sources.push({ name: `Sektion \`${section}\``, level: navSectionConfig[section] ?? 'beginner' });
  const owner = findModuleByPath(path);
  // A core module is never hidden (useModuleVisibility), so it contributes no level.
  if (owner) sources.push({ name: `Modul \`${owner.key}\``, level: owner.core ? 'beginner' : owner.defaultLevel });
  return sources;
}

interface RenderedEntry {
  path: string;
  /** The `navSectionConfig` key of the section the entry sits in; undefined at top level / footer. */
  section: string | undefined;
}

/**
 * The entries the real `Sidebar` renders for a member (not a platform admin) with no personal module
 * overrides. The beginner hint links to the settings too, but it is a hint, not a menu entry.
 */
function renderedSidebar(
  level: ExperienceLevel,
  { smartHome, ai }: { smartHome: boolean; ai: boolean },
): RenderedEntry[] {
  const store = createStoreWithExpertise(level, smartHome);
  store.dispatch(fetchAiStatus.fulfilled({ available: ai }, 'req', undefined));
  const { unmount, getByTestId } = renderWithProviders(createElement(Sidebar, { open: true }), { store });
  const entries = Array.from(getByTestId('sidebar').querySelectorAll('a[href]'))
    .filter((a) => a.getAttribute('data-testid') !== 'nav-beginner-hint')
    .map((a) => {
      const labelledBy = a.closest('ul[aria-labelledby^="nav-section-"]')?.getAttribute('aria-labelledby');
      return {
        path: a.getAttribute('href') ?? '',
        section: labelledBy ? labelledBy.slice('nav-section-'.length) : undefined,
      };
    });
  unmount();
  return entries;
}

function pathsOf(entries: readonly RenderedEntry[]): string[] {
  return entries.map((e) => e.path).sort();
}

const tables = parseReq021Tables(readFromCheckoutRoot(SPEC_PATH));
/** Everything a member can be offered: expert, smart-home switch on, AI available, no overrides. */
const everything = renderedSidebar('expert', { smartHome: true, ai: true });

describe('REQ-021 §3.3 reference table matches the rendered sidebar (#3276, #3315, #3316)', () => {
  it('parses both tables without unreadable rows', () => {
    expect(tables.problems).toEqual([]);
    // An empty parse or an empty render would satisfy every comparison below.
    expect(everything.length).toBeGreaterThan(30);
    expect(tables.paths.size).toBeGreaterThanOrEqual(everything.length);
    expect(tables.sections.size).toBeGreaterThanOrEqual(Object.keys(navSectionConfig).length);
  });

  it('has a row for every rendered entry and renders every row', () => {
    const rendered = new Set(pathsOf(everything));
    expect([...rendered].filter((path) => !tables.paths.has(path))).toEqual([]);
    expect([...tables.paths.keys()].filter((path) => !rendered.has(path))).toEqual([]);
  });

  it.each(LEVELS.flatMap((level) => [true, false].map((smartHome) => [level, smartHome] as const)))(
    'at %s with the smart-home switch %s, renders exactly the rows marked visible',
    (level, smartHome) => {
      expect(pathsOf(renderedSidebar(level, { smartHome, ai: true }))).toEqual(
        rowsVisibleAt(tables.paths, level, smartHome),
      );
    },
  );

  it.each(LEVELS)('at %s with the AI feature flag off, drops exactly the rows whose note names the flag', (level) => {
    const aiRows = [...tables.paths].filter(([, row]) => row.note.includes(AI_FLAG_NOTE)).map(([path]) => path);
    expect(aiRows).toContain('/ki-assistent');
    expect(pathsOf(renderedSidebar(level, { smartHome: true, ai: false }))).toEqual(
      rowsVisibleAt(tables.paths, level, true).filter((path) => !aiRows.includes(path)),
    );
  });

  it('gives each row the strictest of item, section and module level and names the deciding source', () => {
    const drift: string[] = [];
    for (const { path, section } of everything) {
      const row = tables.paths.get(path);
      if (!row) continue; // reported by the row ↔ render comparison
      const sources = sourcesOf(path, section);
      const effective = strictest(sources.map((s) => s.level));
      if (row.level !== effective) {
        drift.push(`${path}: ${row.level} in REQ-021 §3.3, ${effective} from ${JSON.stringify(sources)}`);
      }
      const deciding = sources.filter((s) => s.level === effective);
      if (effective !== 'beginner' && !deciding.some((s) => row.note.includes(s.name))) {
        drift.push(`${path}: the note names none of the deciding sources ${deciding.map((s) => s.name).join(' / ')}`);
      }
      const gated = Boolean(findModuleByPath(path)?.requiresSmartHome);
      if (gated !== row.smartHomeOnly) {
        drift.push(`${path}: smart-home gate ${gated} in moduleCatalog, "Sichtbar¹" ${row.smartHomeOnly} in REQ-021 §3.3`);
      }
      if (row.smartHomeOnly && !row.note.includes(SMART_HOME_NOTE)) {
        drift.push(`${path}: the note does not name the ${SMART_HOME_NOTE}`);
      }
    }
    expect(drift).toEqual([]);
  });

  it('lists every navSectionConfig section with the code level', () => {
    expect(levelDrift('section', navSectionConfig, tables.sections)).toEqual([]);
  });

  it('keeps no navItemConfig entry for a path the sidebar never renders', () => {
    // `/pflege` carried a beginner level while it was only a redirect to the task queue (#3315).
    const rendered = new Set(pathsOf(everything));
    expect(Object.keys(navItemConfig).filter((path) => !rendered.has(path))).toEqual([]);
  });

  it('shows an entry without its own level to a beginner when its section and module allow it', () => {
    // "Absent from navItemConfig = no level of its own" is asked of the rendered sidebar, not of its source.
    const candidates = everything.filter(
      ({ path, section }) =>
        !(path in navItemConfig) &&
        sourcesOf(path, section).every((s) => s.name === OWN_LEVEL || s.level === 'beginner'),
    );
    expect(candidates.map((c) => c.path)).toEqual(expect.arrayContaining(['/giessprotokoll', '/glossar']));
    const beginner = new Set(pathsOf(renderedSidebar('beginner', { smartHome: true, ai: true })));
    expect(candidates.filter(({ path }) => !beginner.has(path))).toEqual([]);
  });
});

describe('the REQ-021 table guard is not vacuous', () => {
  const sample = [
    '### 3.3 Navigations-Tiering',
    '**Referenztabelle — effektive Sichtbarkeit:**',
    '',
    '| Pfad | Einsteiger | Fortgeschritten | Experte | Ausschlaggebend / Anmerkung |',
    '|------|:----------:|:---------------:|:-------:|------------|',
    '| `/a` | Sichtbar | Sichtbar | Sichtbar | x |',
    '| `/b` | — | Sichtbar | Sichtbar | x |',
    '| `/c` | — | — | Sichtbar | x |',
    '| `/d` | Sichtbar | — | Sichtbar | x |',
    '| `/e` | Sichtbar¹ | Sichtbar¹ | Sichtbar¹ | x |',
    '| `/f` | — | Sichtbar | Sichtbar¹ | x |',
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

  it('reads the first visible column as the minimal level and the ¹ as the smart-home gate', () => {
    expect(parsed.paths.get('/a')).toMatchObject({ level: 'beginner', smartHomeOnly: false });
    expect(parsed.paths.get('/b')?.level).toBe('intermediate');
    expect(parsed.paths.get('/c')?.level).toBe('expert');
    expect(parsed.paths.get('/e')).toMatchObject({ level: 'beginner', smartHomeOnly: true });
    expect(parsed.sections.get('a')).toBe('intermediate');
    expect(parsed.paths.has('/outside')).toBe(false);
  });

  it('reports a gap in the visibility, a mixed row and a section row without a key', () => {
    expect(parsed.problems).toHaveLength(3);
    expect(parsed.problems[0]).toContain('/d');
    expect(parsed.problems[1]).toContain('/f');
    expect(parsed.problems[2]).toContain('section table');
  });

  it('selects the rows per level and smart-home state', () => {
    expect(rowsVisibleAt(parsed.paths, 'beginner', false)).toEqual(['/a']);
    expect(rowsVisibleAt(parsed.paths, 'beginner', true)).toEqual(['/a', '/e']);
    expect(rowsVisibleAt(parsed.paths, 'expert', false)).toEqual(['/a', '/b', '/c']);
  });

  it('combines the sources to the strictest level', () => {
    expect(strictest(['beginner', 'expert', 'intermediate'])).toBe('expert');
    expect(strictest([])).toBe('beginner');
    // With the real configs: the module decides for /inventree, the section for /ernte/nachernte.
    expect(sourcesOf('/inventree', 'inventree')).toContainEqual({ name: 'Modul `inventory`', level: 'expert' });
    expect(sourcesOf('/ernte/nachernte', 'ernte')).toContainEqual({ name: 'Sektion `ernte`', level: 'expert' });
  });

  it('reports section drift: a differing level, a missing row and a row the code does not know', () => {
    const sections = new Map<string, ExperienceLevel>([
      ['a', 'beginner'],
      ['b', 'intermediate'],
      ['c', 'expert'],
    ]);
    const drift = levelDrift('section', { a: 'beginner', b: 'expert', z: 'expert' }, sections);
    expect(drift).toEqual([
      'section b: expert in code, intermediate in REQ-021 §3.3',
      'section z: expert in code, missing in REQ-021 §3.3',
      'section c: expert in REQ-021 §3.3, but no entry in code (= visible at every level)',
    ]);
  });
});
