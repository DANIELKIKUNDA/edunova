"""Business values live in the domain: who may act, thresholds, weights and formulas.

The first ratchet (test_domain_rules) follows `raise`. This one follows the decisions that
refuse nothing but still decide: role and state sets and comparisons, numbers that are compared or computed
with, and numeric constants, in the application and API layers. Counts may only go down.

    python tests/test_business_values.py [modules...]   lists the locations
"""
import ast
import collections
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'tests' / 'business_values_baseline.json'
EXCEPTIONS = ROOT / 'tests' / 'business_values_exceptions.json'
NEUTRAL = {0, 1}


def _layer(relative):
    """`relative` starts with the module name; the module `applications` is not a layer."""
    inner = relative.split('/')[1:]
    if not inner:
        return False
    return inner[0].split('.')[0] in ('application', 'api') or inner[-1] in ('router.py', 'api.py')


def _number(node):
    return isinstance(node, ast.Constant) and type(node.value) in (int, float) and node.value not in NEUTRAL


def _policy_member(node):
    return isinstance(node, ast.Attribute) and any(w in ast.unparse(node.value) for w in ('Role', 'State', 'Status'))


def _decides(node):
    if isinstance(node, (ast.Set, ast.Tuple, ast.List)):
        return bool(node.elts) and all(_policy_member(e) for e in node.elts)
    if isinstance(node, ast.Compare):
        sides = (node.left, *node.comparators)
        if any(_number(c) or _policy_member(c) for c in sides):
            return True
        subject = ast.unparse(node.left)
        return any(w in subject for w in ('role', 'state', 'status', 'kind')) and any(
            isinstance(c, ast.Constant) and isinstance(c.value, str) and c.value for c in node.comparators)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod)):
        return _number(node.left) or _number(node.right)
    if isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) and t.id.isupper() for t in node.targets):
        return _number(node.value)
    return False


def decisions():
    """(module, 'file:line', 'module/file::source') for each value decided outside the domain."""
    allowed = json.loads(EXCEPTIONS.read_text()) if EXCEPTIONS.exists() else {}
    for path in sorted((ROOT / 'app' / 'modules').rglob('*.py')):
        relative = path.relative_to(ROOT / 'app' / 'modules').as_posix()
        if not _layer(relative):
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if _decides(node):
                key = f'{relative}::{ast.unparse(node)}'
                if key not in allowed:
                    yield relative.split('/')[0], f'{relative}:{node.lineno}', key


def counts():
    return dict(collections.Counter(module for module, _, _ in decisions()))


def test_business_values_only_move_into_the_domain():
    baseline = json.loads(BASELINE.read_text())
    grown = {m: (baseline.get(m, 0), n) for m, n in counts().items() if n > baseline.get(m, 0)}
    assert not grown, f'Put these values in the domain, or justify them in {EXCEPTIONS.name}: {grown}'


if __name__ == '__main__':
    for module, where, key in decisions():
        if not sys.argv[1:] or module in sys.argv[1:]:
            print(where, '|', key.split('::', 1)[1][:110])
