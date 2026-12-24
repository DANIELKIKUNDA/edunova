"""Guard rails of the modular monolith (hexagonal + DDD).

Violations that already existed are listed in architecture_baseline.json.
A new violation fails the build; a fixed one must be removed from the baseline,
so the list can only shrink. Contexts talk to each other through `application`.
"""
import ast
import json
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
BASELINE = Path(__file__).with_name("architecture_baseline.json")
TECHNICAL = {"fastapi", "starlette", "sqlalchemy", "sqlite3", "psycopg", "httpx", "requests", "redis", "boto3"}
DATABASE = {"sqlalchemy", "sqlite3", "psycopg"}
# Authentication dependency every HTTP router is expected to use.
ALLOWED = {"app.modules.identity.api.router.current_auth"}


def _imports(tree, package):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                base = package[: len(package) - node.level + 1]
                module = ".".join(base + ([module] if module else []))
            yield from (f"{module}.{alias.name}" for alias in node.names)


def _broken_rule(context, layer, name):
    parts = name.split(".")
    other = target = None
    if "modules" in parts and len(parts) > parts.index("modules") + 2:
        other, target = parts[parts.index("modules") + 1 :][:2]
    shared_infra = name.startswith("app.shared.infrastructure")
    if layer == "domain" and (
        parts[0] in TECHNICAL or target in {"application", "infrastructure", "api"}
        or shared_infra or name.startswith("app.shared.application")
    ):
        return "domain_depends_outward"
    if layer == "application" and (parts[0] in TECHNICAL or target in {"infrastructure", "api"} or shared_infra):
        return "application_depends_on_adapter"
    if layer == "api" and (parts[0] in DATABASE or target == "infrastructure" or shared_infra):
        return "interface_reaches_database"
    if other and other != context and target in {"domain", "infrastructure", "api"} and name not in ALLOWED:
        return "context_reaches_inside_another"
    return None


def find_violations():
    found = set()
    for path in sorted((APP / "modules").rglob("*.py")):
        relative = path.relative_to(APP).parts
        if len(relative) < 3:
            continue
        context, layer = relative[1], relative[2].removesuffix(".py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for name in _imports(tree, ["app", *relative[:-1]]):
            rule = _broken_rule(context, layer, name)
            if rule:
                found.add(f"{rule} | {'/'.join(relative[1:])} | {name}")
    return found


def test_no_new_architecture_violation():
    new = sorted(find_violations() - set(json.loads(BASELINE.read_text(encoding="utf-8"))))
    assert not new, "New architecture violations:\n" + "\n".join(new)


def test_baseline_only_lists_existing_violations():
    fixed = sorted(set(json.loads(BASELINE.read_text(encoding="utf-8"))) - find_violations())
    assert not fixed, "Fixed violations to remove from the baseline:\n" + "\n".join(fixed)


def test_rules_detect_the_forbidden_dependencies():
    assert _broken_rule("commerce", "api", "sqlalchemy.select") == "interface_reaches_database"
    assert _broken_rule("commerce", "domain", "fastapi.APIRouter") == "domain_depends_outward"
    assert _broken_rule("commerce", "application", "sqlalchemy.orm.Mapped") == "application_depends_on_adapter"
    assert _broken_rule("jury", "application", "app.modules.campus.domain.model.CampusRole") == "context_reaches_inside_another"
    assert _broken_rule("jury", "application", "app.modules.campus.application.service.CampusService") is None


def test_contracts_publish_values_never_entities_or_tables():
    """A contract exposes enums, immutable values and pure functions only."""
    import dataclasses
    import enum
    import importlib
    import inspect

    wrong = []
    published = [*(APP / "modules").glob("*/application/contracts.py"), *(APP / "modules").glob("*/application/read_models.py")]
    for path in sorted(published):
        module = f"app.modules.{path.parts[-3]}.application.{path.stem}"
        for name, value in vars(importlib.import_module(module)).items():
            if name.startswith("_") or not getattr(value, "__module__", "").startswith("app."):
                continue
            immutable = dataclasses.is_dataclass(value) and value.__dataclass_params__.frozen
            enumeration = isinstance(value, type) and issubclass(value, enum.Enum)
            if not (immutable or enumeration or inspect.isfunction(value)):
                wrong.append(f"{module}.{name}")
    assert not wrong, wrong


def test_interfaces_never_reach_a_repository_directly():
    """Routers and workers go through queries and commands, which carry the
    authorization; `runtime.<something>_repo` in an interface bypasses it."""
    import re

    modules = Path(__file__).resolve().parents[1] / "app" / "modules"
    interfaces = [*modules.glob("*/api/**/*.py"), *modules.glob("*/worker.py")]
    assert interfaces
    found = [
        f"{path.relative_to(modules)}:{number} {match.group(0)}"
        for path in interfaces
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        for match in re.finditer(r"runtime\.\w*(?:repo|repository)\b", line)
    ]
    assert not found, found
