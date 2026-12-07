"""
mailer.py — Sends plain-text emails (team invites) over SMTP with STARTTLS, or over an HTTPS email API.

Called by: api/routes/team_routes.py (build_mailer, as a dependency) -> services/team_service.py
Calls:     smtplib (standard library), httpx (HTTPS providers), core/config.py (EMAIL_PROVIDER,
           EMAIL_API_KEY, SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, APPLICATION_EMAIL,
           SUPPORT_EMAIL)
Tested in: tests/unit/integrations/test_mailer.py (fake SMTP classes and a fake HTTPS transport;
           no network)

EMAIL_PROVIDER=smtp (default) uses SmtpMailer. resend / postmark / brevo use HttpsMailer: one POST
to the provider's documented send endpoint, for hosts that block SMTP ports (Render's free plan).
Passwords and API keys are only put in the login / request header; they are never logged, and an
error message never contains them or the recipient. Port 465 uses implicit TLS, any other SMTP port
STARTTLS (refused if the server doesn't offer it, so credentials never travel in clear text).
A short timeout keeps a slow mail service from holding a request. When sending fails, the caller
keeps the invitation and shows a copy-link instead.
"""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from typing import Any, Protocol

import httpx

from app.core.config import Settings

TIMEOUT_SECONDS = 10


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class MailNotConfiguredError(RuntimeError):
    pass


class MailSendError(RuntimeError):
    """The email service refused or failed the message (the message names only the status)."""


class SmtpMailer:
    def __init__(
        self,
        settings: Settings,
        smtp_class: type[smtplib.SMTP] = smtplib.SMTP,
        smtp_ssl_class: type[smtplib.SMTP_SSL] = smtplib.SMTP_SSL,
    ) -> None:
        self._s = settings
        self._smtp = smtp_class
        self._smtp_ssl = smtp_ssl_class

    @property
    def configured(self) -> bool:
        return bool(self._s.smtp_host and self._s.application_email)

    def send(self, to: str, subject: str, body: str) -> None:
        if not self.configured:
            raise MailNotConfiguredError("SMTP is not configured")
        message = EmailMessage()
        message["From"] = self._s.application_email
        message["To"] = to
        message["Subject"] = subject
        if self._s.support_email:
            message["Reply-To"] = self._s.support_email
        message.set_content(body)
        context = ssl.create_default_context()
        if self._s.smtp_port == 465:
            with self._smtp_ssl(
                self._s.smtp_host, self._s.smtp_port, timeout=TIMEOUT_SECONDS, context=context
            ) as smtp:
                self._login_and_send(smtp, message)
        else:
            with self._smtp(self._s.smtp_host, self._s.smtp_port, timeout=TIMEOUT_SECONDS) as smtp:
                smtp.starttls(context=context)
                self._login_and_send(smtp, message)

    def _login_and_send(self, smtp: smtplib.SMTP, message: EmailMessage) -> None:
        if self._s.smtp_username:
            smtp.login(self._s.smtp_username, self._s.smtp_password)
        smtp.send_message(message)


# ---------- HTTPS email APIs ----------

HTTPS_ENDPOINTS = {
    "resend": "https://api.resend.com/emails",
    "postmark": "https://api.postmarkapp.com/email",
    "brevo": "https://api.brevo.com/v3/smtp/email",
}


class HttpsMailer:
    """One provider's send API over HTTPS. `transport` lets tests plug in a fake (httpx.MockTransport)."""

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self._s = settings
        self._provider = settings.email_provider
        self._transport = transport

    @property
    def configured(self) -> bool:
        return bool(self._provider in HTTPS_ENDPOINTS and self._s.email_api_key and self._s.application_email)

    def send(self, to: str, subject: str, body: str) -> None:
        if not self.configured:
            raise MailNotConfiguredError(f"{self._provider} email is not configured")
        headers, payload = self._request(to, subject, body)
        with httpx.Client(transport=self._transport, timeout=TIMEOUT_SECONDS) as client:
            response = client.post(HTTPS_ENDPOINTS[self._provider], headers=headers, json=payload)
        if response.status_code >= 300:
            raise MailSendError(f"{self._provider} refused the email (HTTP {response.status_code})")
        if self._provider == "postmark" and _postmark_error(response):
            raise MailSendError(f"postmark refused the email (ErrorCode {_postmark_error(response)})")

    def _request(self, to: str, subject: str, body: str) -> tuple[dict[str, str], dict[str, Any]]:
        sender, reply_to, key = self._s.application_email, self._s.support_email, self._s.email_api_key
        base = {"Accept": "application/json", "Content-Type": "application/json"}
        if self._provider == "resend":
            payload: dict[str, Any] = {"from": sender, "to": [to], "subject": subject, "text": body}
            if reply_to:
                payload["reply_to"] = [reply_to]
            return {**base, "Authorization": f"Bearer {key}"}, payload
        if self._provider == "postmark":
            payload = {
                "From": sender,
                "To": to,
                "Subject": subject,
                "TextBody": body,
                "MessageStream": "outbound",
            }
            if reply_to:
                payload["ReplyTo"] = reply_to
            return {**base, "X-Postmark-Server-Token": key}, payload
        payload = {  # brevo
            "sender": {"email": sender},
            "to": [{"email": to}],
            "subject": subject,
            "textContent": body,
        }
        if reply_to:
            payload["replyTo"] = {"email": reply_to}
        return {**base, "api-key": key}, payload


def _postmark_error(response: httpx.Response) -> int:
    """Postmark reports some refusals as ErrorCode != 0 in the body."""
    try:
        return int(response.json().get("ErrorCode", 0) or 0)
    except (ValueError, AttributeError, TypeError):
        return 0


def build_mailer(settings: Settings) -> Mailer:
    """The mailer EMAIL_PROVIDER asks for: SMTP by default, otherwise the HTTPS provider."""
    if settings.email_provider == "smtp":
        return SmtpMailer(settings)
    return HttpsMailer(settings)
