# app/integrations/

Outside services that are not the model. `web_search.py`: Tavily first, Exa as fallback (direct APIs, https results only, rate-limited by `OPEN_WEB_SEARCHES_PER_MINUTE` / `PROVIDER_REQUESTS_PER_MINUTE`); `NoWebSearch` when no key is set. Keys go in headers and never in logs. Tested in `tests/unit/integrations/`.

`mailer.py`: the `Mailer` protocol, `SmtpMailer` (SMTP_HOST / SMTP_PORT / SMTP_USERNAME / SMTP_PASSWORD; STARTTLS, or TLS on port 465; 10 s timeout) and `HttpsMailer` (EMAIL_PROVIDER = resend | postmark | brevo with EMAIL_API_KEY: one HTTPS POST, for hosts that block SMTP). `build_mailer(settings)` picks one; team invites. When sending fails the invite keeps its copy-link. Tests use fakes (fake SMTP classes, an `httpx.MockTransport`); nothing is sent in default tests.

`redis_store.py`: the optional shared Redis (REDIS_URL, Upstash-compatible `rediss://`; REDIS_ENABLED=false turns it off; keys start with REDIS_KEY_PREFIX). `get_redis_store()` is None without it, and every caller keeps its in-memory behaviour. `RedisStore.run(action, fallback)` answers from the fallback when Redis is down (one warning, then Redis is skipped for 30 s), so a Redis outage never reaches the user.

`shared_limits.py`: `RedisDailyBudget` (the daily AI limits per user and overall, counted in Redis so they survive restarts; same messages as `core/usage_limit.DailyBudget`, which answers when Redis can't) and `SharedRateLimiter` (per-minute web-search limits per clock minute). `search_cache.py`: Tavily / Exa results kept 24 h in Redis (key = hash of the question); without Redis, in this process's memory (`MemorySearchCache`).

`link_check.py`: `LinkChecker.alive(urls)`: HEAD (then a headers-only GET) every search link of a plan in parallel, one 4 s deadline for the whole check, cached; dead or refusing pages are never shown, except known official sites that block bots (IRCTC, BLS, VFS, gov.in...) on 403/429. Off in tests (`tests/conftest.py`).

`elevenlabs.py`: the only ElevenLabs client (key stays on the server): single-use Scribe tokens, a signed agent URL (only with ELEVENLABS_AGENT_ID), text-to-speech audio.

`object_storage.py`: the optional private R2 bucket (R2_ENDPOINT_URL, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET_NAME; all four or none; R2_ENABLED=false turns it off). Uploaded PDFs are kept at `users/<user id>/documents/<document id>.pdf`; `signed_url` makes a 5-minute link; `delete_prefix` removes one user's folder ("delete my account"). Every failure is a `StorageError` with the S3 error code only.

Tests never reach Redis or R2: `tests/conftest.py` forces REDIS_ENABLED and R2_ENABLED to false, and the tests use fakeredis and moto.

`images.py`: one picture per plan card, plus itinerary day photos. Unsplash (`UNSPLASH_ACCESS_KEY`, safe search on, hotlinked, "Photo by … on Unsplash" credit + UTM links, cached per query in the process and in the database (`photo_cache`, hashed keys), at most `UNSPLASH_REQUESTS_PER_HOUR` calls an hour) or, without a key or on any error, the playbook's illustration from `frontend/public/illustrations/<playbook>.svg`. A photo also carries `fallback_url` (that illustration), which the card shows if the photo fails to load.

`places.py`: the trip extras' free services: OpenStreetMap Nominatim (place -> coordinates and country; ONE request a second from this process, a User-Agent naming AIm and SUPPORT_EMAIL, results cached 90 days), Open-Meteo (daily forecast, cached 3 h) and Frankfurter v2 (exchange rate with its date, cached 12 h). Cached in the process and in `lookup_cache` (migration 0022, hashed keys). Errors are not cached and leave that part out. TRIP_EXTRAS_ENABLED=false turns it off (forced off in tests).
