# app/integrations/

Outside services that are not the model. `web_search.py`: Tavily first, Exa as fallback (direct APIs, https results only, rate-limited by `OPEN_WEB_SEARCHES_PER_MINUTE` / `PROVIDER_REQUESTS_PER_MINUTE`); `NoWebSearch` when no key is set. Keys go in headers and never in logs. Tested in `tests/unit/integrations/`.

`mailer.py`: the `Mailer` protocol, `SmtpMailer` (SMTP_HOST / SMTP_PORT / SMTP_USERNAME / SMTP_PASSWORD; STARTTLS, or TLS on port 465; 10 s timeout) and `HttpsMailer` (EMAIL_PROVIDER = resend | postmark | brevo with EMAIL_API_KEY: one HTTPS POST, for hosts that block SMTP). `build_mailer(settings)` picks one; team invites. When sending fails the invite keeps its copy-link. Tests use fakes (fake SMTP classes, an `httpx.MockTransport`); nothing is sent in default tests.
