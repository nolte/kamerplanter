"""Find callers that store a whole model through a repository whose writes name their fields (#3440, #3444)."""

from __future__ import annotations

import ast

#: The writes every repository class inherits from ``BaseArangoRepository``.
_INHERITED = {"update", "update_fields", "_update_doc", "_update_doc_fields"}


def whole_model_writes(source: str, repository: str) -> list[int]:
    """The lines that call an inherited write on a parameter or attribute annotated with ``repository``."""
    tree = ast.parse(source)
    names = {
        arg.arg
        for arg in ast.walk(tree)
        if isinstance(arg, ast.arg)
        and arg.annotation
        and any(isinstance(part, ast.Name) and part.id == repository for part in ast.walk(arg.annotation))
    }
    # ``self._repo = run_repo``, per class: another class of the module may use the same attribute for something else.
    lines: list[int] = []
    for scope in (node for node in tree.body if isinstance(node, ast.ClassDef | ast.FunctionDef)):
        held = set(names)
        for node in ast.walk(scope):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name) and node.value.id in names:
                held |= {ast.unparse(target) for target in node.targets}
        lines += [
            node.lineno
            for node in ast.walk(scope)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in _INHERITED
            and ast.unparse(node.func.value) in held
        ]
    return lines
