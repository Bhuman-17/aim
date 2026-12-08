"""
Tests for core/roles.py: which roles open Operations (Admin + SLOs) and the Reviewer view.
"""

import uuid

import pytest

from app.core import roles
from app.core.config import Settings
from app.core.errors import ForbiddenError
from app.core.user_context import UserContext


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    s = Settings(_env_file=None, admin_roles="admin-aim", reviewer_roles="reviewer-aim")  # type: ignore[call-arg]
    monkeypatch.setattr(roles, "get_settings", lambda: s)


def ctx(*names: str) -> UserContext:
    return UserContext(db=None, user_id=uuid.uuid4(), roles=frozenset(names))  # type: ignore[arg-type]


def test_admin_and_reviewer():
    assert roles.is_admin(ctx("admin-aim")) and roles.is_reviewer(ctx("admin-aim"))
    assert not roles.is_admin(ctx("reviewer-aim")) and roles.is_reviewer(ctx("reviewer-aim"))
    assert not roles.is_admin(ctx("user-aim")) and not roles.is_reviewer(ctx())
    assert not roles.is_admin(ctx("admin"))  # FinDoc's role name is not an AIm role


def test_require_admin_refuses_everyone_else():
    roles.require_admin(ctx("admin-aim"))
    for names in [(), ("user-aim",), ("reviewer-aim",)]:
        with pytest.raises(ForbiddenError):
            roles.require_admin(ctx(*names))
