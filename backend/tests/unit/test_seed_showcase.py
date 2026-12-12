"""
test_seed_showcase.py — The showcase seed only ever runs with APP_ENV=development.

Tests: scripts/seed_showcase.py (refusal)
"""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "seed_showcase.py"
spec = importlib.util.spec_from_file_location("seed_showcase", SCRIPT)
assert spec and spec.loader
seed_showcase = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed_showcase)


def test_only_development_is_allowed() -> None:
    assert "development databases only" in seed_showcase.refusal("production")
    assert "development databases only" in seed_showcase.refusal("test")
    assert seed_showcase.refusal("development") is None
