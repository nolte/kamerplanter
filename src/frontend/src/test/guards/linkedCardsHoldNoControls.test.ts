import { describe, expect, it } from 'vitest';
import ts from 'typescript';
import { resolveDeclaration } from './astScope';

/**
 * #3276 — a mobile card that is a link holds no controls.
 *
 * A `DataTable` row with `getRowHref` renders, below the mobile breakpoint, as a `LinkedCard`: a
 * `role="link"` box around the whole `mobileCardRenderer(row)` output. A button inside it is nested
 * interactive content — invalid, and a screen reader folds the button labels into the link's name
 * ("Salat … Generate runs Edit Delete"). The succession plan list and the active tasks of a plant put
 * their row actions exactly there. Row actions belong in `mobileCardActions`, which `DataTable` renders
 * as a sibling of the linked card. (A card with `onRowClick` and no URL is out of scope here: it
 * already turns into a `group` when it holds controls, see `assignActionCardRole`.)
 *
 * **The rule.** A JSX `DataTable` element (also `DataTable<T>`) that carries `getRowHref` must not
 * contain an interactive element inside its `mobileCardRenderer` value. Interactive means one of
 * {@link INTERACTIVE_ELEMENTS}, or any element with one of {@link INTERACTIVE_ATTRIBUTES}, a non-negative
 * `tabIndex`, or `role="button"` / `role="link"` (a chip rendered as a router link is as much a nested
 * link as an `<a>`).
 *
 * **The one exception** is a link to *another* page that is part of the card's content (a plant chip,
 * a deep link behind a field value). It carries `data-card-content-link="true"` on the element itself;
 * the marker is accepted only on an element that is a link (`to` / `href`, or `Link` / `a`) and excuses
 * that element alone — a control inside it is still reported. The runtime report in `LinkedCard`
 * (`nestedControlReport.ts`) skips the same marker.
 *
 * **One level deep.** The scan follows one level of indirection to a function declared in the same
 * file, resolved in the scope of the use (enclosing component first, then the file): a call such as
 * `renderTaskActions(row)`, a function passed by reference as an attribute value
 * (`trailing={renderTaskActions}`), and a local component used as `<TaskCardActions row={row} />`.
 * A renderer passed by name (`mobileCardRenderer={renderCard}`, also wrapped in `useCallback`) counts as
 * the renderer itself, so its own calls are followed one level further. Imported components are not
 * resolved; the runtime report covers those in development and tests.
 *
 * **Nothing passes unjudged.** A renderer that is not a function the scan can see — a member
 * (`renderers.card`), a parameter or prop, an alias, a factory call — is a finding of its own
 * (`unresolved-renderer`), and the coverage test pins that none is left.
 *
 * The detector is pinned by fixtures in both directions at the end of this file.
 */

const SOURCES = import.meta.glob(['/src/**/*.tsx'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

function isProductionSource(path: string): boolean {
  return !/\.(test|spec)\.tsx$/.test(path) && !path.startsWith('/src/test/') && !path.includes('/__mocks__/');
}

/** Elements that are a control or a link on their own, with or without a handler. */
export const INTERACTIVE_ELEMENTS: ReadonlySet<string> = new Set([
  'Button',
  'IconButton',
  'Fab',
  'Checkbox',
  'Switch',
  'Radio',
  'TextField',
  'Select',
  'NativeSelect',
  'InputBase',
  'Autocomplete',
  'Slider',
  'Rating',
  'ToggleButton',
  'LoadingButton',
  'ButtonBase',
  'CardActionArea',
  'ListItemButton',
  'MenuItem',
  'Tab',
  // Renders a real <button> trigger (#1290).
  'HelpTooltip',
  'Link',
  'a',
  'button',
  'input',
  'select',
  'textarea',
]);

/** Attributes that make any element interactive. */
const INTERACTIVE_ATTRIBUTES: ReadonlySet<string> = new Set(['onClick', 'onKeyDown', 'to', 'href']);

/** Roles that make any element a control or a link. */
const INTERACTIVE_ROLES: ReadonlySet<string> = new Set(['button', 'link']);

/** The marker of an intended content link inside a linked card (`CARD_CONTENT_LINK_ATTRIBUTE`). */
const CONTENT_LINK_MARKER = 'data-card-content-link';

export interface LinkedCardControl {
  /** 1-based line of the interactive element (of the renderer, for `unresolved-renderer`). */
  line: number;
  /** Its tag name as written (the renderer expression, for `unresolved-renderer`). */
  element: string;
  /** 1-based line of the `DataTable` whose linked card holds it. */
  tableLine: number;
  /** The same-file function the scan followed to reach it, if any. */
  via: string | null;
  /**
   * Absent for a control inside the card. `marker-on-non-link`: the content-link marker sits on an
   * element that is not a link. `unresolved-renderer`: the renderer is not a function the scan can see.
   */
  kind?: 'marker-on-non-link' | 'unresolved-renderer';
}

function lineOf(node: ts.Node, source: ts.SourceFile): number {
  return source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1;
}

function jsxAttribute(attributes: ts.JsxAttributes, name: string, source: ts.SourceFile): ts.JsxAttribute | undefined {
  return attributes.properties.find(
    (a): a is ts.JsxAttribute => ts.isJsxAttribute(a) && a.name.getText(source) === name,
  );
}

/** The value of an attribute as a literal: `"x"`, `{'x'}`, `{0}`, `{-1}`; `undefined` for anything else. */
function literalValue(attribute: ts.JsxAttribute): string | undefined {
  let value: ts.Node | undefined = attribute.initializer;
  if (value && ts.isJsxExpression(value)) value = value.expression;
  if (!value) return undefined;
  if (ts.isStringLiteral(value) || ts.isNoSubstitutionTemplateLiteral(value) || ts.isNumericLiteral(value)) {
    return value.text;
  }
  if (ts.isPrefixUnaryExpression(value) && value.operator === ts.SyntaxKind.MinusToken && ts.isNumericLiteral(value.operand)) {
    return `-${value.operand.text}`;
  }
  return undefined;
}

function isInteractive(tagName: string, attributes: ts.JsxAttributes, source: ts.SourceFile): boolean {
  if (INTERACTIVE_ELEMENTS.has(tagName)) return true;
  return attributes.properties.some((a) => {
    if (!ts.isJsxAttribute(a)) return false;
    const name = a.name.getText(source);
    if (INTERACTIVE_ATTRIBUTES.has(name)) return true;
    // A tab stop: any tabIndex that is not a literal negative number.
    if (name === 'tabIndex') return !(Number(literalValue(a)) < 0);
    if (name === 'role') return INTERACTIVE_ROLES.has(literalValue(a) ?? '');
    return false;
  });
}

/** An element that is a link to somewhere: `Link`, `a`, or anything with `to` / `href`. */
function isLink(tagName: string, attributes: ts.JsxAttributes, source: ts.SourceFile): boolean {
  return (
    tagName === 'Link' ||
    tagName === 'a' ||
    jsxAttribute(attributes, 'to', source) !== undefined ||
    jsxAttribute(attributes, 'href', source) !== undefined
  );
}

function hasContentLinkMarker(attributes: ts.JsxAttributes, source: ts.SourceFile): boolean {
  const marker = jsxAttribute(attributes, CONTENT_LINK_MARKER, source);
  return marker !== undefined && literalValue(marker) === 'true';
}

interface ScannedControl {
  node: ts.Node;
  element: string;
  kind?: LinkedCardControl['kind'];
}

/**
 * Every interactive JSX element below `root`, with the same-file names it delegates to: calls of a plain
 * identifier, local tags, and identifiers passed as an attribute value (a function reference).
 */
function scan(root: ts.Node, source: ts.SourceFile) {
  const controls: ScannedControl[] = [];
  const delegates: { name: string; at: ts.Node }[] = [];
  const visit = (node: ts.Node) => {
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      const element = node.tagName.getText(source);
      if (hasContentLinkMarker(node.attributes, source)) {
        // An intended content link passes; the marker on anything else is a misuse.
        if (!isLink(element, node.attributes, source)) controls.push({ node, element, kind: 'marker-on-non-link' });
      } else if (isInteractive(element, node.attributes, source)) {
        controls.push({ node, element });
      }
      // A component of this file used as a tag is a function call one level down.
      if (/^[A-Z]/.test(element) && ts.isIdentifier(node.tagName)) delegates.push({ name: element, at: node });
    }
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression)) {
      delegates.push({ name: node.expression.text, at: node });
    }
    // `trailing={renderTaskActions}` hands the function over to be called later: as good as a call.
    if (ts.isJsxAttribute(node) && node.initializer && ts.isJsxExpression(node.initializer)) {
      const value = node.initializer.expression;
      if (value && ts.isIdentifier(value)) delegates.push({ name: value.text, at: value });
    }
    ts.forEachChild(node, visit);
  };
  visit(root);
  return { controls, delegates };
}

/** The function a renderer passed by name stands for, unwrapping `useCallback(fn, deps)`; else undefined. */
function rendererFunction(declaration: ts.Node): ts.Node | undefined {
  if (ts.isArrowFunction(declaration) || ts.isFunctionExpression(declaration) || ts.isFunctionDeclaration(declaration)) {
    return declaration;
  }
  if (
    ts.isCallExpression(declaration) &&
    ts.isIdentifier(declaration.expression) &&
    declaration.expression.text === 'useCallback' &&
    declaration.arguments[0] &&
    (ts.isArrowFunction(declaration.arguments[0]) || ts.isFunctionExpression(declaration.arguments[0]))
  ) {
    return declaration.arguments[0];
  }
  return undefined;
}

export interface LinkedCardAnalysis {
  findings: LinkedCardControl[];
  /** `DataTable`s with `getRowHref` whose `mobileCardRenderer` the scan could see and judge. */
  judged: number;
  /** `DataTable`s with `getRowHref` whose `mobileCardRenderer` it could not resolve (each also a finding). */
  unresolved: number;
}

/** Judges the linked mobile card of every `DataTable` with `getRowHref` and `mobileCardRenderer` in `code`. */
export function analyzeLinkedCardTables(code: string, fileName = 'x.tsx'): LinkedCardAnalysis {
  const source = ts.createSourceFile(fileName, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const findings: LinkedCardControl[] = [];
  let judged = 0;
  let unresolved = 0;

  const report = (controls: ScannedControl[], tableLine: number, via: string | null) => {
    for (const { node, element, kind } of controls) {
      findings.push({ line: lineOf(node, source), element, tableLine, via, ...(kind && { kind }) });
    }
  };

  const checkTable = (tag: ts.JsxOpeningElement | ts.JsxSelfClosingElement) => {
    if (!jsxAttribute(tag.attributes, 'getRowHref', source)) return;
    const renderer = jsxAttribute(tag.attributes, 'mobileCardRenderer', source);
    const initializer = renderer?.initializer;
    if (!initializer || !ts.isJsxExpression(initializer) || !initializer.expression) return;
    const expression = initializer.expression;
    const tableLine = lineOf(tag, source);

    // An inline function is the renderer; a name is followed to the function it binds (the renderer
    // itself, so its calls are the one level below). Anything else cannot be judged and is reported.
    let rendererRoot: ts.Node | undefined;
    if (ts.isArrowFunction(expression) || ts.isFunctionExpression(expression)) {
      rendererRoot = expression;
    } else if (ts.isIdentifier(expression)) {
      const declaration = resolveDeclaration(expression.text, expression);
      rendererRoot = declaration && rendererFunction(declaration);
    }
    if (!rendererRoot) {
      unresolved += 1;
      findings.push({
        line: lineOf(expression, source),
        element: expression.getText(source),
        tableLine,
        via: null,
        kind: 'unresolved-renderer',
      });
      return;
    }
    judged += 1;

    const own = scan(rendererRoot, source);
    report(own.controls, tableLine, null);
    const followed = new Set<ts.Node>();
    for (const { name, at } of own.delegates) {
      const declaration = resolveDeclaration(name, at);
      if (!declaration || followed.has(declaration) || declaration === rendererRoot) continue;
      followed.add(declaration);
      report(scan(declaration, source).controls, tableLine, name);
    }
  };

  const visit = (node: ts.Node) => {
    if ((ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) && node.tagName.getText(source) === 'DataTable') {
      checkTable(node);
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return { findings, judged, unresolved };
}

/** Interactive elements (and unresolved renderers) inside the linked mobile cards of `code`. */
export function findLinkedCardControls(code: string, fileName = 'x.tsx'): LinkedCardControl[] {
  return analyzeLinkedCardTables(code, fileName).findings;
}

function rel(path: string): string {
  return path.replace(/^\/src\//, '');
}

function describeFinding(f: LinkedCardControl & { file: string }): string {
  const at = `${f.file}:${f.line}`;
  if (f.kind === 'unresolved-renderer') {
    return (
      `${at} the mobileCardRenderer \`${f.element}\` of the DataTable at line ${f.tableLine} is not a function ` +
      'this guard can see — pass an inline function or a same-file function by name'
    );
  }
  if (f.kind === 'marker-on-non-link') {
    return (
      `${at} <${f.element}> carries data-card-content-link but is not a link — the marker is for links to ` +
      'another page in the card content only; move a row action to mobileCardActions'
    );
  }
  return (
    `${at} <${f.element}>${f.via ? ` (via ${f.via})` : ''} sits inside the linked card of the DataTable at line ` +
    `${f.tableLine} — move a row action to mobileCardActions; mark a link to another page that is part of ` +
    'the card content with data-card-content-link="true"'
  );
}

const production = Object.entries(SOURCES).filter(([path]) => isProductionSource(path));

describe('a linked mobile card holds no controls (#3276)', () => {
  const analyses = production.map(([path, code]) => ({ file: rel(path), ...analyzeLinkedCardTables(code, path) }));
  const findings = analyses.flatMap(({ file, findings: own }) => own.map((f) => ({ ...f, file })));

  it('no DataTable with getRowHref renders a control inside its mobileCardRenderer', () => {
    expect(findings.map(describeFinding)).toEqual([]);
  });

  it('scans a realistic share of the source tree and judges every linked-card renderer it sees', () => {
    // A glob or parser failure that finds nothing would pass the rule above vacuously.
    expect(production.length).toBeGreaterThan(500);
    const judged = analyses.reduce((sum, a) => sum + a.judged, 0);
    const unresolved = analyses.reduce((sum, a) => sum + a.unresolved, 0);
    expect(judged).toBeGreaterThan(20);
    expect(unresolved).toBe(0);
  });
});

describe('findLinkedCardControls — fixtures', () => {
  it('reports the action buttons of a renderer shaped like the succession plan list before #3276', () => {
    const code = `export function X() {
  return (
    <DataTable
      getRowHref={(p) => \`/plans/\${p.key}\`}
      mobileCardRenderer={(p) => (
        <Box>
          <MobileCard title={p.name} chips={[{ id: 'status', content: <Chip label={p.status} /> }]} />
          <Box sx={{ display: 'flex' }}>
            <Button onClick={() => handleGenerate(p)}>generate</Button>
            <Button onClick={() => handleEdit(p)}>edit</Button>
            {canDelete && <Button color="error" onClick={() => setDeleteKey(p.key)}>delete</Button>}
          </Box>
        </Box>
      )}
    />
  );
}`;
    expect(findLinkedCardControls(code)).toEqual([
      { line: 9, element: 'Button', tableLine: 3, via: null },
      { line: 10, element: 'Button', tableLine: 3, via: null },
      { line: 11, element: 'Button', tableLine: 3, via: null },
    ]);
  });

  it('follows one level into a same-file function, as trailing={renderTaskActions(row)} did', () => {
    const code = `export function X() {
  const renderTaskActions = (row: Task) => (
    <Box onClick={(e) => e.stopPropagation()}>
      <Tooltip title="start"><span><IconButton aria-label="start" /></span></Tooltip>
    </Box>
  );
  return (
    <DataTable<Task>
      getRowHref={(row) => \`/tasks/\${row.key}\`}
      mobileCardRenderer={(row) => <MobileCard title={row.name} trailing={renderTaskActions(row)} />}
    />
  );
}`;
    expect(findLinkedCardControls(code).map((f) => `${f.line}:${f.element}:${f.via}`)).toEqual([
      '3:Box:renderTaskActions',
      '4:IconButton:renderTaskActions',
    ]);
  });

  it('follows a local component tag and a renderer passed by name', () => {
    const code = `function CardActions() {
  return <Chip component={RouterLink} to="/x" label="x" />;
}
export function X() {
  const renderCard = (row: Row) => <span>{row.name}<CardActions /></span>;
  return <DataTable getRowHref={() => '/a'} mobileCardRenderer={renderCard} />;
}`;
    expect(findLinkedCardControls(code).map((f) => `${f.element}:${f.via}`)).toEqual(['Chip:CardActions']);
  });

  it('accepts a clean renderer, actions in mobileCardActions, and a table without getRowHref', () => {
    const code = `export function X() {
  const renderTaskActions = (row: Task) => <IconButton aria-label="start" onClick={() => start(row)} />;
  return (<>
    <DataTable
      getRowHref={(p) => \`/plans/\${p.key}\`}
      mobileCardRenderer={(p) => <MobileCard title={p.name} subtitle={label(p)} chips={[{ id: 's', content: <Chip label="s" /> }]} />}
    />
    <DataTable
      getRowHref={(row) => \`/tasks/\${row.key}\`}
      mobileCardRenderer={(row) => <MobileCard title={row.name} />}
      mobileCardActions={(row) => renderTaskActions(row)}
    />
    <DataTable
      getRowHref={(p) => \`/plans/\${p.key}\`}
      mobileCardRenderer={(p) => <MobileCard title={p.name} />}
      mobileCardActions={(p) => <Button onClick={() => edit(p)}>edit</Button>}
    />
    <DataTable
      onRowClick={(p) => open(p)}
      mobileCardRenderer={(p) => <Box>{p.name}<Button onClick={() => edit(p)}>edit</Button></Box>}
    />
  </>);
}`;
    expect(findLinkedCardControls(code)).toEqual([]);
  });

  it('does not follow a function two levels deep, nor one of the same name in another component', () => {
    const code = `function A() {
  const actions = (row: Row) => <Button>a</Button>;
  return <span />;
}
function B() {
  const actions = (row: Row) => <span>{row.name}</span>;
  const deeper = (row: Row) => <span>{inner(row)}</span>;
  const inner = (row: Row) => <Button>b</Button>;
  return <DataTable getRowHref={() => '/b'} mobileCardRenderer={(row) => <div>{actions(row)}{deeper(row)}</div>} />;
}`;
    expect(findLinkedCardControls(code)).toEqual([]);
  });

  it('accepts a content link that carries the marker, and only that element', () => {
    const code = `function PlantChips({ plants }: Props) {
  return <>{plants.map((p) => <Chip key={p.key} component={RouterLink} to={\`/p/\${p.key}\`} data-card-content-link="true" />)}</>;
}
export function X() {
  return (
    <DataTable
      getRowHref={(r) => \`/logs/\${r.key}\`}
      mobileCardRenderer={(r) => (
        <MobileCard
          title={r.name}
          fields={[{ id: 'plants', value: <PlantChips plants={r.plants} /> }]}
          chips={[{ id: 'n', content: <Link to="/species" data-card-content-link="true"><Button>inner</Button></Link> }]}
        />
      )}
    />
  );
}`;
    // The marked Chip and Link pass; the Button inside the marked Link does not.
    expect(findLinkedCardControls(code).map((f) => `${f.line}:${f.element}`)).toEqual(['12:Button']);
  });

  it('refuses the content-link marker on an element that is not a link', () => {
    const code = `export function X() {
  return <DataTable getRowHref={() => '/a'} mobileCardRenderer={(r) => (
    <Button data-card-content-link="true" onClick={() => remove(r)}>delete</Button>
  )} />;
}`;
    expect(findLinkedCardControls(code)).toEqual([
      { line: 3, element: 'Button', tableLine: 2, via: null, kind: 'marker-on-non-link' },
    ]);
  });

  it('reports a clickable Chip action put into the card', () => {
    const code = `export function X() {
  return <DataTable getRowHref={() => '/a'} mobileCardRenderer={(r) => (
    <MobileCard title={r.name} chips={[{ id: 'x', content: <Chip label="archive" onClick={() => archive(r)} /> }]} />
  )} />;
}`;
    expect(findLinkedCardControls(code).map((f) => `${f.line}:${f.element}`)).toEqual(['3:Chip']);
  });

  it.each([
    'HelpTooltip term="vpd"',
    'ListItemButton',
    'MenuItem',
    'CardActionArea',
    'ButtonBase',
    'Slider',
    'Rating',
    'Autocomplete options={[]}',
    'InputBase',
    'NativeSelect',
    'Tab',
    'Box onKeyDown={onKey}',
    'Box tabIndex={0}',
    'Box tabIndex="0"',
    'Box role="button"',
    "Box role={'link'}",
  ])('reports <%s /> as interactive', (element) => {
    const code = `export function X() {
  return <DataTable getRowHref={() => '/a'} mobileCardRenderer={(r) => <Box><${element} /></Box>} />;
}`;
    expect(findLinkedCardControls(code).map((f) => f.element)).toEqual([element.split(' ')[0]]);
  });

  it('does not count a tabIndex of -1 or a plain role as interactive', () => {
    const code = `export function X() {
  return <DataTable getRowHref={() => '/a'} mobileCardRenderer={(r) => <Box tabIndex={-1} role="img"><Tooltip title="t"><span /></Tooltip></Box>} />;
}`;
    expect(findLinkedCardControls(code)).toEqual([]);
  });

  it('follows a function passed by reference as an attribute value inside the renderer', () => {
    const code = `export function X() {
  const renderTaskActions = (row: Task) => <IconButton aria-label="start" onClick={() => start(row)} />;
  return <DataTable getRowHref={() => '/a'} mobileCardRenderer={(row) => <MobileCard title={row.name} trailing={renderTaskActions} />} />;
}`;
    expect(findLinkedCardControls(code).map((f) => `${f.line}:${f.element}:${f.via}`)).toEqual([
      '2:IconButton:renderTaskActions',
    ]);
  });

  it('reports a renderer it cannot resolve instead of passing it', () => {
    const code = `export function X({ renderCard }: Props) {
  const renderers = { card: (r: Row) => <Button>x</Button> };
  const aliased = renderers.card;
  return (<>
    <DataTable getRowHref={() => '/a'} mobileCardRenderer={renderers.card} />
    <DataTable getRowHref={() => '/b'} mobileCardRenderer={renderCard} />
    <DataTable getRowHref={() => '/c'} mobileCardRenderer={aliased} />
    <DataTable getRowHref={() => '/d'} mobileCardRenderer={makeRenderer('x')} />
  </>);
}`;
    expect(findLinkedCardControls(code).map((f) => `${f.line}:${f.kind}:${f.element}`)).toEqual([
      '5:unresolved-renderer:renderers.card',
      '6:unresolved-renderer:renderCard',
      '7:unresolved-renderer:aliased',
      "8:unresolved-renderer:makeRenderer('x')",
    ]);
    expect(analyzeLinkedCardTables(code)).toMatchObject({ judged: 0, unresolved: 4 });
  });

  it('judges a renderer wrapped in useCallback by its function', () => {
    const code = `export function X() {
  const renderCard = useCallback((r: Row) => <span>{r.name}<Button>x</Button></span>, []);
  return <DataTable getRowHref={() => '/a'} mobileCardRenderer={renderCard} />;
}`;
    expect(findLinkedCardControls(code).map((f) => `${f.line}:${f.element}`)).toEqual(['2:Button']);
    expect(analyzeLinkedCardTables(code)).toMatchObject({ judged: 1, unresolved: 0 });
  });
});
