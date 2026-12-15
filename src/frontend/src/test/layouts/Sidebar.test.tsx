import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import type { ModuleVisibilityState } from '@/api/types';

import Sidebar from '@/layouts/Sidebar';
import { BOTTOM_NAV_DESTINATIONS } from '@/components/layout/MobileBottomNav';
import ModuleGuard from '@/components/common/ModuleGuard';
import { findModuleByPath, moduleCatalog, type ModuleKey } from '@/config/moduleCatalog';
import { fetchAiStatus } from '@/store/slices/aiStatusSlice';
import {
  createStoreWithExpertise,
  createStoreWithModuleOverrides,
  renderWithProviders,
  type TestStore,
} from '../helpers';

type ExpertiseLevel = Parameters<typeof createStoreWithExpertise>[0];
const LEVELS: readonly ExpertiseLevel[] = ['beginner', 'intermediate', 'expert'];

/** Every non-core module explicitly enabled — surfaces the full sidebar. */
const ALL_MODULES_ENABLED: Record<string, ModuleVisibilityState> = Object.fromEntries(
  Object.values(moduleCatalog)
    .filter((m) => !m.core)
    .map((m) => [m.key, 'enabled' as ModuleVisibilityState]),
);

/** Collect the paths of every navigable sidebar entry currently rendered. */
function renderedSidebarPaths(): string[] {
  return Array.from(document.querySelectorAll('[data-testid^="nav-/"]')).map((el) =>
    (el.getAttribute('data-testid') ?? '').slice('nav-'.length),
  );
}

describe('Sidebar — REQ-042 module overrides vs. experience level', () => {
  it('hides the expert-gated Ernte section for a beginner by default', () => {
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithExpertise('beginner'),
    });
    expect(screen.queryByTestId('nav-/ernte/batches')).toBeNull();
  });

  it('reveals the Ernte section when the harvest module is enabled via a personal override', () => {
    // Regression test: the section-level gate is override-blind, so enabling the
    // harvest module as a beginner must still surface its menu item.
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithModuleOverrides('beginner', { harvest: 'enabled' }),
    });
    expect(screen.getByTestId('nav-/ernte/batches')).toBeInTheDocument();
  });

  it('keeps a disabled override hidden even when the level would show the item', () => {
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithModuleOverrides('expert', { harvest: 'disabled' }),
    });
    expect(screen.queryByTestId('nav-/ernte/batches')).toBeNull();
  });

  it('shows the global pest-detection entry for an expert by default', () => {
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithExpertise('expert'),
    });
    expect(screen.getByTestId('nav-/pflanzenschutz/erkennung')).toBeInTheDocument();
  });

  it('hides the pest-detection entry when the AI module is disabled via override', () => {
    // The entry belongs to the AI module (more specific navPath than the ipm
    // module's /pflanzenschutz prefix), so disabling AI must hide it while the
    // sibling pest-list entry (ipm module) stays visible.
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithModuleOverrides('expert', { ai: 'disabled' }),
    });
    expect(screen.queryByTestId('nav-/pflanzenschutz/erkennung')).toBeNull();
    expect(screen.getByTestId('nav-/pflanzenschutz/pests')).toBeInTheDocument();
  });
});

/**
 * #3276 — REQ-021 §3.3: sites are basic infrastructure, so a beginner sees the Standorte section with
 * the sites entry. The section's other entries (substrates, tanks, the legacy watering events list)
 * stay expert, so opening the section to a beginner must not reveal them.
 */
describe('Sidebar — Standorte for a beginner (#3276, REQ-021 §3.3)', () => {
  it('shows the sites entry to a beginner', () => {
    renderWithProviders(<Sidebar open />, { store: createStoreWithExpertise('beginner') });
    expect(screen.getByTestId('nav-/standorte/sites')).toBeInTheDocument();
  });

  it.each(['beginner', 'intermediate'] as const)(
    'keeps substrates, tanks and the watering events list hidden at %s',
    (level) => {
      renderWithProviders(<Sidebar open />, { store: createStoreWithExpertise(level) });
      expect(screen.getByTestId('nav-/standorte/sites')).toBeInTheDocument();
      expect(screen.queryByTestId('nav-/standorte/substrates')).toBeNull();
      expect(screen.queryByTestId('nav-/standorte/tanks')).toBeNull();
      expect(screen.queryByTestId('nav-/standorte/watering-events')).toBeNull();
    },
  );

  it('offers all Standorte entries to an expert', () => {
    renderWithProviders(<Sidebar open />, { store: createStoreWithExpertise('expert') });
    for (const path of [
      '/standorte/sites',
      '/standorte/substrates',
      '/standorte/tanks',
      '/standorte/watering-events',
    ]) {
      expect(screen.getByTestId(`nav-${path}`)).toBeInTheDocument();
    }
  });
});

describe('Sidebar — expert master data (#3276, REQ-021 §3.3)', () => {
  it('hides activities and import from an intermediate user', () => {
    renderWithProviders(<Sidebar open />, { store: createStoreWithExpertise('intermediate') });
    // The section is open at this level, so the hidden entries are hidden by their own level.
    expect(screen.getByTestId('nav-/stammdaten/species')).toBeInTheDocument();
    expect(screen.queryByTestId('nav-/stammdaten/activities')).toBeNull();
    expect(screen.queryByTestId('nav-/stammdaten/import')).toBeNull();
  });

  it('offers activities and import to an expert', () => {
    renderWithProviders(<Sidebar open />, { store: createStoreWithExpertise('expert') });
    expect(screen.getByTestId('nav-/stammdaten/activities')).toBeInTheDocument();
    expect(screen.getByTestId('nav-/stammdaten/import')).toBeInTheDocument();
  });
});

/**
 * #3315 (E3) — the InvenTree integration is an external system a beginner neither runs nor needs: the
 * `inventory` module opens from `expert`. Neither the entry nor its section carries a level, so the
 * module alone decides — and a personal override still brings the entry back at any level.
 */
describe('Sidebar — Inventar is an expert module (#3315, REQ-021 §3.3)', () => {
  it.each(['beginner', 'intermediate'] as const)('hides the InvenTree entry at %s', (level) => {
    renderWithProviders(<Sidebar open />, { store: createStoreWithExpertise(level) });
    // The level is known and applied: the beginner-set entry is there, the expert one is not.
    expect(screen.getByTestId('nav-/dashboard')).toBeInTheDocument();
    expect(screen.queryByTestId('nav-/inventree')).toBeNull();
  });

  it('offers the InvenTree entry to an expert', () => {
    renderWithProviders(<Sidebar open />, { store: createStoreWithExpertise('expert') });
    expect(screen.getByTestId('nav-/inventree')).toBeInTheDocument();
  });

  it('offers the InvenTree entry to a beginner who switched the module on', () => {
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithModuleOverrides('beginner', { inventory: 'enabled' }),
    });
    expect(screen.getByTestId('nav-/inventree')).toBeInTheDocument();
  });
});

describe('Sidebar ↔ moduleCatalog sync (REQ-042 root-cause guard)', () => {
  it('owns every navigable sidebar entry with a catalog module', () => {
    // Render the whole sidebar with every non-core module enabled so no entry is
    // filtered out — then assert each rendered nav path resolves to a module.
    // This FAILS the moment a future sidebar entry is added without an owning
    // module (the exact regression #551 was about), closing the root cause.
    renderWithProviders(<Sidebar open />, {
      // smart home on so the automation entry (issue #587) is not filtered out.
      store: createStoreWithModuleOverrides('expert', ALL_MODULES_ENABLED, true),
    });

    const paths = renderedSidebarPaths();
    expect(paths.length).toBeGreaterThan(0);

    const ungoverned = paths.filter((path) => findModuleByPath(path) === undefined);
    expect(ungoverned).toEqual([]);
  });

  it('has no settings-only phantom module (every non-core module governs a real entry)', () => {
    // Reverse direction: every controllable module must own at least one entry
    // that actually appears in the sidebar — no toggle without a visible target.
    renderWithProviders(<Sidebar open />, {
      // smart home on so the automation entry (issue #587) is not filtered out.
      store: createStoreWithModuleOverrides('expert', ALL_MODULES_ENABLED, true),
    });

    const owningKeys = new Set(
      renderedSidebarPaths()
        .map((path) => findModuleByPath(path)?.key)
        .filter((key): key is ModuleKey => key !== undefined),
    );

    // REQ-042 §4.3: a sub-item of a core module's path space has no sidebar entry of its own; its
    // entry point sits on a detail page and is gated there (covered by SiteDetailPage.test.tsx).
    const ENTRY_ON_DETAIL_PAGE: ReadonlySet<ModuleKey> = new Set<ModuleKey>(['garden_planner']);

    const phantomModules = Object.values(moduleCatalog)
      .filter((m) => !m.core)
      .map((m) => m.key)
      .filter((key) => !ENTRY_ON_DETAIL_PAGE.has(key))
      .filter((key) => !owningKeys.has(key));
    expect(phantomModules).toEqual([]);
  });
});

/**
 * #3250 — the sidebar decided from `navItemConfig` / `navSectionConfig`, the guard from the module's
 * default level, and the two tables disagreed: `/vermehrung` and `/pflanzen/identifikation` were shown
 * to a beginner and `/durchlaeufe/succession-plans` to an intermediate user, each of whom landed on the
 * "module hidden" hint. The rule is asked of the two components themselves, not of the tables: every
 * entry the rendered sidebar offers is opened through the real `ModuleGuard` at the same level.
 */
describe('Sidebar never offers an entry the module guard refuses (#3250, REQ-042 §4.3)', () => {
  /** What `ModuleGuard` does with a page at `path` for the user of `store`. */
  function guardLetsThrough(path: string, store: TestStore): boolean {
    const { unmount } = renderWithProviders(
      <ModuleGuard>
        <div data-testid="guarded-page" />
      </ModuleGuard>,
      { store, route: path },
    );
    const through = screen.queryByTestId('guarded-page') !== null;
    unmount();
    return through;
  }

  function offeredPaths(store: TestStore): string[] {
    const { unmount } = renderWithProviders(<Sidebar open />, { store });
    const paths = renderedSidebarPaths();
    unmount();
    return paths;
  }

  it.each(LEVELS)('at %s, every offered entry opens its page', (level) => {
    // smart home on, so the smart-home-gated entry is part of the comparison too.
    const store = () => createStoreWithExpertise(level, true);
    const paths = offeredPaths(store());
    // An empty sidebar would satisfy the comparison below.
    expect(paths).toContain('/dashboard');
    expect(paths.filter((path) => !guardLetsThrough(path, store()))).toEqual([]);
  });

  it('holds when a module is hidden by a personal override or by the smart-home gate', () => {
    const overridden = () => createStoreWithModuleOverrides('expert', { harvest: 'disabled', ai: 'disabled' }, false);
    const paths = offeredPaths(overridden());
    expect(paths).toContain('/dashboard');
    expect(paths.filter((path) => !guardLetsThrough(path, overridden()))).toEqual([]);
  });

  it('the guard refuses what a level must not open — the comparison is not vacuous', () => {
    expect(guardLetsThrough('/vermehrung', createStoreWithExpertise('beginner'))).toBe(false);
    expect(guardLetsThrough('/vermehrung', createStoreWithExpertise('expert'))).toBe(true);
    expect(guardLetsThrough('/durchlaeufe/succession-plans', createStoreWithExpertise('intermediate'))).toBe(false);
  });

  it.each(LEVELS)('at %s, every bottom-navigation destination is in the sidebar as well', (level) => {
    // UI-NFR-005 R-024/R-026: the bar shows the same four destinations at every level and "Mehr" opens
    // this sidebar as the drawer. `/kalender` was in the bar for a beginner but not in the drawer.
    const paths = offeredPaths(createStoreWithExpertise(level));
    expect(BOTTOM_NAV_DESTINATIONS.length).toBe(4);
    for (const destination of BOTTOM_NAV_DESTINATIONS) expect(paths).toContain(destination.path);
  });
});

describe('Sidebar — newly-controllable modules (REQ-042 #551)', () => {
  const cases: Array<{ key: string; testid: string }> = [
    { key: 'ai_assistant', testid: 'nav-/ki-assistent' },
    { key: 'glossary', testid: 'nav-/glossar' },
    { key: 'inventory', testid: 'nav-/inventree' },
    { key: 'overwintering', testid: 'nav-/ueberwinterung/profile' },
    { key: 'phases', testid: 'nav-/phasen/definitionen' },
    { key: 'automation', testid: 'nav-/umgebungssteuerung' },
  ];

  it.each(cases)('shows $key by default and hides it when disabled', ({ key, testid }) => {
    const { unmount } = renderWithProviders(<Sidebar open />, {
      // smart home on so the automation entry (issue #587) is shown here.
      store: createStoreWithModuleOverrides('expert', ALL_MODULES_ENABLED, true),
    });
    expect(screen.getByTestId(testid)).toBeInTheDocument();
    unmount();

    renderWithProviders(<Sidebar open />, {
      store: createStoreWithModuleOverrides('expert', {
        ...ALL_MODULES_ENABLED,
        [key]: 'disabled',
      }, true),
    });
    expect(screen.queryByTestId(testid)).toBeNull();
  });

  it('hides the automation entry when smart home is disabled despite an override (#587)', () => {
    // Even with automation explicitly enabled, the smart-home gate keeps it hidden.
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithModuleOverrides('expert', ALL_MODULES_ENABLED, false),
    });
    expect(screen.queryByTestId('nav-/umgebungssteuerung')).toBeNull();
  });

  it('hides the post-harvest entry independently of the harvest module', () => {
    // post_harvest owns /ernte/nachernte via the longest-path rule, so disabling
    // it must hide only nachernte while the harvest batches entry stays visible.
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithModuleOverrides('expert', {
        ...ALL_MODULES_ENABLED,
        post_harvest: 'disabled',
      }),
    });
    expect(screen.queryByTestId('nav-/ernte/nachernte')).toBeNull();
    expect(screen.getByTestId('nav-/ernte/batches')).toBeInTheDocument();
  });
});

describe('Sidebar — KI-Assistent gated on the AI feature flag (issue #685)', () => {
  /** Store with every module enabled plus a resolved AI availability status. */
  function storeWithAiStatus(available: boolean | null): TestStore {
    const store = createStoreWithModuleOverrides('expert', ALL_MODULES_ENABLED, true);
    if (available !== null) {
      store.dispatch(fetchAiStatus.fulfilled({ available }, 'req', undefined));
    }
    return store;
  }

  it('shows the KI-Assistent entry when AI features are available', () => {
    renderWithProviders(<Sidebar open />, { store: storeWithAiStatus(true) });
    expect(screen.getByTestId('nav-/ki-assistent')).toBeInTheDocument();
    // Glossar is decoupled from the AI flag (issue #684) and stays visible.
    expect(screen.getByTestId('nav-/glossar')).toBeInTheDocument();
  });

  it('hides the KI-Assistent entry when AI features are disabled', () => {
    renderWithProviders(<Sidebar open />, { store: storeWithAiStatus(false) });
    expect(screen.queryByTestId('nav-/ki-assistent')).toBeNull();
    // Glossar must remain visible even when the AI flag is off (issue #684).
    expect(screen.getByTestId('nav-/glossar')).toBeInTheDocument();
  });

  it('keeps the KI-Assistent entry visible while the AI probe is pending', () => {
    // available === null (unknown) must not hide a potentially-working feature.
    renderWithProviders(<Sidebar open />, { store: storeWithAiStatus(null) });
    expect(screen.getByTestId('nav-/ki-assistent')).toBeInTheDocument();
    expect(screen.getByTestId('nav-/glossar')).toBeInTheDocument();
  });

  it('keeps the KI-Assistent entry visible after a failed AI probe (fail-open)', () => {
    // A rejected probe (network/timeout/5xx) leaves availability unknown (null),
    // so the nav entry must stay visible — a transient fault must never hide a
    // working feature. Only a definitive available=false gates the entry.
    const store = createStoreWithModuleOverrides('expert', ALL_MODULES_ENABLED, true);
    store.dispatch(fetchAiStatus.rejected(new Error('network'), 'req', undefined));
    expect(store.getState().aiStatus.available).toBeNull();

    renderWithProviders(<Sidebar open />, { store });
    expect(screen.getByTestId('nav-/ki-assistent')).toBeInTheDocument();
    expect(screen.getByTestId('nav-/glossar')).toBeInTheDocument();
  });
});

/**
 * Issue #1291. axe reported `list` and `listitem` (serious) on every page that
 * renders the drawer: the nav <ul> held bare <a> and <div> children, and each
 * section's ListSubheader — an <li> — sat inside a <div>, so it had no list
 * parent at all. Both halves are asserted here, in the same terms the two axe
 * rules use, so a refactor that reintroduces either fails in the unit suite
 * rather than four hours later in the nightly.
 */
describe('Sidebar — the navigation is a valid list (#1291)', () => {
  function renderFullSidebar(route = '/'): void {
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithModuleOverrides('expert', ALL_MODULES_ENABLED, true),
      route,
    });
  }

  /** Guards the guard: an empty query would satisfy every `every()` below. */
  function sidebarLists(): HTMLUListElement[] {
    const lists = Array.from(document.querySelectorAll('ul'));
    expect(lists.length).toBeGreaterThan(1);
    return lists as HTMLUListElement[];
  }

  it('lets a <ul> contain only <li> children (axe rule: list)', () => {
    renderFullSidebar();
    const offenders = sidebarLists().flatMap((ul) =>
      Array.from(ul.children)
        .filter((child) => !['LI', 'SCRIPT', 'TEMPLATE'].includes(child.tagName))
        .map((child) => `${child.tagName.toLowerCase()} in ul.${ul.className.split(' ')[0]}`),
    );
    expect(offenders).toEqual([]);
  });

  it('gives every <li> a list parent (axe rule: listitem)', () => {
    renderFullSidebar();
    const items = Array.from(document.querySelectorAll('li'));
    expect(items.length).toBeGreaterThan(0);
    const orphans = items
      .filter((li) => !['UL', 'OL'].includes(li.parentElement?.tagName ?? ''))
      .map((li) => `${li.textContent} in ${li.parentElement?.tagName.toLowerCase()}`);
    expect(orphans).toEqual([]);
  });

  it('associates each section heading with the sub-list it heads', () => {
    renderFullSidebar();
    const headings = Array.from(document.querySelectorAll('.MuiListSubheader-root'));
    expect(headings.length).toBeGreaterThan(0);
    for (const heading of headings) {
      const id = heading.getAttribute('id');
      expect(id, `section heading "${heading.textContent}" has no id to be referenced by`).toBeTruthy();
      // The heading lives inside the very list it names, and that list points
      // back at it — an unattached label is what the old markup produced.
      const list = heading.closest('ul');
      expect(list?.getAttribute('aria-labelledby')).toBe(id);
    }
  });

  it('keeps aria-current and the selected highlight on the active entry', () => {
    // A section entry, not a top-level one: sections are what the nesting
    // changed, so marking the current page there is the property at risk.
    renderFullSidebar('/stammdaten/species');
    const current = Array.from(
      document.querySelectorAll('[data-testid^="nav-"][aria-current="page"]'),
    );
    expect(current.map((el) => el.getAttribute('data-testid'))).toEqual([
      'nav-/stammdaten/species',
    ]);
    // Still on the anchor itself rather than on the new <li> wrapper, and still
    // carrying MUI's selected state that draws the highlight.
    expect(current[0].tagName).toBe('A');
    expect(current[0].classList.contains('Mui-selected')).toBe(true);
  });
});

describe('Sidebar — platform administration entry (F-12, #2935)', () => {
  it('offers a platform admin the entry to /admin/platform', () => {
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithExpertise('expert', false, { platformAdmin: true }),
    });
    const entry = screen.getByTestId('nav-admin-platform');
    expect(entry).toHaveAttribute('href', '/admin/platform');
    expect(entry).toHaveTextContent(/Platform administration|Plattform-Verwaltung/);
  });

  it('shows no entry to a member who is not a platform admin', () => {
    // The same `/users/me` flag the route guard reads: an entry shown here would
    // only lead onto the refusal page.
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithExpertise('expert', false, { platformAdmin: false }),
    });
    expect(screen.queryByTestId('nav-admin-platform')).toBeNull();
  });

  it.each(['/admin/platform', '/admin/tenants/t-1', '/admin/plans'])(
    'marks the entry as selected on %s — every admin page belongs to the hub',
    (route) => {
      renderWithProviders(<Sidebar open />, {
        store: createStoreWithExpertise('expert', false, { platformAdmin: true }),
        route,
      });
      expect(screen.getByTestId('nav-admin-platform')).toHaveClass('Mui-selected');
    },
  );

  it('marks the entry as the current page only on the hub itself', () => {
    renderWithProviders(<Sidebar open />, {
      store: createStoreWithExpertise('expert', false, { platformAdmin: true }),
      route: '/admin/plans',
    });
    expect(screen.getByTestId('nav-admin-platform')).not.toHaveAttribute('aria-current');
  });
});

describe('Sidebar — settings links (F-11, #2935)', () => {
  it('points the beginner hint at the experience level section', () => {
    renderWithProviders(<Sidebar open />, { store: createStoreWithExpertise('beginner') });
    expect(screen.getByTestId('nav-beginner-hint')).toHaveAttribute('href', '/settings/display#experience');
  });

  it('keeps the settings entry selected inside a settings group', () => {
    renderWithProviders(<Sidebar open />, { store: createStoreWithExpertise('expert'), route: '/settings/security' });
    expect(screen.getByTestId('nav-settings')).toHaveAttribute('aria-current', 'page');
  });
});
