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
 * {@link INTERACTIVE_ELEMENTS}, or any element with an `onClick`, `to` or `href` attribute (a chip
 * rendered as a router link is as much a nested link as an `<a>`).
 *
 * **One level deep.** The scan follows one level of indirection to a function declared in the same
 * file, resolved in the scope of the call (enclosing component first, then the file): a call such as
 * `trailing={renderTaskActions(row)}`, a local component used as `<TaskCardActions row={row} />`, and
 * a renderer passed by name (`mobileCardRenderer={renderCard}`, which counts as the renderer itself,
 * so its own calls are followed one level further). Imported components and members are not
 * resolved; the runtime check in `LinkedCard` (`DataTableRowLink.tsx`) reports those when the card
 * mounts in development and in tests.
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
  'ToggleButton',
  'LoadingButton',
  'Link',
  'a',
  'button',
  'input',
  'select',
  'textarea',
]);

/** Attributes that make any element interactive. */
const INTERACTIVE_ATTRIBUTES: ReadonlySet<string> = new Set(['onClick', 'to', 'href']);

export interface LinkedCardControl {
  /** 1-based line of the interactive element. */
  line: number;
  /** Its tag name as written. */
  element: string;
  /** 1-based line of the `DataTable` whose linked card holds it. */
  tableLine: number;
  /** The same-file function the scan followed to reach it, if any. */
  via: string | null;
}

function lineOf(node: ts.Node, source: ts.SourceFile): number {
  return source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1;
}

function jsxAttribute(attributes: ts.JsxAttributes, name: string, source: ts.SourceFile): ts.JsxAttribute | undefined {
  return attributes.properties.find(
    (a): a is ts.JsxAttribute => ts.isJsxAttribute(a) && a.name.getText(source) === name,
  );
}

function isInteractive(tagName: string, attributes: ts.JsxAttributes, source: ts.SourceFile): boolean {
  if (INTERACTIVE_ELEMENTS.has(tagName)) return true;
  return attributes.properties.some(
    (a) => ts.isJsxAttribute(a) && INTERACTIVE_ATTRIBUTES.has(a.name.getText(source)),
  );
}

/** Every interactive JSX element below `root`, with the plain-identifier calls and local tags it makes. */
function scan(root: ts.Node, source: ts.SourceFile) {
  const controls: { node: ts.Node; element: string }[] = [];
  const delegates: { name: string; at: ts.Node }[] = [];
  const visit = (node: ts.Node) => {
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      const element = node.tagName.getText(source);
      if (isInteractive(element, node.attributes, source)) controls.push({ node, element });
      // A component of this file used as a tag is a function call one level down.
      if (/^[A-Z]/.test(element) && ts.isIdentifier(node.tagName)) delegates.push({ name: element, at: node });
    }
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression)) {
      delegates.push({ name: node.expression.text, at: node });
    }
    ts.forEachChild(node, visit);
  };
  visit(root);
  return { controls, delegates };
}

/** Interactive elements inside the linked mobile card of every `DataTable` with `getRowHref` in `code`. */
export function findLinkedCardControls(code: string, fileName = 'x.tsx'): LinkedCardControl[] {
  const source = ts.createSourceFile(fileName, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const findings: LinkedCardControl[] = [];

  const checkTable = (tag: ts.JsxOpeningElement | ts.JsxSelfClosingElement) => {
    if (!jsxAttribute(tag.attributes, 'getRowHref', source)) return;
    const renderer = jsxAttribute(tag.attributes, 'mobileCardRenderer', source);
    const initializer = renderer?.initializer;
    if (!initializer || !ts.isJsxExpression(initializer) || !initializer.expression) return;
    const tableLine = lineOf(tag, source);

    // A renderer passed by name is the renderer itself; its calls are the one level below.
    let rendererRoot: ts.Node = initializer.expression;
    if (ts.isIdentifier(initializer.expression)) {
      const declaration = resolveDeclaration(initializer.expression.text, initializer.expression);
      if (!declaration) return;
      rendererRoot = declaration;
    }

    const own = scan(rendererRoot, source);
    for (const { node, element } of own.controls) {
      findings.push({ line: lineOf(node, source), element, tableLine, via: null });
    }
    const followed = new Set<ts.Node>();
    for (const { name, at } of own.delegates) {
      const declaration = resolveDeclaration(name, at);
      if (!declaration || followed.has(declaration) || declaration === rendererRoot) continue;
      followed.add(declaration);
      for (const { node, element } of scan(declaration, source).controls) {
        findings.push({ line: lineOf(node, source), element, tableLine, via: name });
      }
    }
  };

  const visit = (node: ts.Node) => {
    if ((ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) && node.tagName.getText(source) === 'DataTable') {
      checkTable(node);
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return findings;
}

/** How many `DataTable`s with both `getRowHref` and `mobileCardRenderer` `code` holds — the coverage measure. */
export function countLinkedCardTables(code: string): number {
  const source = ts.createSourceFile('x.tsx', code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  let count = 0;
  const visit = (node: ts.Node) => {
    if ((ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) && node.tagName.getText(source) === 'DataTable') {
      const names = node.attributes.properties.filter(ts.isJsxAttribute).map((a) => a.name.getText(source));
      if (names.includes('getRowHref') && names.includes('mobileCardRenderer')) count += 1;
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return count;
}

function rel(path: string): string {
  return path.replace(/^\/src\//, '');
}

/**
 * `file::Element` pairs that still sit inside a linked card, with a reason each. These are not row
 * actions but links to *another* page shown as part of the card's content; moving them out of the
 * card changes what the card shows and what row-scoped readers find in it, so each waits for its own
 * decision (#3276). Shrink-only: an entry that no longer matches a finding fails the test.
 */
const ALLOWLIST: Readonly<Record<string, string>> = {
  'pages/giessprotokoll/WateringLogListPage.tsx::Chip':
    'the plant link chips (`plant-link-<key>`) are the card content of the plants column; the E2E reader ' +
    'tests/e2e/pages/watering_log_list_page.py finds them inside the row, and WateringLogListPageMobile.test ' +
    'pins them inside the card',
  'pages/stammdaten/BotanicalFamilyListPage.tsx::Link':
    'the species-count field value is a deep link into the filtered species list (`card-field-speciesCount`); ' +
    'moving it out of the card turns a field into an action and needs its own design decision',
};

const production = Object.entries(SOURCES).filter(([path]) => isProductionSource(path));

describe('a linked mobile card holds no controls (#3276)', () => {
  const findings = production.flatMap(([path, code]) =>
    findLinkedCardControls(code, path).map((f) => ({ ...f, file: rel(path) })),
  );

  it('no DataTable with getRowHref renders a control inside its mobileCardRenderer', () => {
    const unexpected = findings
      .filter((f) => !(`${f.file}::${f.element}` in ALLOWLIST))
      .map(
        (f) =>
          `${f.file}:${f.line} <${f.element}>${f.via ? ` (via ${f.via})` : ''} sits inside the linked card of ` +
          `the DataTable at line ${f.tableLine} — move it to mobileCardActions`,
      );
    expect(unexpected).toEqual([]);
  });

  it('the allowlist only lists pairs that still occur (shrink-only)', () => {
    const present = new Set(findings.map((f) => `${f.file}::${f.element}`));
    expect(Object.keys(ALLOWLIST).filter((entry) => !present.has(entry))).toEqual([]);
  });

  it('scans a realistic share of the source tree and sees the linked-card tables it judges', () => {
    // A glob or parser failure that finds nothing would pass the rule above vacuously.
    expect(production.length).toBeGreaterThan(500);
    const tables = production.reduce((sum, [, code]) => sum + countLinkedCardTables(code), 0);
    expect(tables).toBeGreaterThan(20);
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
});
