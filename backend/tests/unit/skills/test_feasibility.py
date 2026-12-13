"""
skills/feasibility.py: realistic / at risk / unrealistic from time, the Critic's scope label and
the wellbeing check, with a concrete fix.
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.skills.feasibility import assess, time_label, wellbeing_note, worst

NOW = datetime(2026, 12, 9, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
END = NOW + timedelta(days=10)


def test_time_label():
    assert time_label(needed=600, available=1000, leftover=0) == "realistic"
    assert time_label(needed=900, available=1000, leftover=0) == "realistic"  # it fits: no risk
    assert time_label(needed=0, available=0, leftover=0) == "realistic"  # events only, no work
    assert time_label(needed=7200, available=1800, leftover=5400) == "unrealistic"


def test_unrealistic_time_gives_hours_a_week_and_a_later_date():
    # 120 h needed, 30 h free in 10 days (E045)
    result = assess(7200, 1800, 5400, NOW, END)
    assert result.label == "unrealistic"
    assert "120 h" in result.reasons[0] and "30 h" in result.reasons[0]
    assert result.fix and "a week" in result.fix and "2027" in result.fix  # 10 days x 3 -> about 30 Jan 2027


def test_scope_label_wins_when_worse_and_brings_its_fix():
    result = assess(
        600,
        3000,
        0,
        NOW,
        END,
        scope_label="unrealistic",
        scope_reason="Mastering all of organic chemistry in 10 days isn't realistic.",
        scope_fix="Focus on high-yield reactions and revise your strong topics.",
    )
    assert result.label == "unrealistic" and "organic" in result.reasons[0]
    assert result.fix.startswith("Focus on high-yield")
    assert assess(600, 3000, 0, NOW, END, scope_label="nonsense").label == "realistic"


def test_wellbeing_warns_when_days_are_already_full():
    full = {date(2026, 12, 10) + timedelta(days=i): 13 * 60 for i in range(5)}
    note = wellbeing_note(full)
    assert note and "lighter week" in note and "5 days" in note
    assert wellbeing_note({date(2026, 12, 10): 12 * 60}) is None  # one long day is fine
    result = assess(300, 3000, 0, NOW, END, busy_minutes_by_day=full)
    assert result.label == "at_risk" and result.wellbeing and result.fix == "Start with a lighter week."


def test_worst():
    assert worst("realistic", None, "at_risk") == "at_risk"
    assert worst() == "realistic"


def test_a_small_overrun_is_at_risk_with_a_fix_and_a_big_one_unrealistic():
    from datetime import datetime, timedelta

    from app.skills.feasibility import assess

    now = datetime(2026, 12, 9, 10)
    tight = assess(600, 540, 60, now, now + timedelta(days=4))  # G034: party this Sunday, 11% over
    assert tight.label == "at_risk" and tight.fix and "tight, but doable" in tight.reasons[0]
    assert assess(900, 540, 360, now, now + timedelta(days=4)).label == "unrealistic"


def test_a_clash_is_named_and_makes_the_plan_at_risk():
    from datetime import datetime, timedelta

    from app.skills.feasibility import assess

    now = datetime(2026, 12, 9, 10)
    result = assess(
        300, 3000, 0, now, now + timedelta(days=40), clashes=["Clash: your mock is every Saturday."]
    )
    assert result.label == "at_risk" and result.reasons[0].startswith("Clash:")


def test_needs_0_h_is_never_shown_with_at_risk():
    """Production, 12 Dec 2026: "plan my weekend" said "Needs 0 h" and "This is at risk" together."""
    busy = {date(2026, 12, 12): 1440, date(2026, 12, 13): 1440}
    out = assess(0, 0, 0, NOW, END, scope_label="at_risk", scope_reason="Tight.", busy_minutes_by_day=busy)
    assert (out.label, out.reasons, out.wellbeing) == ("realistic", [], None)
