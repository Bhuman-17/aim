"""integrations/mailer.py with fakes, no network: SMTP (STARTTLS before login, TLS on 465, no config = no
send) and the HTTPS providers (exact request per provider, refusals raise without leaking the key)."""

import json

import httpx
import pytest

from app.core.config import Settings
from app.integrations.mailer import (
    HttpsMailer,
    MailNotConfiguredError,
    MailSendError,
    SmtpMailer,
    build_mailer,
)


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


# ---------- HTTPS providers ----------

KEY = "test-key-not-real"


class FakeEmailApi:
    """An httpx transport that records each request and answers with a fixed status/body."""

    def __init__(self, status: int = 200, body: dict | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self._status, self._body = status, body or {"id": "1"}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self._status, json=self._body)

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


def https(provider: str, api: FakeEmailApi, **overrides) -> HttpsMailer:
    return HttpsMailer(settings(email_provider=provider, email_api_key=KEY, **overrides), api.transport)


def sent(api: FakeEmailApi) -> tuple[httpx.Request, dict]:
    assert len(api.requests) == 1
    request = api.requests[0]
    return request, json.loads(request.content)


def test_resend_request():
    api = FakeEmailApi()
    https("resend", api).send("bob@example.com", "Join us", "Hi")
    request, body = sent(api)
    assert str(request.url) == "https://api.resend.com/emails" and request.method == "POST"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert body == {
        "from": "hello@example.com",
        "to": ["bob@example.com"],
        "subject": "Join us",
        "text": "Hi",
        "reply_to": ["help@example.com"],
    }


def test_postmark_request():
    api = FakeEmailApi(body={"ErrorCode": 0, "Message": "OK"})
    https("postmark", api).send("bob@example.com", "Join us", "Hi")
    request, body = sent(api)
    assert str(request.url) == "https://api.postmarkapp.com/email"
    assert request.headers["x-postmark-server-token"] == KEY and "authorization" not in request.headers
    assert body == {
        "From": "hello@example.com",
        "To": "bob@example.com",
        "Subject": "Join us",
        "TextBody": "Hi",
        "MessageStream": "outbound",
        "ReplyTo": "help@example.com",
    }


def test_brevo_request_without_reply_to():
    api = FakeEmailApi(status=201, body={"messageId": "<1@brevo>"})
    https("brevo", api, support_email="").send("bob@example.com", "Join us", "Hi")
    request, body = sent(api)
    assert str(request.url) == "https://api.brevo.com/v3/smtp/email"
    assert request.headers["api-key"] == KEY
    assert body == {
        "sender": {"email": "hello@example.com"},
        "to": [{"email": "bob@example.com"}],
        "subject": "Join us",
        "textContent": "Hi",
    }


@pytest.mark.parametrize("provider", ["resend", "postmark", "brevo"])
def test_refusal_raises_without_the_key_or_the_address(provider):
    api = FakeEmailApi(status=401, body={"message": "bad key"})
    with pytest.raises(MailSendError) as error:
        https(provider, api).send("bob@example.com", "s", "b")
    assert "401" in str(error.value)
    assert KEY not in str(error.value) and "bob@example.com" not in str(error.value)


def test_postmark_error_code_in_a_200_counts_as_a_refusal():
    api = FakeEmailApi(body={"ErrorCode": 406, "Message": "Inactive recipient"})
    with pytest.raises(MailSendError, match="ErrorCode 406"):
        https("postmark", api).send("bob@example.com", "s", "b")


@pytest.mark.parametrize("missing", [{"email_api_key": ""}, {"application_email": ""}])
def test_https_not_configured_never_calls_out(missing):
    api = FakeEmailApi()
    mailer = HttpsMailer(
        settings(email_provider="resend", **{"email_api_key": KEY, **missing}), api.transport
    )
    assert not mailer.configured
    with pytest.raises(MailNotConfiguredError):
        mailer.send("b@example.com", "s", "b")
    assert api.requests == []


def test_build_mailer_follows_email_provider():
    assert isinstance(build_mailer(settings()), SmtpMailer)
    assert isinstance(build_mailer(settings(email_provider="brevo", email_api_key=KEY)), HttpsMailer)
    with pytest.raises(ValueError):
        settings(email_provider="sendmail")
