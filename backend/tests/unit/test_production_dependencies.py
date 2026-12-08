"""
test_production_dependencies.py — Everything app/ imports is installed in production.

The Docker image runs `uv sync --frozen --no-dev`: only [project].dependencies and what they pull in,
never the dev group. Tests always run WITH the dev group, so a library that only arrives through a
dev tool (redis via fakeredis, boto3 via moto) passed every test and then crashed the image at
startup. This test walks every import in app/ and checks its distribution is reachable from the
main dependencies in uv.lock (extras included, dev group excluded).

Called by: pytest (unit; no network, no database)
Calls:     ast, tomllib, importlib.metadata
Tested in: this file
"""

import ast
import sys
import tomllib
from importlib.metadata import packages_distributions
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]


def _normalise(name: str) -> str:
    return name.lower().replace("_", "-").replace(".", "-")


def _production_closure() -> set[str]:
    """Names of every package `uv sync --no-dev` installs, from uv.lock."""
    lock = tomllib.loads((BACKEND / "uv.lock").read_text(encoding="utf-8"))
    packages = {_normalise(p["name"]): p for p in lock["package"]}
    root = next(p for p in lock["package"] if p.get("source", {}).get("virtual") == ".")
    todo = list(root.get("dependencies", []))  # dev-dependencies deliberately left out
    seen: set[str] = set()
    while todo:
        dep = todo.pop()
        name = _normalise(dep["name"])
        package = packages.get(name, {})
        if name not in seen:
            seen.add(name)
            todo.extend(package.get("dependencies", []))
        for extra in dep.get("extra", []):
            todo.extend(package.get("optional-dependencies", {}).get(extra, []))
    return seen


def _top_level_imports() -> dict[str, str]:
    """Third-party top-level module -> the first app/ file that imports it."""
    found: dict[str, str] = {}
    for path in sorted((BACKEND / "app").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                if top != "app" and top not in sys.stdlib_module_names and top != "__future__":
                    found.setdefault(top, str(path.relative_to(BACKEND)))
    return found


def test_every_library_app_imports_is_a_production_dependency():
    closure = _production_closure()
    distributions = packages_distributions()
    missing = []
    for module, where in sorted(_top_level_imports().items()):
        dists = {_normalise(d) for d in distributions.get(module, [module])}
        if not dists & closure:
            missing.append(f"{module} (imported in {where}; distribution {sorted(dists)})")
    assert not missing, (
        "Not installed by `uv sync --no-dev` (add to [project].dependencies, then `uv lock`): "
        + "; ".join(missing)
    )


def test_the_check_would_have_caught_redis_and_boto3_as_dev_only():
    closure = _production_closure()
    assert {"redis", "boto3", "fastapi", "uvicorn"} <= closure
    assert "pytest" not in closure and "moto" not in closure and "fakeredis" not in closure
