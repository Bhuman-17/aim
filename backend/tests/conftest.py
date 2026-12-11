"""
conftest.py (tests root) — Fixtures every test gets.

Called by: pytest, for every test under tests/
Calls:     core/usage_limit.py, integrations/redis_store.py, integrations/object_storage.py
Tested in: (itself a fixture); tests/unit/integrations/test_no_real_services.py checks the guard

No real Redis (Upstash) or R2 in tests, ever: the developer's .env may hold real REDIS_URL and R2_*
values, so REDIS_ENABLED, R2_ENABLED and REMINDER_ENGINE_ENABLED are forced to "false" here, before
any settings are read (real environment variables win over the .env file). Tests that need Redis or
R2 build a fake (fakeredis, moto) and pass it in explicitly.

`fresh_cost_guard`: the daily AI budget (core/usage_limit.get_budget) is one object per process.
Each test starts with a new one, so the counts of one test never use up another test's calls
(the chat tests all use the same fake user). The cached Redis store and R2 client are reset too.
`no_link_checks`: the chat never checks links over the network in tests.
"""

import os

os.environ["REDIS_ENABLED"] = "false"
os.environ["R2_ENABLED"] = "false"
os.environ["TRIP_EXTRAS_ENABLED"] = "false"  # no Nominatim / Open-Meteo / Frankfurter calls in tests
os.environ["REMINDER_ENGINE_ENABLED"] = "false"  # no background job in tests; they call it directly

import pytest  # noqa: E402

from app.core.usage_limit import get_budget  # noqa: E402
from app.integrations.object_storage import get_object_storage  # noqa: E402
from app.integrations.redis_store import get_redis_store  # noqa: E402


@pytest.fixture(autouse=True)
def no_link_checks(monkeypatch):
    """No real HTTP from tests: the chat's dead-link check (integrations/link_check.py) is off."""
    from app.services import chat_service

    monkeypatch.setattr(chat_service, "default_links", lambda: None)


@pytest.fixture(autouse=True)
def fresh_cost_guard():
    for cached in (get_budget, get_redis_store, get_object_storage):
        cached.cache_clear()
    yield
    for cached in (get_budget, get_redis_store, get_object_storage):
        cached.cache_clear()
