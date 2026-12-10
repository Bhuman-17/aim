"""
notification_service.py — The user's notifications (what AIm did on its own) and marking them read.

Called by: api/routes/me_routes.py (GET /me/notifications, POST /me/notifications/read)
Calls:     repositories/notification_repository.py
Tested in: tests/integration/test_autonomy.py

Notifications are written where the action happens (services/replan_service.py for Autopilot
moves); Undo goes through the plan change (POST /plan-changes/{id}/undo).
"""

from __future__ import annotations

import uuid

from app.core.user_context import UserContext
from app.repositories import notification_repository
from app.schemas.me_schemas import NotificationOut, NotificationsOut

LATEST = 30


def list_notifications(ctx: UserContext) -> NotificationsOut:
    items = notification_repository.latest(ctx.db, LATEST)
    return NotificationsOut(
        unread=notification_repository.unread_count(ctx.db),
        items=[NotificationOut.model_validate(n) for n in items],
    )


def mark_read(ctx: UserContext, notification_id: uuid.UUID | None = None) -> NotificationsOut:
    notification_repository.mark_read(ctx.db, ctx.now(), notification_id)
    return list_notifications(ctx)
