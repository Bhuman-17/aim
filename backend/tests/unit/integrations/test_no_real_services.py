"""
The test run can never reach the real Redis (Upstash) or R2, whatever the developer's .env holds
(tests/conftest.py forces REDIS_ENABLED and R2_ENABLED to false).
"""

from app.core.config import Settings, get_settings
from app.integrations.object_storage import build_object_storage, get_object_storage
from app.integrations.redis_store import build_redis_store, get_redis_store


def test_tests_use_no_real_redis_or_r2():
    settings = get_settings()
    assert settings.redis_ready is False
    assert settings.r2_ready is False
    assert get_redis_store() is None
    assert get_object_storage() is None


def test_empty_settings_mean_off_exactly_as_before():
    settings = Settings(_env_file=None, redis_enabled=True, r2_enabled=True)
    assert settings.redis_url == "" and settings.r2_endpoint_url == ""
    assert build_redis_store(settings) is None
    assert build_object_storage(settings) is None


def test_the_switches_turn_configured_services_off():
    on = {
        "redis_url": "rediss://default:x@example.upstash.io:6379",
        "r2_endpoint_url": "https://account.r2.cloudflarestorage.com",
        "r2_access_key_id": "id",
        "r2_secret_access_key": "secret",
        "r2_bucket_name": "aim-uploads",
    }
    switched_on = Settings(_env_file=None, redis_enabled=True, r2_enabled=True, **on)
    assert switched_on.redis_ready and switched_on.r2_ready
    off = Settings(_env_file=None, redis_enabled=False, r2_enabled=False, **on)
    assert not off.redis_ready and not off.r2_ready
