import { describe, expect, it } from 'vitest';
import ts from 'typescript';
import type { RouteObject } from 'react-router-dom';
import { publicRouter } from '@/pages/public/publicRouter';
import { router } from '@/routes/AppRoutes';

/**
 * #3250 — an in-app path written in the source leads to a route that exists.
 *
 * Four links pointed at no route (`/ernte/${key}`, `/aufgaben/${key}`, `/account#ha`, the breadcrumb
 * `/aufgaben`): the router answered them with the 404 page, and the harvest batch detail page was
 * unreachable from the UI because the only link to it was one of them. Nothing noticed, because a path
 * is a plain string to the compiler.
 *
 * **What is read.** Every string literal and template literal of the production sources (AST, TypeScript
 * compiler API — comments are not literals) that is an absolute path (`/…`) and
 *
 * - whose first segment is the first segment of a registered route — **wherever it stands**: a `to=`, a
 *   `navigate()` argument, a `getRowHref` arrow, a `path:` / `parent:` property of the sidebar or the
 *   breadcrumb map, a helper's `return`, a module-level constant; or
 * - that stands in a {@link LINK_CONTEXTS link position} — then whatever its first segment is, which is
 *   what catches a link into a page that no longer exists at all (`/account#ha`).
 *
 * The route table is not written down here: it is read from the constructed router (`router.routes`).
 *
 * **What a literal must satisfy.** By default it matches a route in full: `?query` and `#hash` are cut
 * off, a `${…}` segment (or a `'/x/' + key` concatenation) stands for a route parameter and for nothing
 * else — `/ernte/${key}` does not match `ernte/batches`. A template that starts with a module-level
 * string constant of the same file (`` `${PLANT_LINK_BASE}/${key}` ``) is resolved first.
 *
 * A literal in one of the {@link PREFIX_CONTEXTS} is a path *prefix* on purpose (a module's `navPaths`,
 * a `startsWith` test, the key of the breadcrumb map) and must be a route or the beginning of one. A
 * literal in one of the {@link IGNORED_CONTEXTS} is a request URL, not an app path. Every other position
 * is strict — a new way of writing a path is therefore judged as a link until someone classifies it,
 * instead of slipping past a scan that only knows the forms of the day.
 *
 * **Not covered (known false negatives).**
 * - A path built without a literal that starts it: a helper (`settingsSectionPath('ha')`,
 *   `settingsGroupPath(…)` — typed, and pinned by `settingsLinksUseGroups.test.ts`), a constant imported
 *   from another module in front of a suffix, a variable handed through props (`to={crumb.path}`,
 *   `to={item.path}`). The literal such a value is made from is read where it is written; only the
 *   composition is not followed.
 * - A relative link (`to=".."`, `to="?tab=x"`, `navigate(-1)`) and a location object without a
 *   `pathname` (`navigate({ search })`).
 * - A path outside the registered first segments in a position this file does not name as a link
 *   position: a `navigate` kept under another name (`const go = useNavigate(); go('/account')`).
 * - A `${…}` glued to a word (`` `/aufgaben/queue${search}` ``) is read as a key and reported; write the
 *   query as `?${…}` or use a location object.
 * - The suffix behind a concatenated key (`'/ernte/batches/' + key + '/edit'`): only the literal that
 *   starts the path is read.
 * - The route table is the one of the mode the tests run in; a route that exists in one mode only
 *   counts for all code.
 * - A URL the server sends (`tip.action_url`, a notification's `action_url`, `detail_url` of a diagnosis
 *   candidate, the `ui_link()` of the MCP server): it is data, not source.
 * - Whether the route's page can be *reached* — that a link exists somewhere. This guard only refuses
 *   links that lead nowhere.
 * - `/src/api/**`: every path there is a request path of the REST API.
 */

const SOURCES = import.meta.glob(
  ['/src/**/*.ts', '/src/**/*.tsx', '!/src/test/**', '!/src/**/*.test.ts', '!/src/**/*.test.tsx', '!/src/api/**'],
  { query: '?raw', import: 'default', eager: true },
) as Record<string, string>;

/** Stands for one `${…}` of a template literal. */
const HOLE = '\u0000';

/** Positions in which a literal is a link target whatever its first segment is. */
const LINK_CONTEXTS: ReadonlySet<string> = new Set([
  'attr:to',
  'attr:href',
  'attr:getRowHref',
  'call:navigate',
  'call:onNavigate',
  'prop:path',
  'prop:to',
  'prop:parent',
  'prop:listPath',
  'prop:target',
  // A location object, a full-page navigation and a loader redirect name a path as well.
  'prop:pathname',
  'assign:href',
  'call:open',
  'call:assign',
  'call:redirect',
]);

interface ContextRule {
  /** Whether the literal's position is this one. */
  matches: (site: LiteralSite) => boolean;
  reason: string;
}

/** Positions whose literal is a path prefix on purpose: a route, or the beginning of one. */
const PREFIX_CONTEXTS: Record<string, ContextRule> = {
  mapKey: {
    matches: (s) => s.context === 'key',
    reason: 'the key of a path map (breadcrumbMap, navItemConfig): resolved by prefix for detail pages',
  },
  moduleNavPaths: {
    matches: (s) => s.context === 'call:def' && s.file.endsWith('/config/moduleCatalog.ts'),
    reason: 'navPaths of a module: findModuleByPath matches the path and every sub-path',
  },
  activeFor: {
    matches: (s) => s.context === 'prop:activeFor',
    reason: 'the prefixes under which a bottom-navigation destination is the active one',
  },
  noReturnPrefixes: {
    matches: (s) => s.context === 'var:NO_RETURN_PREFIXES',
    reason: 'the path prefixes a sign-in never returns to',
  },
  linkBase: {
    matches: (s) => /^var:[A-Z_]+_LINK_BASE$/.test(s.context),
    reason: 'the list half of a detail link; the composed link is read where the template is written',
  },
  startsWith: {
    matches: (s) => s.context === 'call:startsWith',
    reason: 'a test of the current location against an area of the app',
  },
};

/** Positions whose literal is a request URL of the REST API, not an app path. */
const IGNORED_CONTEXTS: Record<string, ContextRule> = {
  apiCall: {
    matches: (s) => /(^|\.)(client|apiClient|plainClient)\.(get|post|put|patch|delete)$/.test(s.callee),
    reason: 'a request path handed to the API client',
  },
  backendUrl: {
    matches: (s) => s.context === 'assign:href' && s.text.startsWith('/api/'),
    reason: 'a full-page navigation to the backend (the OAuth start), not an app path',
  },
  requestUrlTest: {
    matches: (s) => s.callee === 'url.includes' && s.file.endsWith('/auth/AuthProvider.tsx'),
    reason: 'the interceptor tests the URL of a failed request',
  },
};

interface LiteralSite {
  file: string;
  line: number;
  /** The path as written, each `${…}` replaced by {@link HOLE}. */
  text: string;
  /** `attr:to`, `call:navigate`, `prop:path`, `key`, `var:NAME`, or `` when nothing classifies it. */
  context: string;
  /** The callee's source text when the context is a call, else ``. */
  callee: string;
}

// ── route table ─────────────────────────────────────────────────────────────

function collectPatterns(routes: RouteObject[], parent = ''): string[] {
  const out: string[] = [];
  for (const route of routes) {
    const pattern = route.path ? (parent ? `${parent}/${route.path}` : route.path) : parent;
    if (route.path !== undefined || route.index) out.push(pattern);
    if (route.children) out.push(...collectPatterns(route.children, pattern));
  }
  return out;
}

const ROUTE_PATTERNS = [...new Set(collectPatterns(router.routes))].filter((p) => p !== '*');
/** `public.html` is an app of its own (F-42): its paths lead nowhere in the signed-in one, and the other way round. */
const PUBLIC_ROUTE_PATTERNS = collectPatterns(publicRouter.routes).filter((p) => p !== '*');

function patternsFor(file: string): readonly string[] {
  return file.startsWith('/src/pages/public/') ? PUBLIC_ROUTE_PATTERNS : ROUTE_PATTERNS;
}

function segmentsOf(path: string): string[] {
  return path.split('/').filter(Boolean);
}

/** Each pattern as the segment lists it accepts: an optional segment (`:group?`) yields both forms. */
function expandPattern(pattern: string): string[][] {
  let forms: string[][] = [[]];
  for (const segment of segmentsOf(pattern)) {
    const optional = segment.endsWith('?');
    const value = optional ? segment.slice(0, -1) : segment;
    const extended = forms.map((form) => [...form, value]);
    forms = optional ? [...forms, ...extended] : extended;
  }
  return forms;
}

function pathSegments(text: string): string[] {
  return segmentsOf(text.split(/[?#]/)[0]);
}

/**
 * Route parameters that name one of a fixed set of words rather than a record's key. `:group` is the
 * settings group (`/settings/display`); which words exist is pinned by `settingsLinksUseGroups.test.ts`.
 */
const WORD_PARAMETERS: ReadonlySet<string> = new Set([':group']);

/** Whether one written segment may stand where the route has `routeSegment`. */
function segmentMatches(written: string, routeSegment: string): boolean {
  // A `${…}` (or a `:key` written into a module's navPath) is a key: it fits a parameter only. And a
  // parameter takes a key only: a word written out where the route has `:key` (`/ernte/batches/new`)
  // opens the detail page of a record that does not exist.
  const isKey = written.includes(HOLE) || written.startsWith(':');
  if (WORD_PARAMETERS.has(routeSegment)) return true;
  return routeSegment.startsWith(':') ? isKey : !isKey && written === routeSegment;
}

export function matchesRoute(text: string, patterns: readonly string[], asPrefix = false): boolean {
  const written = pathSegments(text);
  return patterns.some((pattern) =>
    expandPattern(pattern).some((form) => {
      if (asPrefix ? written.length > form.length : written.length !== form.length) return false;
      return written.every((segment, i) => segmentMatches(segment, form[i]));
    }),
  );
}

// ── literal sweep ───────────────────────────────────────────────────────────

function unparenthesised(node: ts.Expression): ts.Expression {
  let current = node;
  while (ts.isParenthesizedExpression(current)) current = current.expression;
  return current;
}

/** Module-level `const NAME = '/…'` of one file, for templates that start with such a constant. */
function moduleStringConstants(sourceFile: ts.SourceFile): Map<string, string> {
  const constants = new Map<string, string>();
  for (const statement of sourceFile.statements) {
    if (!ts.isVariableStatement(statement)) continue;
    for (const declaration of statement.declarationList.declarations) {
      if (!ts.isIdentifier(declaration.name) || !declaration.initializer) continue;
      const init = unparenthesised(declaration.initializer);
      if (ts.isStringLiteral(init) || ts.isNoSubstitutionTemplateLiteral(init)) {
        constants.set(declaration.name.text, init.text);
      }
    }
  }
  return constants;
}

/** The path a literal node writes, `${…}` as {@link HOLE}; `null` when the node is not a literal. */
function literalText(node: ts.Node, constants: ReadonlyMap<string, string>): string | null {
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
    // `'/ernte/' + key`: the right operand is a key like a template's `${…}`.
    const parent = node.parent;
    const concatenated =
      ts.isBinaryExpression(parent) && parent.operatorToken.kind === ts.SyntaxKind.PlusToken && parent.left === node;
    return concatenated ? node.text + HOLE : node.text;
  }
  if (ts.isTemplateExpression(node)) {
    let text = node.head.text;
    node.templateSpans.forEach((span, index) => {
      const expression = unparenthesised(span.expression);
      const base = index === 0 && text === '' && ts.isIdentifier(expression) ? constants.get(expression.text) : undefined;
      text += (base ?? HOLE) + span.literal.text;
    });
    return text;
  }
  return null;
}

function calleeName(expression: ts.Expression): string {
  if (ts.isIdentifier(expression)) return expression.text;
  if (ts.isPropertyAccessExpression(expression)) return expression.name.text;
  return '';
}

const COMPARISONS: ReadonlySet<ts.SyntaxKind> = new Set([
  ts.SyntaxKind.EqualsEqualsEqualsToken,
  ts.SyntaxKind.ExclamationEqualsEqualsToken,
  ts.SyntaxKind.EqualsEqualsToken,
  ts.SyntaxKind.ExclamationEqualsToken,
]);

/** The nearest enclosing position that says what a literal is used for. */
function contextOf(node: ts.Node): { context: string; callee: string } {
  let child: ts.Node = node;
  for (let parent = node.parent; parent; child = parent, parent = parent.parent) {
    if (ts.isJsxAttribute(parent)) return { context: `attr:${parent.name.getText()}`, callee: '' };
    if (ts.isPropertyAssignment(parent)) {
      if (parent.name === child) return { context: 'key', callee: '' };
      return { context: `prop:${parent.name.getText().replace(/^['"`]|['"`]$/g, '')}`, callee: '' };
    }
    if (ts.isCallExpression(parent) && parent.expression !== child) {
      return { context: `call:${calleeName(parent.expression)}`, callee: parent.expression.getText() };
    }
    if (ts.isVariableDeclaration(parent) && ts.isIdentifier(parent.name)) {
      return { context: `var:${parent.name.text}`, callee: '' };
    }
    if (ts.isFunctionDeclaration(parent) && parent.name) return { context: `fn:${parent.name.text}`, callee: '' };
    if (
      ts.isBinaryExpression(parent) &&
      parent.operatorToken.kind === ts.SyntaxKind.EqualsToken &&
      parent.right === child &&
      ts.isPropertyAccessExpression(parent.left)
    ) {
      return { context: `assign:${parent.left.name.text}`, callee: '' };
    }
    if (ts.isBinaryExpression(parent) && COMPARISONS.has(parent.operatorToken.kind)) {
      return { context: 'compare', callee: '' };
    }
  }
  return { context: '', callee: '' };
}

/** Every absolute-path literal of one source file, with the position it stands in. */
export function pathLiterals(file: string, source: string): LiteralSite[] {
  const kind = file.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  const sourceFile = ts.createSourceFile(file, source, ts.ScriptTarget.Latest, true, kind);
  const constants = moduleStringConstants(sourceFile);
  const sites: LiteralSite[] = [];
  const visit = (node: ts.Node) => {
    // An import specifier (`'@/x'`) is a string literal too, but never starts with `/`.
    const text = literalText(node, constants);
    if (text !== null && /^\/(?!\/)/.test(text)) {
      const { line } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
      sites.push({ file, line: line + 1, text, ...contextOf(node) });
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  return sites;
}

function firstSegments(patterns: readonly string[]): Set<string> {
  return new Set(patterns.map((p) => segmentsOf(p)[0]).filter((s): s is string => Boolean(s) && !s.startsWith(':')));
}

function ruleOf(rules: Record<string, ContextRule>, site: LiteralSite): string | null {
  return Object.keys(rules).find((id) => rules[id].matches(site)) ?? null;
}

function shown(site: LiteralSite): string {
  return `${site.file}:${site.line} [${site.context || 'unclassified'}] ${site.text.split(HOLE).join('${…}')}`;
}

interface Verdict {
  site: LiteralSite;
  /** The rule that classified the literal, `strict` for a link, `null` when it is not an app path. */
  rule: string | null;
  dead: boolean;
}

export function judge(site: LiteralSite, patterns: readonly string[]): Verdict {
  const ignored = ruleOf(IGNORED_CONTEXTS, site);
  if (ignored) return { site, rule: ignored, dead: false };
  const first = pathSegments(site.text)[0] ?? '';
  const inAppPathSpace = first === '' || firstSegments(patterns).has(first);
  if (!inAppPathSpace && !LINK_CONTEXTS.has(site.context)) return { site, rule: null, dead: false };
  const prefix = ruleOf(PREFIX_CONTEXTS, site);
  if (prefix) return { site, rule: prefix, dead: !matchesRoute(site.text, patterns, true) };
  return { site, rule: 'strict', dead: !matchesRoute(site.text, patterns) };
}

export function deadLinks(file: string, source: string, patterns: readonly string[]): string[] {
  return pathLiterals(file, source)
    .map((site) => judge(site, patterns))
    .filter((verdict) => verdict.dead)
    .map((verdict) => shown(verdict.site));
}

const VERDICTS = Object.entries(SOURCES).flatMap(([file, source]) =>
  pathLiterals(file, source).map((site) => judge(site, patternsFor(file))),
);

describe('in-app paths resolve to a route (#3250)', () => {
  it('reads a real route table and real sources', () => {
    // A sweep that found nothing would make the check below vacuous.
    expect(ROUTE_PATTERNS.length).toBeGreaterThan(80);
    expect(ROUTE_PATTERNS).toContain('ernte/batches/:key');
    expect(Object.keys(SOURCES).length).toBeGreaterThan(300);
    expect(VERDICTS.filter((v) => v.rule === 'strict').length).toBeGreaterThan(300);
  });

  it('finds no path that leads to no route', () => {
    expect(VERDICTS.filter((v) => v.dead).map((v) => shown(v.site))).toEqual([]);
  });

  it('reads the forms a link is written in', () => {
    // The forms the app writes today. A sweep that lost one of them would report nothing for it.
    const contexts = new Set(VERDICTS.filter((v) => v.rule === 'strict').map((v) => v.site.context));
    for (const context of ['attr:to', 'attr:getRowHref', 'call:navigate', 'prop:path', 'prop:parent', 'prop:listPath']) {
      expect(LINK_CONTEXTS).toContain(context);
      expect(contexts, `no literal read in ${context}`).toContain(context);
    }
  });

  it('keeps no exemption that no literal needs any more', () => {
    const used = new Set(VERDICTS.map((v) => v.rule));
    for (const id of [...Object.keys(PREFIX_CONTEXTS), ...Object.keys(IGNORED_CONTEXTS)]) {
      expect(used, `exemption ${id} matches nothing`).toContain(id);
    }
  });

  describe('matchesRoute', () => {
    const patterns = ['ernte/batches', 'ernte/batches/:key', 'settings/:group?', 'dashboard', ''];

    it('lets a key stand for a parameter only', () => {
      expect(matchesRoute(`/ernte/batches/${HOLE}`, patterns)).toBe(true);
      expect(matchesRoute(`/ernte/${HOLE}`, patterns)).toBe(false);
    });

    it('cuts query and hash, expands an optional segment, accepts the root', () => {
      expect(matchesRoute(`/ernte/batches?tab=${HOLE}`, patterns)).toBe(true);
      expect(matchesRoute('/settings', patterns)).toBe(true);
      expect(matchesRoute('/settings/display#theme', patterns)).toBe(true);
      expect(matchesRoute('/settings/display/more', patterns)).toBe(false);
      expect(matchesRoute('/', patterns)).toBe(true);
    });

    it('accepts the beginning of a route as a prefix, not a stranger', () => {
      expect(matchesRoute('/ernte', patterns, true)).toBe(true);
      expect(matchesRoute('/ernte/', patterns, true)).toBe(true);
      expect(matchesRoute('/ernten', patterns, true)).toBe(false);
    });
  });

  describe('detector fixtures', () => {
    const patterns = [
      'ernte/batches',
      'ernte/batches/:key',
      'aufgaben/queue',
      'aufgaben/tasks/:key',
      'aufgaben/workflows',
      'settings/:group?',
      'pflanzen/plant-instances/:key',
    ];
    const dead = (source: string) => deadLinks('/src/pages/x/Page.tsx', source, patterns);

    it('reports the four links of #3250, each in the form it was written in', () => {
      expect(dead('const a = <DataTable getRowHref={(r) => `/ernte/${r.key}`} />;')).toHaveLength(1);
      expect(dead('function f() { navigate(`/aufgaben/${cloned.key}`); }')).toHaveLength(1);
      expect(dead('const a = <Link component={RouterLink} to="/account#ha">x</Link>;')).toHaveLength(1);
      expect(dead("const crumbs = [{ label: 'nav.aufgaben', path: '/aufgaben' }];")).toHaveLength(1);
    });

    it('accepts the corrected forms', () => {
      expect(dead('const a = <DataTable getRowHref={(r) => `/ernte/batches/${r.key}`} />;')).toEqual([]);
      expect(dead('function f() { navigate(`/aufgaben/tasks/${cloned.key}`); }')).toEqual([]);
      expect(dead("const crumbs = [{ label: 'nav.aufgaben', path: '/aufgaben/queue' }];")).toEqual([]);
      expect(dead('const a = <Link to={`/settings/integrations#${section}`}>x</Link>;')).toEqual([]);
    });

    it('reads a path wherever it is written, not only in a link attribute', () => {
      expect(dead('function hrefOf(key: string) { return `/ernte/${key}`; }')).toHaveLength(1);
      expect(dead("const target = done ? '/aufgaben/queue' : '/aufgaben/done';")).toHaveLength(1);
      expect(dead("const href = '/ernte/' + key;")).toHaveLength(1);
      expect(dead("const config = { parent: '/aufgaben' };")).toHaveLength(1);
      expect(dead("const config = { listPath: '/aufgaben/list' };")).toHaveLength(1);
    });

    it('refuses a word written where the route takes a key', () => {
      expect(dead("function f() { navigate('/ernte/batches/new'); }")).toHaveLength(1);
      expect(dead('const a = <Link to="/aufgaben/tasks/create">x</Link>;')).toHaveLength(1);
      expect(dead('const a = <Link to="/settings/display">x</Link>;')).toEqual([]);
    });

    it('reads a location object, a full-page navigation and a redirect', () => {
      expect(dead("function f() { navigate({ pathname: '/account', hash: 'ha' }); }")).toHaveLength(1);
      expect(dead("function f() { window.location.href = '/account'; }")).toHaveLength(1);
      expect(dead("function f() { window.open('/account'); }")).toHaveLength(1);
      expect(dead("const loader = () => redirect('/account');")).toHaveLength(1);
      expect(dead("function f() { window.location.href = '/aufgaben/queue'; }")).toEqual([]);
      expect(dead('function f() { window.location.href = `/api/v1/auth/oauth/${slug}`; }')).toEqual([]);
    });

    it('resolves a template that starts with a constant of the same file', () => {
      expect(dead("const PLANT_LINK_BASE = '/pflanzen/plant-instances';\nconst a = <Link to={`${PLANT_LINK_BASE}/${k}`} />;")).toEqual([]);
      expect(dead("const PLANT_LINK_BASE = '/pflanzen/plants';\nconst a = <Link to={`${PLANT_LINK_BASE}/${k}`} />;")).not.toEqual([]);
    });

    it('holds a prefix position to a real prefix', () => {
      expect(dead("const map = { '/aufgaben/tasks': 1, '/aufgaben/gone': 2 };")).toHaveLength(1);
      expect(dead("const here = pathname.startsWith('/ernte/') || pathname.startsWith('/lager/');")).toEqual([]);
      expect(dead("const here = pathname.startsWith('/ernte/alt/');")).toHaveLength(1);
    });

    it('leaves request paths, comments and foreign strings alone', () => {
      expect(dead("const r = await client.get('/aufgaben/overdue');")).toEqual([]);
      expect(dead('// the old `/ernte/${key}` link\nconst a = 1;')).toEqual([]);
      expect(dead("const mime = '/x/y'; const icon = '/kami/leaf.svg';")).toEqual([]);
      expect(dead('const a = <a href="https://example.org/ernte/1">x</a>;')).toEqual([]);
    });
  });
});
