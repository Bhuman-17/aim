"""
skills/standing.py: "Am I on track?" in plain words, with a concrete fix when behind.
"""

from datetime import date

from app.skills.standing import standing

START, DEADLINE, TODAY = date(2026, 11, 9), date(2027, 1, 8), date(2026, 12, 9)  # half the time gone


def test_eleven_points_behind_is_slightly_behind_with_a_fix():
    # E044: 6000 min goal, 2280 done (38%), 50% of the time gone
    result = standing(6000, 2280, START, DEADLINE, TODAY, session_minutes=120)
    assert result.label == "slightly behind" and result.points_behind == 12
    assert result.fix == "To catch up, add 2 extra 2-hour sessions a week until 8 Jan."
    sentence = result.sentence("GATE CSE 2027")
    assert sentence.startswith("GATE CSE 2027: slightly behind. 38% of the work is done and 50% of the time")


def test_level_is_on_track_and_far_ahead_is_ahead():
    assert standing(720, 360, START, DEADLINE, TODAY).label == "on track"  # E047
    assert standing(720, 330, START, DEADLINE, TODAY).label == "on track"  # within 5 points
    assert standing(720, 600, START, DEADLINE, TODAY).label == "ahead"


def test_far_behind_is_at_risk_and_offers_a_later_date():
    result = standing(6000, 600, START, DEADLINE, TODAY)
    assert result.label == "at risk"
    assert "move the deadline" in result.fix


def test_done_and_a_passed_deadline():
    assert standing(600, 600, START, DEADLINE, TODAY).label == "done"
    late = standing(600, 100, START, date(2026, 12, 1), TODAY)
    assert late.label == "at risk" and "deadline has passed" in late.fix
