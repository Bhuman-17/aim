"""
conftest.py (tests root) — Fixtures every test gets.

Called by: pytest, for every test under tests/
Calls:     core/usage_limit.py
Tested in: (itself a fixture)

`fresh_cost_guard`: the daily AI budget (core/usage_limit.get_budget) is one object per process.
Each test starts with a new one, so the counts of one test never use up another test's calls
(the chat tests all use the same fake user).
"""

import pytest

from app.core.usage_limit import get_budget


@pytest.fixture(autouse=True)
def fresh_cost_guard():
    get_budget.cache_clear()
    yield
    get_budget.cache_clear()
