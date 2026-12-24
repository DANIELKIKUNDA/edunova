"""CQRS guard: a queries module never writes and never depends on commands."""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app" / "modules"
WRITES = ("save", "write", "complete_", "claim", "add_", "delete", "remove", "update", "create", "next_", "resequence")


def test_query_modules_do_not_write():
    modules = sorted(APP.glob("*/application/queries.py"))
    assert modules
    found = []
    for path in modules:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr.startswith(WRITES):
                found.append(f"{path.relative_to(APP)}:{node.lineno} {node.func.attr}")
            if isinstance(node, ast.ImportFrom) and (node.module or "").endswith(".commands"):
                found.append(f"{path.relative_to(APP)}:{node.lineno} imports {node.module}")
    assert not found, found
