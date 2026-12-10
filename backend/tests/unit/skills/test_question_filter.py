"""
skills/question_filter.py: a model question about something already known is dropped; the round cap.
"""

from app.skills.question_filter import asks_known, fact_groups, question_cap


def test_keys_are_grouped_by_meaning():
    assert fact_groups("budget_inr_per_person") == {"budget"}
    assert "date" in fact_groups("exam_date")
    assert fact_groups("weak_areas") == {"weak"}


def test_a_question_about_a_known_fact_is_dropped():
    extracted = {"budget_inr": "15000", "party": "4 friends", "interests": "beaches, nightlife"}
    assert asks_known("budget", "q1_budget", extracted, {})
    assert asks_known("group_size", "q1_people", extracted, {})
    assert asks_known("", "interests", extracted, {})
    assert not asks_known("accommodation", "q1_stay", extracted, {})
    # G012: "Physics is my problem" was extracted as weak_subject
    assert asks_known("weak_areas", "q1_weak", {"weak_subject": "Physics"}, {})
    # an earlier answer counts too
    assert asks_known("venue", "q2_venue", {}, {"q1_venue": "at home"})


def test_dates_levels_and_frequency_are_never_the_models_to_ask():
    for key in (
        "exam_date",
        "timeline",
        "experience_level",
        "sessions_per_week",
        "duration_weeks",
        "daily_hours",
    ):
        assert asks_known(key, "q1_x", {}, {}), key


def test_the_cap_is_the_playbooks_and_2_once_many_details_are_given():
    assert question_cap([], 0) == 3
    assert question_cap([3, 1], 0) == 1  # mixed / habit
    assert question_cap([3], 4) == 2
    assert question_cap([], 9) == 2
