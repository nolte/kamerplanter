import { describe, expect, it } from 'vitest';
import ts from 'typescript';

/**
 * #3496 — a bare 409 does not say that somebody else was faster.
 *
 * The backend also answers a stored record that no longer fits its model with a 409
 * (`STORED_DOCUMENT_INVALID`). A caller that reads the status alone told the user "quota used up",
 * "already done" or "somebody changed it, reload" for a record only the operator can repair.
 *
 * **The rule.** Outside `src/api/errors.ts` nobody compares a status with 409 on its own: ask
 * `isStateConflict(error)`, or compare the `errorCode` in the same condition.
 */
const SOURCES = import.meta.glob(['/src/**/*.ts', '/src/**/*.tsx'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

const EQUALITY = new Set([
  ts.SyntaxKind.EqualsEqualsToken,
  ts.SyntaxKind.EqualsEqualsEqualsToken,
  ts.SyntaxKind.ExclamationEqualsToken,
  ts.SyntaxKind.ExclamationEqualsEqualsToken,
]);

function isConjunction(node: ts.Node): node is ts.BinaryExpression {
  return ts.isBinaryExpression(node) && node.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken;
}

/** The comparisons with 409 whose condition names no error code. */
function bareConflictChecks(path: string, text: string): string[] {
  const source = ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const found: string[] = [];
  const visit = (node: ts.Node): void => {
    const is409 = (operand: ts.Node) => ts.isNumericLiteral(operand) && operand.text === '409';
    const compared =
      ts.isBinaryExpression(node) && EQUALITY.has(node.operatorToken.kind) && (is409(node.left) || is409(node.right));
    if (compared || (ts.isCaseClause(node) && is409(node.expression))) {
      let condition: ts.Node = node;
      while (isConjunction(condition.parent) || ts.isParenthesizedExpression(condition.parent)) condition = condition.parent;
      if (!/\b(errorCode|code)\b/.test(condition.getText(source))) {
        found.push(`${path}:${source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1}`);
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return found;
}

describe('a 409 is told by its error code', () => {
  it('holds for every source file', () => {
    const files = Object.entries(SOURCES).filter(
      ([path]) => !/\.(test|spec)\.tsx?$/.test(path) && !path.startsWith('/src/test/') && path !== '/src/api/errors.ts',
    );
    expect(files.length).toBeGreaterThan(500);
    expect(files.flatMap(([path, text]) => bareConflictChecks(path, text))).toEqual([]);
  });

  it.each([
    ['if (isApiError(e) && e.statusCode === 409) x();', 1],
    ['if (e.errorCode === "A" || e.statusCode === 409) x();', 1],
    ['if (!isApiError(e) || (e.statusCode !== 409 && e.statusCode !== 404)) x();', 1],
    ['switch (e.statusCode) { case 409: x(); }', 1],
    ['if (e.statusCode === 409 && e.errorCode === "A") x();', 0],
    ['if (isStateConflict(e)) x();', 0],
  ])('reads %s', (code, count) => {
    expect(bareConflictChecks('/src/x.ts', code)).toHaveLength(count);
  });
});
