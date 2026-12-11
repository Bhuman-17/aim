"""
me_schemas.py — The signed-in user, their spaces and their preferences.

Called by: api/routes/me_routes.py
Calls:     pydantic
Tested in: tests/unit/schemas/test_me_schemas.py
"""

from __future__ import annotations

import uuid
from datetime import datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.preference import ApprovalMode
from app.skills.autonomy import Autonomy
from app.skills.scheduler import FocusLevel


class SpaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    name: str


class PreferencesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    day_start: time
    day_end: time
    work_weekdays: list[int]
    focus_level: str
    max_sessions_per_day: int
    approval_mode: str
    autonomy: str = "copilot"  # assistant | copilot | autopilot
    reminders_on: bool = True
    reminder_minutes: int = 15
    deadline_days: int = 3
    at_risk_alerts: bool = True
    quiet_start: time | None = None
    quiet_end: time | None = None
    briefing_email: bool = False
    briefing_hour: int = 7
    weekly_email: bool = False  # the Sunday check-in by email (opt-in)
    area_names: dict[str, str] = Field(default_factory=dict)  # renamed life areas; missing = default name


class PreferencesUpdate(BaseModel):
    day_start: time | None = None
    day_end: time | None = None
    work_weekdays: list[int] | None = Field(default=None, description="0 = Monday ... 6 = Sunday")
    focus_level: FocusLevel | None = None
    max_sessions_per_day: int | None = Field(default=None, ge=1, le=8)
    approval_mode: ApprovalMode | None = None
    autonomy: Autonomy | None = None
    reminders_on: bool | None = None
    reminder_minutes: Literal[5, 10, 15, 30, 60] | None = None
    deadline_days: int | None = Field(default=None, ge=1, le=14)
    at_risk_alerts: bool | None = None
    quiet_start: time | None = None  # send both, or both null to turn quiet hours off
    quiet_end: time | None = None
    briefing_email: bool | None = None
    briefing_hour: int | None = Field(default=None, ge=0, le=23)
    weekly_email: bool | None = None
    area_names: dict[str, str] | None = None  # {"office": "Work"}; cleaned by skills/life_areas.clean_names

    @model_validator(mode="after")
    def valid_values(self) -> PreferencesUpdate:
        quiet = {"quiet_start", "quiet_end"} & self.model_fields_set
        if quiet and (len(quiet) == 1 or (self.quiet_start is None) != (self.quiet_end is None)):
            raise ValueError("Quiet hours need both a start and an end (or both empty to turn them off).")
        if self.work_weekdays is not None and any(d not in range(7) for d in self.work_weekdays):
            raise ValueError("Weekdays must be numbers from 0 (Monday) to 6 (Sunday).")
        if self.day_start and self.day_end and self.day_end <= self.day_start:
            raise ValueError("The working day must end after it starts.")
        return self


class ProfileUpdate(BaseModel):
    """What the user may change about themselves: the name AIm calls them (never an email)."""

    display_name: str = Field(min_length=1, max_length=60)


class MeOut(BaseModel):
    id: uuid.UUID
    display_name: str | None  # never an email (skills/display_name.py); None = ask once
    needs_name: bool = False  # show "What should AIm call you?"
    email: str | None
    timezone: str
    terms_accepted_at: datetime | None  # None = show the consent screen first
    spaces: list[SpaceOut]
    preferences: PreferencesOut
    roles: list[str] = []  # from the sign-in token, e.g. ["admin-aim"]
    is_admin: bool = False  # may open Operations -> Admin and SLOs
    is_reviewer: bool = False  # may open Operations -> Reviewer
    voice_enabled: bool = False  # show "Talk to AIm" (ELEVENLABS_ENABLED)
    teams_enabled: bool = False  # show Teams (TEAMS_ENABLED; hidden in v2)


# "Delete my account": the user types this word to confirm (the screen asks for exactly this).
DELETE_ACCOUNT_CONFIRMATION = "DELETE"


class AccountDeleteIn(BaseModel):
    confirm: Literal["DELETE"]  # anything else is refused with 422 before anything is deleted


class AccountDeletedOut(BaseModel):
    teams_deleted: int  # teams I owned, deleted like "Delete team"
    teams_left: int  # teams I was in, left like "Leave team"


FactCategory = Literal["home", "schedule", "preference", "people", "work_study", "health", "other"]


class FactOut(BaseModel):
    """One thing AIm remembers about you (the "You" page)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    value: str
    category: str
    source: str  # chat (AIm picked it up) | user (you typed or edited it)
    updated_at: datetime


class FactIn(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    value: str = Field(min_length=1, max_length=300)
    category: FactCategory = "other"


class FactUpdate(BaseModel):
    value: str = Field(min_length=1, max_length=300)


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str  # autopilot_moved | plan_change | info | session_soon | deadline_soon | goal_at_risk
    title: str
    body: str
    link: str | None = None  # where it opens in the app
    plan_change_id: uuid.UUID | None  # Undo works on this change
    read_at: datetime | None
    created_at: datetime


class NotificationsOut(BaseModel):
    unread: int
    items: list[NotificationOut]
