"""
mailer.py — Sends plain-text emails (team invites) over SMTP with STARTTLS.

Called by: services/team_service.py
Calls:     smtplib (standard library), core/config.py (SMTP_HOST, SMTP_PORT, SMTP_USERNAME,
           SMTP_PASSWORD, APPLICATION_EMAIL)
Tested in: tests/unit/integrations/test_mailer.py (a fake SMTP class; no network)

The password is only handed to smtplib's login; it is never logged. Port 465 uses implicit TLS,
any other port STARTTLS (refused if the server doesn't offer it, so credentials never travel
in clear text). A short timeout keeps a slow mail server from holding a request.
"""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings

TIMEOUT_SECONDS = 10


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class MailNotConfiguredError(RuntimeError):
    pass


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
