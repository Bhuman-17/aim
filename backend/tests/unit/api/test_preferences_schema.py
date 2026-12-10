"""
test_preferences_schema.py — PreferencesUpdate (schemas/me_schemas.py): reminder values and quiet hours
come as a pair (both, or both null to turn them off).
"""

from datetime import time

import pytest
from pydantic import ValidationError

from app.schemas.me_schemas import PreferencesUpdate


def test_quiet_hours_pair():
    assert PreferencesUpdate(quiet_start=time(22, 0), quiet_end=time(7, 0)).quiet_end == time(7, 0)
    assert PreferencesUpdate(quiet_start=None, quiet_end=None).model_fields_set == {
        "quiet_start",
        "quiet_end",
    }
    with pytest.raises(ValidationError, match="both a start and an end"):
        PreferencesUpdate(quiet_start=time(22, 0))
    with pytest.raises(ValidationError, match="both a start and an end"):
        PreferencesUpdate(quiet_start=time(22, 0), quiet_end=None)


@pytest.mark.parametrize(
    "field,value", [("reminder_minutes", 20), ("deadline_days", 0), ("briefing_hour", 24)]
)
def test_reminder_values_outside_the_choices_are_refused(field, value):
    with pytest.raises(ValidationError):
        PreferencesUpdate(**{field: value})
