def test_the_done_reply_says_what_was_booked_in_numbers_from_the_database():
    """User feedback 12 Dec: "Done!" alone after Approve was too thin."""
    from app.agents.critic_agent import DONE_MESSAGE, done_message

    booked = {
        "title": "GATE CSE 2027",
        "sessions": 24,
        "minutes": 2190,
        "first_at": "2026-12-10T07:00:00+05:30",
        "first_title": "Read chapter 1",
        "last_at": "2027-01-30T19:00:00+05:30",
    }
    assert done_message(booked) == (
        "Done! “GATE CSE 2027” is in your calendar: 24 sessions, 36 h 30 min in all, from Thu 10 Dec to "
        "Sat 30 Jan. First up: “Read chapter 1” on Thu 10 Dec at 07:00. You can move any session in "
        "Calendar, and I'll keep the order."
    )
    assert (
        done_message(None) == DONE_MESSAGE and done_message({"title": "Trip", "sessions": 0}) == DONE_MESSAGE
    )
    short = done_message(booked | {"unplaced_minutes": 270})
    assert "4 h 30 min of the work didn't fit before your deadline" in short and "later date" in short
