"""services/team_service.py pure parts: token hashing, the invite email, display names, slot limits."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import ValidationFailedError
from app.schemas.team_schemas import InviteCreate
from app.services import team_service


def test_tokens_are_stored_as_sha256_hashes():
    digest = team_service.hash_token("abc")
    assert len(digest) == 64 and digest != "abc" and digest == team_service.hash_token("abc")


def test_invite_email_explains_privacy_and_expiry():
    body = team_service.invite_email("Alice", "Launch crew", "member", "http://localhost:5173/join/t")
    assert "Launch crew" in body and "7 days" in body and "never what you are doing" in body
    assert body.count("http://localhost:5173/join/t") == 1


def test_names_fall_back_to_the_email_name():
    assert team_service._name(" Priya ", "p@example.com") == "Priya"
    assert team_service._name(None, "sam.k@example.com") == "sam.k"
    assert team_service._name(None, None) == "Teammate"


@pytest.mark.parametrize("email", ["bob", "bob@", "@x.com", "a b@x.com", "bob@x"])
def test_bad_invite_emails_are_refused(email):
    with pytest.raises(ValueError):
        InviteCreate(email=email)


def test_invite_emails_are_lower_cased():
    assert InviteCreate(email=" Bob@Example.COM ").email == "bob@example.com"


def test_common_free_slots_window_is_limited(monkeypatch):
    monkeypatch.setattr(team_service, "_role", lambda ctx, space: "member")
    start = datetime(2026, 12, 7, tzinfo=UTC)
    with pytest.raises(ValidationFailedError, match="14 days"):
        team_service.common_free_slots(None, uuid.uuid4(), start, start + timedelta(days=15))  # type: ignore[arg-type]
    with pytest.raises(ValidationFailedError, match="after the start"):
        team_service.common_free_slots(None, uuid.uuid4(), start, start)  # type: ignore[arg-type]
