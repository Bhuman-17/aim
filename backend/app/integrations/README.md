# app/integrations/

Outside services that are not the model. `web_search.py`: Tavily first, Exa as fallback (direct APIs, https results only, rate-limited by `OPEN_WEB_SEARCHES_PER_MINUTE` / `PROVIDER_REQUESTS_PER_MINUTE`); `NoWebSearch` when no key is set. Keys go in headers and never in logs. Tested in `tests/unit/integrations/`.
