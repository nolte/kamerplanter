/**
 * Same-file name resolution for the AST-based guards in this directory.
 *
 * A guard that follows "one level of a function declared in the same file" (a click handler that
 * delegates to `handleOpen`, a card renderer that calls `renderTaskActions(row)`) needs to find the
 * declaration a name binds where it is used — the enclosing component first, then outward to the
 * file — so two components of one file with an equally named helper are judged by their own one.
 *
 * This is a syntactic scan, not the type checker: destructured bindings (`const { t } = …`),
 * imports and members are not resolved.
 */
import ts from 'typescript';

/** The function-valued declaration `name` binds in the statement list `statements`, if any. */
export function declarationIn(statements: ts.NodeArray<ts.Statement>, name: string): ts.Node | undefined {
  for (const statement of statements) {
    if (ts.isFunctionDeclaration(statement) && statement.name?.text === name) return statement;
    if (ts.isVariableStatement(statement)) {
      for (const declaration of statement.declarationList.declarations) {
        if (ts.isIdentifier(declaration.name) && declaration.name.text === name && declaration.initializer) {
          return declaration.initializer;
        }
      }
    }
  }
  return undefined;
}

/**
 * The declaration `name` resolves to as seen from `from`: the innermost enclosing block (the
 * component's body first), then outward to the file. A parameter of that name shadows anything
 * outside it and is unknown here.
 */
export function resolveDeclaration(name: string, from: ts.Node): ts.Node | undefined {
  for (let node: ts.Node | undefined = from.parent; node; node = node.parent) {
    if (ts.isFunctionLike(node) && node.parameters.some((p) => ts.isIdentifier(p.name) && p.name.text === name)) {
      return undefined;
    }
    if (ts.isBlock(node) || ts.isSourceFile(node) || ts.isModuleBlock(node)) {
      const found = declarationIn(node.statements, name);
      if (found) return found;
    }
  }
  return undefined;
}
