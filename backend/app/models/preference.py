"""
preference.py — The `preferences` table: one row per user with how they like to work.

Called by: repositories/preference_repository.py
Calls:     db/base.py
Tested in: tests/unit/services/test_calendar_service.py (Day 3)

These values feed the scheduling skills: working hours -> slot_finder.DayWindow,
focus level -> session length, approval mode -> whether re-plans need a "Yes" first.
The Clarifier also skips questions already answered here.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from enum import StrEnum

from sqlalchemy import ARRAY, Boolean, Date, DateTime, ForeignKey, Integer, SmallInteger, String, Time, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ApprovalMode(StrEnum):
    ASK = "ask"  # show a preview and wait for "Yes" before moving sessions
    AUTO = "auto"  # move clashing sessions straight away and tell the user


class Preference(Base):
    __tablename__ = "preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day_start: Mapped[time] = mapped_column(Time, default=time(6, 30))
    day_end: Mapped[time] = mapped_column(Time, default=time(23, 0))
    work_weekdays: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger), default=lambda: list(range(7)))
    focus_level: Mapped[str] = mapped_column(String(16), default="medium")
    max_sessions_per_day: Mapped[int] = mapped_column(Integer, default=2)
    approval_mode: Mapped[str] = mapped_column(String(16), default=ApprovalMode.ASK)
    # assistant | copilot | autopilot (migration 0012, skills/autonomy.py); approval_mode follows it
    autonomy: Mapped[str] = mapped_column(String(16), default="copilot")
    # Reminders and the daily briefing (migration 0014, skills/reminders.py, skills/briefing.py)
    reminders_on: Mapped[bool] = mapped_column(Boolean, default=True)
    reminder_minutes: Mapped[int] = mapped_column(SmallInteger, default=15)
    deadline_days: Mapped[int] = mapped_column(SmallInteger, default=3)
    at_risk_alerts: Mapped[bool] = mapped_column(Boolean, default=True)
    quiet_start: Mapped[time | None] = mapped_column(Time, default=None)
    quiet_end: Mapped[time | None] = mapped_column(Time, default=None)
    briefing_email: Mapped[bool] = mapped_column(Boolean, default=False)
    briefing_hour: Mapped[int] = mapped_column(SmallInteger, default=7)
    area_names: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)  # renamed life areas (0020)
    briefing_sent_on: Mapped[date | None] = mapped_column(Date, default=None)
    # The weekly check-in email (migration 0021, skills/weekly_checkin.py): off by default
    weekly_email: Mapped[bool] = mapped_column(Boolean, default=False)
    weekly_sent_on: Mapped[date | None] = mapped_column(Date, default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
