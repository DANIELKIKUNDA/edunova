"""CQRS guard: a queries module never writes and never depends on commands."""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app" / "modules"
WRITES = ("save", "write", "complete_", "claim", "add_", "delete", "remove", "update", "create", "next_", "resequence")


def test_query_modules_do_not_write():
    modules = sorted(APP.glob("*/application/*queries.py"))
    assert modules
    found = []
    for path in modules:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr.startswith(WRITES):
                found.append(f"{path.relative_to(APP)}:{node.lineno} {node.func.attr}")
            if isinstance(node, ast.ImportFrom) and (node.module or "").endswith(".commands"):
                found.append(f"{path.relative_to(APP)}:{node.lineno} imports {node.module}")
    assert not found, found


def test_application_layers_no_longer_hold_mixed_services():
    """A module exposes queries and commands, never a catch-all `*service.py`
    whose class both reads and writes."""
    allowed = set()
    found = {
        str(path.relative_to(APP))
        for path in APP.rglob("application/*service.py")
    }
    assert found <= allowed, sorted(found - allowed)


def test_read_and_write_sides_share_their_in_memory_store():
    from split_services import pilot_readiness_service

    service = pilot_readiness_service()
    assert service._commands._invites is service._queries._invites
    assert service._commands._events is service._queries._events
