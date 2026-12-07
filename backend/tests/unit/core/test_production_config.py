"""
Every setting has its NAME in the root .env.example (and the template holds no secrets).
CLAUDE.md: "Every name in .env.example must exist in Settings; keep the two in sync."
"""

from __future__ import annotations

import re

from app.core.config import PROJECT_ROOT, Settings

EXAMPLE = PROJECT_ROOT / ".env.example"
SECRETISH = re.compile(r"(KEY|SECRET|PASSWORD|DSN|TOKEN)$")


def _example() -> dict[str, str]:
    values = {}
    for line in EXAMPLE.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Z0-9_]+)=(.*)$", line)
        if match:
            values[match.group(1)] = match.group(2).strip()
    return values


def _setting_names() -> set[str]:
    names = set()
    for name, field in Settings.model_fields.items():
        alias = field.validation_alias
        choices = getattr(alias, "choices", None)
        names.add(str(choices[0]) if choices else name.upper())
    return names


def test_every_setting_is_in_env_example():
    missing = _setting_names() - set(_example())
    assert not missing, f"add these names to .env.example: {sorted(missing)}"


def test_every_backend_name_in_env_example_is_a_setting():
    frontend_or_tests = {n for n in _example() if n.startswith(("VITE_", "E2E_"))}
    unknown = set(_example()) - frontend_or_tests - _setting_names()
    assert not unknown, f"remove or add to Settings: {sorted(unknown)}"


def test_env_example_holds_no_secrets():
    filled = [n for n, v in _example().items() if SECRETISH.search(n) and v]
    assert not filled, f"secrets must stay empty in .env.example: {filled}"
