"""
skills/stated_answers.py: values the user already said become answers only when they are usable.
"""

from datetime import date

from app.skills.plan_inputs import Shape
from app.skills.stated_answers import date_conflict, month_in_words, prefill

TODAY = date(2026, 12, 9)


def test_a_future_date_answers_both_date_questions():
    out = prefill(Shape.ITINERARY, {"date": "2026-12-25", "end_date": "2026-12-31"}, TODAY)
    assert out.answers == {"deadline": "2026-12-25", "fixed_date": "2026-12-25", "end_date": "2026-12-31"}
    assert out.questions == []


def test_a_past_date_is_asked_about_with_next_year_suggested():
    out = prefill(Shape.ITINERARY, {"date": "2026-12-05"}, TODAY)
    assert "fixed_date" not in out.answers
    (question,) = out.questions
    assert question.id == "fixed_date" and "has already passed" in question.text
    assert question.options[0].value == "2027-12-05"
    assert prefill(Shape.EFFORT, {"date": "2026-12-09"}, TODAY).questions[0].id == "deadline"  # today too


def test_a_date_more_than_a_year_ago_suggests_the_next_one_after_today():
    """User test T10 (12 Dec 2026): "3 March 2025" suggested 3 Mar 2026, which had passed too."""
    (question,) = prefill(Shape.EFFORT, {"date": "2025-03-03"}, date(2026, 12, 12)).questions
    assert question.options[0].value == "2027-03-03"
    (leap,) = prefill(Shape.EFFORT, {"date": "2024-02-29"}, date(2026, 12, 12)).questions
    assert leap.options[0].value == "2027-02-28"


def test_impossible_values_are_ignored():
    out = prefill(
        Shape.ROUTINE, {"date": "2031-01-01", "level": "guru", "sessions_per_week": 9, "weeks": 0}, TODAY
    )
    assert out.answers == {} and out.questions == []
    backwards = prefill(Shape.ITINERARY, {"date": "2027-01-20", "end_date": "2027-01-10"}, TODAY)
    assert backwards.answers == {}


def test_level_and_routine_numbers_and_playbook_default():
    out = prefill(Shape.ROUTINE, {"level": "Beginner", "sessions_per_week": 7, "weeks": 4}, TODAY)
    assert out.answers == {"level": "beginner", "sessions_per_week": "7", "weeks": "4"}
    assert prefill(Shape.ROUTINE, {}, TODAY, skip={"level"}).answers == {"level": "intermediate"}
    assert prefill(Shape.ROUTINE, {"sessions_per_week": True}, TODAY).answers == {}  # a bool is not a number


def test_relative_time_becomes_the_deadline_and_weeks():
    # G013 "in 30 days", G030 "by the end of this month", G029 "within a year"
    assert prefill(Shape.EFFORT, {"in_days": 30}, TODAY).answers["deadline"] == "2027-01-08"
    assert prefill(Shape.EFFORT, {"end_of": "month"}, TODAY).answers["deadline"] == "2026-12-31"
    assert prefill(Shape.EFFORT, {"in_months": 12}, TODAY).answers["deadline"] == "2027-12-09"
    routine = prefill(Shape.ROUTINE, {"in_weeks": 8}, TODAY).answers
    assert routine["weeks"] == "8"
    # the explicit date wins over a relative one; a fact is the fallback
    assert (
        prefill(Shape.EFFORT, {"date": "2027-02-01", "in_days": 30}, TODAY).answers["deadline"]
        == "2027-02-01"
    )
    assert prefill(Shape.EFFORT, {}, TODAY, extracted={"duration_days": "60 days"}).answers["deadline"] == (
        "2027-02-07"
    )


def test_relative_time_is_not_a_trip_date_and_impossible_spans_are_ignored():
    assert "fixed_date" not in prefill(Shape.ITINERARY, {"in_days": 10}, TODAY).answers
    assert "deadline" not in prefill(Shape.EFFORT, {"in_days": 5000}, TODAY).answers
    assert "deadline" not in prefill(Shape.EFFORT, {"in_months": 0}, TODAY).answers


def test_playbook_defaults_fill_only_what_was_not_said():
    out = prefill(Shape.ROUTINE, {"weeks": 6}, TODAY, defaults={"weeks": "4", "sessions_per_week": "7"})
    assert out.answers["weeks"] == "6" and out.answers["sessions_per_week"] == "7"


def test_a_daily_habit_means_seven_sessions_a_week():
    # "1 hour a day for the next 6 weeks" (golden G063): the user said how often, so it's every day
    for fact in ({"hours_per_day": "1 hour a day"}, {"routine": "roz 30 min"}, {"how_often": "daily"}):
        assert prefill(Shape.ROUTINE, {}, TODAY, extracted=fact).answers["sessions_per_week"] == "7"
    # a number the user said wins, and "3 days a week" is not daily
    assert (
        prefill(Shape.ROUTINE, {"sessions_per_week": 3}, TODAY, extracted={"x": "1 hour a day"}).answers[
            "sessions_per_week"
        ]
        == "3"
    )
    assert (
        "sessions_per_week" not in prefill(Shape.ROUTINE, {}, TODAY, extracted={"x": "3 days a week"}).answers
    )
    assert (
        "sessions_per_week" not in prefill(Shape.EFFORT, {}, TODAY, extracted={"x": "1 hour a day"}).answers
    )


def test_by_tonight_is_a_deadline_today_not_a_past_date():
    # golden G056 "Finish the full CA Inter syllabus by tonight": plan tonight, don't ask "has passed"
    out = prefill(Shape.EFFORT, {"end_of": "day"}, TODAY)
    assert out.questions == [] and out.answers["deadline"] == TODAY.isoformat()
    # tonight's date said as a date is still accepted when they also said "tonight"
    out = prefill(Shape.EFFORT, {"date": TODAY.isoformat(), "end_of": "day"}, TODAY)
    assert out.questions == [] and out.answers["deadline"] == TODAY.isoformat()
    # the model sometimes copies it as an extracted fact instead of the field
    out = prefill(Shape.EFFORT, {}, TODAY, extracted={"end_of": "day"})
    assert out.questions == [] and out.answers["deadline"] == TODAY.isoformat()


def test_a_conflict_about_the_date_becomes_the_date_question():
    # golden G054 "Goa trip on 30 February": one question with real dates, not two about the same date
    q = date_conflict(
        Shape.ITINERARY,
        "30 February isn't a real date. Did you mean…",
        ["28 Feb", "1 Mar", "Something else"],
        TODAY,
    )
    assert q is not None and q.id == "fixed_date"
    assert [o.value for o in q.options] == ["2027-02-28", "2027-03-01"]
    assert q.options[0].label == "28 Feb 2027"
    assert date_conflict(Shape.EFFORT, "Which one?", ["5 Jan", "February 3"], TODAY).id == "deadline"
    # not about dates: the model's own question stays as it is
    assert date_conflict(Shape.ITINERARY, "3 days or 5?", ["3 days", "5 days"], TODAY) is None


def test_relative_time_in_the_users_words_is_read_when_the_model_left_it_empty():
    # golden G052 "Find me a hotel in Bangalore in 2 weeks": the stay starts in 2 weeks, not asked again
    said = ["Find me a hotel in Bangalore in 2 weeks for 2 guests, I live in Pune."]
    out = prefill(Shape.COUNTDOWN, {}, TODAY, texts=said)
    assert out.answers["fixed_date"] == "2026-12-23" and out.questions == []
    trip = prefill(Shape.ITINERARY, {}, TODAY, texts=["a 10-day trip to Bali two weeks from now"])
    assert trip.answers["fixed_date"] == "2026-12-23"  # the start, not the 10-day length
    assert "fixed_date" not in prefill(Shape.ITINERARY, {}, TODAY, texts=["a 10-day trip to Bali"]).answers


def test_a_month_in_the_users_words_is_the_date_with_early_mid_late():
    # golden G005 "Kedarnath yatra in May", G006 "sometime mid-Feb", G033 "in February" (today 9 Dec 2026)
    assert month_in_words(["Kedarnath yatra in May with my parents"], {}, TODAY) == date(2027, 5, 1)
    assert month_in_words(["Solo Thailand trip sometime mid-Feb"], {}, TODAY) == date(2027, 2, 15)
    assert month_in_words([], {"month": "February"}, TODAY) == date(2027, 2, 1)
    assert month_in_words(["wedding at the end of March"], {}, TODAY) == date(2027, 3, 24)
    assert month_in_words(["a trip in December"], {}, TODAY) == date(2026, 12, 16)  # this month: a week on
    # "may" the verb and a day with the month are not this rule's business
    assert month_in_words(["you may plan it for me"], {}, TODAY) is None
    assert month_in_words(["trip on 2 Jan"], {}, TODAY) is None
    out = prefill(Shape.ITINERARY, {}, TODAY, texts=["Kedarnath yatra in May"])
    assert out.answers["fixed_date"] == "2027-05-01" and out.questions == []
    assert out.assumed == {"fixed_date": "2027-05-01"}  # shown as an "I assumed" chip


def test_a_month_with_its_year_is_the_date_in_that_year():
    # G010 "UPSC prelims May 2027", G013 "by June 2027": the year says it is a time, not the verb "may"
    assert month_in_words(["UPSC prelims May 2027, I work 9 to 6"], {}, TODAY) == date(2027, 5, 1)
    assert month_in_words(["AWS SAA by June 2027"], {}, TODAY) == date(2027, 6, 1)
    assert month_in_words(["Launch in late March 2028"], {}, TODAY) == date(2028, 3, 24)
    assert month_in_words([], {"exam_month_year": "2027-05"}, TODAY) == date(2027, 5, 1)


def test_a_month_and_year_already_past_is_not_a_date():
    assert month_in_words(["I passed in May 2025"], {}, TODAY) is None
    assert month_in_words([], {"joined": "2024-03"}, TODAY) is None
    assert month_in_words(["You may 2 times a week"], {}, TODAY) is None


def test_a_festival_the_user_named_is_its_date_from_the_fixed_table():
    from app.skills.stated_answers import festival_in_words

    # G026 "before Diwali next year" (today 9 Dec 2026: this year's Diwali, 8 Nov, is past)
    assert festival_in_words(["Renovate the kitchen before Diwali next year, budget 3 lakh"], TODAY) == date(
        2027, 10, 29
    )
    assert festival_in_words(["by Deepavali 2028"], TODAY) == date(2028, 10, 17)
    assert festival_in_words(["by diwali"], date(2026, 6, 1)) == date(2026, 11, 8)
    assert festival_in_words(["Diwali 2030 party"], TODAY) is None  # not in the table: asked, never guessed
    assert festival_in_words(["Plan my week"], TODAY) is None


def test_prefill_uses_the_festival_as_an_assumed_deadline():
    out = prefill(Shape.COUNTDOWN, {}, TODAY, texts=["Kitchen renovation before Diwali next year"])
    assert "2027-10-29" in out.assumed.values()


def test_daily_in_the_users_own_words_answers_how_often():
    # R04: "roz shaam 7 baje yoga, 30 min" was asked "How often?" and booked 5 days a week
    out = prefill(Shape.ROUTINE, {}, TODAY, texts=["roz shaam 7 baje yoga, 30 min"])
    assert out.answers.get("sessions_per_week") == "7"
    out = prefill(Shape.ROUTINE, {}, TODAY, texts=["Yoga three times a week"])
    assert "sessions_per_week" not in out.answers


def test_a_plan_for_today_is_offered_the_next_days_never_next_year():
    """User test conversation 9 (G059): "run for 7am today" was offered 9 Dec 2027."""
    today = date(2026, 12, 9)
    (question,) = [
        q for q in prefill(Shape.COUNTDOWN, {"date": "2026-12-09"}, today).questions if q.id == "fixed_date"
    ]
    assert [o.value for o in question.options] == [
        "2026-12-10",
        "2026-12-11",
    ] and "passed" not in question.text


def test_the_next_n_weeks_is_a_date_the_user_already_gave():
    """User test conversation 15 (G063): "for the next 6 weeks" was asked again and the plan ran to June."""
    today = date(2026, 12, 9)
    said = ["Plan my Spanish practice for the next 5 weeks, 1 hour a day"]
    assert prefill(Shape.EFFORT, {}, today, texts=said).answers["deadline"] == "2027-01-13"
    assert prefill(Shape.ROUTINE, {}, today, texts=said).answers["weeks"] == "5"
    trip = prefill(Shape.ITINERARY, {}, today, texts=["a trip over the next 5 days"])
    assert "fixed_date" not in trip.answers  # a trip's length is not its start date


def test_plan_my_weekend_starts_on_the_coming_saturday():
    """Production, 12 Dec 2026 (a Saturday): "plan my weekend" asked "When does it start?" and planned
    26-27 Dec. The words win over a wrong model date, and today counts when it is the weekend."""
    saturday = date(2026, 12, 12)
    for stated in ({}, {"date": "2026-12-26", "end_date": "2026-12-27"}):
        out = prefill(Shape.ITINERARY, stated, saturday, texts=["plan my weekend"])
        assert out.questions == []
        assert (out.answers["fixed_date"], out.answers["end_date"]) == ("2026-12-12", "2026-12-13")
    out = prefill(Shape.ITINERARY, {}, TODAY, texts=["something fun this weekend"])
    assert out.answers["fixed_date"] == "2026-12-12"
    assert (
        prefill(Shape.EFFORT, {}, TODAY, texts=["finish it this weekend"]).answers["deadline"] == "2026-12-13"
    )
    exam = prefill(Shape.EFFORT, {"date": "2026-12-20"}, TODAY, texts=["exam on 20 Dec, busy this weekend"])
    assert exam.answers["deadline"] == "2026-12-20"


def test_one_month_of_a_routine_is_four_weeks():
    assert prefill(Shape.ROUTINE, {"in_months": 1}, TODAY).answers["weeks"] == "4"


def test_this_weekend_asked_in_the_evening():
    """From 6 pm on Saturday only Sunday is left; on Sunday evening next weekend is offered, kindly."""
    saturday, sunday, said = date(2026, 12, 12), date(2026, 12, 13), ["plan my weekend"]
    late = prefill(Shape.ITINERARY, {}, saturday, texts=said, evening=True)
    assert (late.answers["fixed_date"], late.answers["end_date"]) == ("2026-12-13", "2026-12-13")
    over = prefill(Shape.ITINERARY, {"date": "2026-12-13"}, sunday, texts=said, evening=True)
    assert "fixed_date" not in over.answers
    assert "next weekend" in over.questions[0].text
    assert [o.value for o in over.questions[0].options] == ["2026-12-19", "2026-12-26"]
    still = prefill(Shape.ITINERARY, {}, sunday, texts=said)  # Sunday morning: today counts
    assert still.answers["fixed_date"] == "2026-12-13"
    asked_next = prefill(Shape.ITINERARY, {}, sunday, texts=["plan my next weekend"], evening=True)
    assert asked_next.answers["fixed_date"] == "2026-12-19"
