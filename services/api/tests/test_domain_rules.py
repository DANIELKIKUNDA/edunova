"""Ratchet: business rules belong to the domain, not to the application layer.

A rule is a `raise ValueError/RuntimeError` in `application/`. Lookups and
unavailable collaborators (`*_not_found`, `*_unavailable`) are orchestration.
Anything else that legitimately stays needs a written reason in
`domain_rules_exceptions.json`. The baseline may only shrink.

The same ratchet watches `infrastructure/`: a repository may run a rule inside
its transaction, but the decision itself must be a domain method or policy.
There, optimistic-lock, lookup, availability and configuration errors are
persistence concerns.

Run `python tests/test_domain_rules.py [--infrastructure] [module ...]` to list
what is left, with locations.
"""
import ast
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULES = HERE.parent / "app" / "modules"
ORCHESTRATION = re.compile(r"(_not_found|_unavailable)$")
PERSISTENCE = re.compile(r"(_not_found|_unavailable|_not_configured|_concurrent_(modification|conflict|change))$")


def _exceptions():
    path = HERE / "domain_rules_exceptions.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _raised_rules(files, errors, technical, prefix):
    allowed = _exceptions()
    found = []
    for path in sorted(files):
        module = path.relative_to(MODULES).parts[0]
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)
                    and getattr(node.exc.func, "id", "") in errors):
                continue
            argument = node.exc.args[0] if node.exc.args else None
            code = str(argument.value) if isinstance(argument, ast.Constant) else "<dynamic>"
            if technical.search(code) or f"{prefix}{module}:{code}" in allowed:
                continue
            found.append((module, f"{path.relative_to(MODULES)}:{node.lineno}", code))
    return found


def rules_in_application():
    return _raised_rules(MODULES.glob("*/application/**/*.py"),
                         ("ValueError", "RuntimeError"), ORCHESTRATION, "")


def rules_in_infrastructure():
    files = [*MODULES.glob("*/infrastructure/**/*.py"), *MODULES.glob("*/infrastructure.py")]
    return _raised_rules(files, ("ValueError", "RuntimeError", "PermissionError", "LookupError"),
                         PERSISTENCE, "infrastructure:")


def _check_ratchet(rules, baseline_name):
    baseline = json.loads((HERE / baseline_name).read_text(encoding="utf-8"))
    counts = Counter(module for module, _, _ in rules)
    worse = {m: (n, baseline.get(m, 0)) for m, n in counts.items() if n > baseline.get(m, 0)}
    assert not worse, f"rules added outside the domain (now, allowed): {worse}"
    stale = {m: (counts.get(m, 0), n) for m, n in baseline.items() if counts.get(m, 0) < n}
    assert not stale, f"lower {baseline_name} (now, listed): {stale}"


def test_business_rules_in_application_only_decrease():
    _check_ratchet(rules_in_application(), "domain_rules_baseline.json")


def test_business_rules_in_infrastructure_only_decrease():
    _check_ratchet(rules_in_infrastructure(), "infrastructure_rules_baseline.json")


def test_every_exception_states_its_reason():
    assert all(len(reason.strip()) >= 20 for reason in _exceptions().values())


if __name__ == "__main__":
    import sys

    wanted = [a for a in sys.argv[1:] if a != "--infrastructure"]
    scan = rules_in_infrastructure if "--infrastructure" in sys.argv else rules_in_application
    for module, where, code in scan():
        if not wanted or module in wanted:
            print(where, code)
