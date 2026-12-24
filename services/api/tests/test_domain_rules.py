"""Ratchet: business rules belong to the domain, not to the application layer.

A rule is a `raise ValueError/RuntimeError` in `application/`. Lookups and
unavailable collaborators (`*_not_found`, `*_unavailable`) are orchestration.
Anything else that legitimately stays needs a written reason in
`domain_rules_exceptions.json`. The baseline may only shrink.

Run `python tests/test_domain_rules.py` to list what is left, with locations.
"""
import ast
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULES = HERE.parent / "app" / "modules"
ORCHESTRATION = re.compile(r"(_not_found|_unavailable)$")


def _exceptions():
    path = HERE / "domain_rules_exceptions.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def rules_in_application():
    allowed = _exceptions()
    found = []
    for path in sorted(MODULES.glob("*/application/**/*.py")):
        module = path.relative_to(MODULES).parts[0]
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)
                    and getattr(node.exc.func, "id", "") in ("ValueError", "RuntimeError")):
                continue
            argument = node.exc.args[0] if node.exc.args else None
            code = str(argument.value) if isinstance(argument, ast.Constant) else "<dynamic>"
            if ORCHESTRATION.search(code) or f"{module}:{code}" in allowed:
                continue
            found.append((module, f"{path.relative_to(MODULES)}:{node.lineno}", code))
    return found


def test_business_rules_in_application_only_decrease():
    baseline = json.loads((HERE / "domain_rules_baseline.json").read_text(encoding="utf-8"))
    counts = Counter(module for module, _, _ in rules_in_application())
    worse = {m: (n, baseline.get(m, 0)) for m, n in counts.items() if n > baseline.get(m, 0)}
    assert not worse, f"rules added to application layers (now, allowed): {worse}"
    stale = {m: (counts.get(m, 0), n) for m, n in baseline.items() if counts.get(m, 0) < n}
    assert not stale, f"lower domain_rules_baseline.json (now, listed): {stale}"


def test_every_exception_states_its_reason():
    assert all(len(reason.strip()) >= 20 for reason in _exceptions().values())


if __name__ == "__main__":
    import sys

    for module, where, code in rules_in_application():
        if len(sys.argv) == 1 or module in sys.argv[1:]:
            print(where, code)
