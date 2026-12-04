"""integrations/mailer.py with fake SMTP classes: STARTTLS before login, TLS on 465, no config = no send."""

import pytest

from app.core.config import Settings
from app.integrations.mailer import MailNotConfiguredError, SmtpMailer


class FakeSmtp:
    instances: list["FakeSmtp"] = []

    def __init__(self, host, port, timeout=None, context=None):
        self.host, self.port, self.timeout, self.context = host, port, timeout, context
        self.steps: list[str] = []
        self.messages = []
        FakeSmtp.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def starttls(self, context=None):
        self.steps.append("starttls")

    def login(self, user, password):
        self.steps.append(f"login:{user}")

    def send_message(self, message):
        self.steps.append("send")
        self.messages.append(message)


def settings(**overrides):
    base = dict(
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_username="aim",
        smtp_password="pw",
        application_email="hello@example.com",
        support_email="help@example.com",
    )
    return Settings(**{**base, **overrides})


def test_starttls_then_login_then_send():
    FakeSmtp.instances.clear()
    SmtpMailer(settings(), FakeSmtp, FakeSmtp).send("bob@example.com", "Join us", "Hi")  # type: ignore[arg-type]
    smtp = FakeSmtp.instances[0]
    assert smtp.steps == ["starttls", "login:aim", "send"] and smtp.timeout == 10
    message = smtp.messages[0]
    assert message["To"] == "bob@example.com" and message["From"] == "hello@example.com"
    assert message["Reply-To"] == "help@example.com" and message.get_content().strip() == "Hi"


def test_port_465_uses_implicit_tls():
    FakeSmtp.instances.clear()
    SmtpMailer(settings(smtp_port=465), FakeSmtp, FakeSmtp).send("b@example.com", "s", "b")  # type: ignore[arg-type]
    assert FakeSmtp.instances[0].steps == ["login:aim", "send"] and FakeSmtp.instances[0].context is not None


def test_not_configured_never_connects():
    FakeSmtp.instances.clear()
    mailer = SmtpMailer(settings(smtp_host=""), FakeSmtp, FakeSmtp)  # type: ignore[arg-type]
    assert not mailer.configured
    with pytest.raises(MailNotConfiguredError):
        mailer.send("b@example.com", "s", "b")
    assert FakeSmtp.instances == []
