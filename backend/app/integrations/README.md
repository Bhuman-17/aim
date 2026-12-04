# app/integrations/

Outside services that are not the model. `web_search.py`: Tavily first, Exa as fallback (direct APIs, https results only, rate-limited by `OPEN_WEB_SEARCHES_PER_MINUTE` / `PROVIDER_REQUESTS_PER_MINUTE`); `NoWebSearch` when no key is set. Keys go in headers and never in logs. Tested in `tests/unit/integrations/`.

`mailer.py`: the `Mailer` protocol and `SmtpMailer` (SMTP_HOST / SMTP_PORT / SMTP_USERNAME / SMTP_PASSWORD; STARTTLS, or TLS on port 465; 10 s timeout); team invites. Tests use a fake mailer; nothing is sent in default tests.
