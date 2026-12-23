"""Every `self.dependency.method(...)` must exist on what the runtime injects."""
import ast
import inspect
import textwrap

from app.runtime import runtime


def test_injected_dependencies_offer_what_is_called():
    seen, missing = set(), set()

    def walk(obj):
        cls = type(obj)
        if id(obj) in seen or not cls.__module__.startswith("app."):
            return
        seen.add(id(obj))
        dependencies = getattr(obj, "__dict__", {})
        for value in dependencies.values():
            walk(value)
        for klass in cls.__mro__:
            if not klass.__module__.startswith("app."):
                continue
            try:
                tree = ast.parse(textwrap.dedent(inspect.getsource(klass)))
            except (OSError, TypeError, SyntaxError):
                continue
            source = ast.unparse(tree)
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                    continue
                target = node.func.value
                if not (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                        and target.value.id == "self"):
                    continue
                dependency, method = dependencies.get(target.attr), node.func.attr
                # A quoted name means the code checks with hasattr first.
                if dependency is not None and not hasattr(dependency, method) and f"'{method}'" not in source:
                    missing.add(f"{klass.__name__}.{target.attr}.{method} ({type(dependency).__name__})")

    for value in vars(runtime).values():
        walk(value)
    assert not missing, sorted(missing)
