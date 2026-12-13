"""
stated_answers.py — Turns what the user ALREADY SAID (dates, level, how often, how many weeks) into
answers for the fixed questions, after checking each value; flags dates in the past.

Called by: agents/clarifier_agent.py
Calls:     skills/plan_inputs.py (question ids, options, limits), skills/typed_answers.py (weekend)
Tested in: tests/unit/skills/test_stated_answers.py

The Clarifier model only COPIES values out of the user's message; this skill decides whether they are
usable, so a wrong or impossible value is asked about instead of planned with:
  * a date today or in the past -> a question "That date has passed. Which date did you mean?" with
    the same day next year as the first option (golden G048: "5 December 2026" on 9 Dec 2026);
  * a date more than two years ahead, or an end date before the start -> ignored (the fixed question
    is asked normally);
  * level / sessions per week / weeks outside the allowed range -> ignored.

Relative time ("in 30 days", "6 weeks", "within a year", "by the end of this month") is copied by the
model as a NUMBER and a unit (in_days / in_weeks / in_months / end_of); this skill turns it into the
date (today + N; "by tonight" is today, the one same-day deadline accepted) and, for routines, the
number of weeks, so the user is not asked for a deadline they already gave and the model never
computes a date. When the model left those empty, a duration fact it
extracted ("duration_days": "30") is used the same way.
"""

from __future__ import annotations

import calendar
import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.skills.plan_inputs import (
    MAX_DAYS_AHEAD,
    MAX_SESSIONS_PER_WEEK,
    MAX_WEEKS,
    REQUIRED_BY_SHAPE,
    Option,
    Question,
    QuestionKind,
    Shape,
    scheduling_shape,
)
from app.skills.typed_answers import weekend, weekend_is_over, weeks_of

LEVELS = ("beginner", "intermediate", "advanced")
DEFAULT_LEVEL = "intermediate"  # used when a playbook does not need the question (e.g. a habit)


@dataclass
class Prefill:
    answers: dict[str, str] = field(default_factory=dict)
    questions: list[Question] = field(default_factory=list)  # asked FIRST (past dates)
    assumed: dict[str, str] = field(default_factory=dict)  # dates AIm worked out ("in May" -> 1 May)


def _date(raw: str | None) -> date | None:
    try:
        return date.fromisoformat((raw or "").strip()[:10])
    except ValueError:
        return None


def _day(value: date) -> str:
    return f"{value.day} {value:%b %Y}"


_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
_DAY_MONTH = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3,9})\b|\b([a-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?\b", re.I
)


def _option_date(text: str, today: date) -> date | None:
    """'28 Feb', 'March 1st' -> the next such real date after today, within the planning range."""
    match = _DAY_MONTH.search(text)
    if not match:
        return None
    day, month = (match.group(1), match.group(2)) if match.group(1) else (match.group(4), match.group(3))
    number = _MONTHS.get(month[:3].lower())
    if number is None:
        return None
    for year in (today.year, today.year + 1, today.year + 2):
        try:
            value = date(year, number, int(day))
        except ValueError:
            continue
        if today < value <= today + timedelta(days=MAX_DAYS_AHEAD):
            return value
    return None


def date_conflict(shape: Shape, text: str, options: list[str], today: date) -> Question | None:
    """The model's contradiction question when its options are dates ("30 February isn't real: 28 Feb or
    1 Mar?"): asked AS the date question with real dates, so the date is never asked twice (G054)."""
    dates: list[date] = []
    for option in options:
        value = _option_date(option, today)
        if value and value not in dates:
            dates.append(value)
    required = REQUIRED_BY_SHAPE[scheduling_shape(shape)]
    if not dates or not {"deadline", "fixed_date"} & set(required):
        return None
    qid = "deadline" if "deadline" in required else "fixed_date"
    return Question(qid, text.strip(), QuestionKind.DATE, [Option(_day(d), d.isoformat()) for d in dates[:4]])


def _next_year(value: date, today: date | None = None) -> date:
    """The same day and month a year later; with `today`, the first such day AFTER today
    ("3 Mar 2025" asked on 12 Dec 2026 -> 3 Mar 2027, not the also-past 3 Mar 2026: user test T10)."""
    year = value.year + 1
    while True:
        try:
            nxt = value.replace(year=year)
        except ValueError:  # 29 Feb
            nxt = value.replace(year=year, day=28)
        if today is None or nxt > today:
            return nxt
        year += 1


_UNIT_DAYS = {"days": 1, "weeks": 7}
_LEADING_INT = re.compile(r"^\s*(\d{1,4})")
_DURATION_FACTS = (("duration_days", "days"), ("duration_weeks", "weeks"), ("duration_months", "months"))


def _int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    match = _LEADING_INT.match(str(value or ""))
    return int(match.group(1)) if match else None


def _add_months(value: date, months: int) -> date:
    month0 = value.month - 1 + months
    year, month = value.year + month0 // 12, month0 % 12 + 1
    return value.replace(year=year, month=month, day=min(value.day, calendar.monthrange(year, month)[1]))


def relative_end(
    stated: dict[str, object], today: date, extracted: dict[str, str] | None = None
) -> date | None:
    """The date a relative time ("in 30 days", "by the end of this month") points at, or None."""
    end_of = str(stated.get("end_of") or (extracted or {}).get("end_of") or "").strip().lower()
    if end_of == "day":  # "by tonight", "by today", "by end of day"
        return today
    if end_of == "week":
        return today + timedelta(days=6 - today.weekday() or 7)
    if end_of == "month":
        return today.replace(day=calendar.monthrange(today.year, today.month)[1])
    if end_of == "year":
        return today.replace(month=12, day=31)
    amounts = [(_int(stated.get(f"in_{unit}")), unit) for unit in ("days", "weeks", "months")]
    if not any(n for n, _ in amounts) and extracted:
        amounts = [(_int(extracted.get(key)), unit) for key, unit in _DURATION_FACTS]
    for amount, unit in amounts:
        if amount is not None and amount > 0:
            if unit == "months":
                return _add_months(today, amount) if amount <= 24 else None
            days = amount * _UNIT_DAYS[unit]
            return today + timedelta(days=days) if days <= MAX_DAYS_AHEAD else None
    return None


_WORD_NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "ten": 10}
_IN_WORDS = re.compile(
    r"\b(?:in|after)\s+(\d{1,3}|a|an|one|two|three|four|five|six|ten)\s+(day|week|month)s?\b"
    r"|\b(\d{1,3}|one|two|three|four|five|six|ten)\s+(day|week|month)s?\s+(?:from now|later|baad)\b",
    re.I,
)


_NEXT_WORDS = re.compile(
    r"\b(?:for|over|in|during|within)\s+the\s+next\s+(\d{1,3}|two|three|four|five|six|ten)\s+(day|week|month)s\b",
    re.I,
)


def relative_in_words(texts: list[str], today: date, trip: bool = False) -> date | None:
    """'in 2 weeks', 'two weeks from now', '3 months later' -> that date. A length ("a 10-day trip") is not
    matched: only time FROM NOW. "For the next 6 weeks" ends then (G063), except for a trip, where it
    is the length."""
    for text in texts:
        match = _IN_WORDS.search(text)
        if not match and not trip:
            match = _NEXT_WORDS.search(text)
        if not match:
            continue
        raw, unit = (match.group(1), match.group(2)) if match.group(1) else (match.group(3), match.group(4))
        amount = int(raw) if raw.isdigit() else _WORD_NUMBERS[raw.lower()]
        if unit.lower() == "month":
            return _add_months(today, amount) if amount <= 24 else None
        days = amount * (7 if unit.lower() == "week" else 1)
        return today + timedelta(days=days) if 0 < days <= MAX_DAYS_AHEAD else None
    return None


_MONTH_NAMES = (
    r"january|february|march|april|may|june|july|august|september|october|november|december|"
    r"jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec"
)
# a month after a word that makes it a time ("in May", "mid-Feb", "end of March", "next June"), never
# followed by a day number ("Jan 2" is a date the model copies) and never a bare "may" (the verb)
_MONTH_WORDS = re.compile(
    r"\b(?P<when>in|by|during|this|next|before|till|until|around|sometime|early|mid|middle\s+of|late|"
    r"end\s+of|start\s+of|beginning\s+of)[\s-]+(?:(?P<part>early|mid|late)[\s-]+)?"
    rf"(?P<month>{_MONTH_NAMES})\b(?!\s*\d)",
    re.I,
)
# a month with its year ("May 2027", "late March 2028"): the year says it is a time, never the verb
_MONTH_YEAR = re.compile(
    r"(?:\b(?P<part>early|mid|middle\s+of|late|end\s+of|start\s+of|beginning\s+of)[\s-]+)?"
    rf"\b(?P<month>{_MONTH_NAMES})\s+(?P<year>20\d\d)\b",
    re.I,
)
_PART_DAY = {
    "early": 1,
    "start of": 1,
    "beginning of": 1,
    "mid": 15,
    "middle of": 15,
    "late": 24,
    "end of": 24,
}


def _month_with_year(texts: list[str], extracted: dict[str, str], today: date) -> date | None | bool:
    """'May 2027', 'late March 2028', a '2027-05' fact: that month in that year. False when there is
    none; None when it is in the past."""
    for text in texts:
        match = _MONTH_YEAR.search(text)
        if match:
            number = _MONTHS.get(match["month"][:3].lower())
            part = re.sub(r"\s+", " ", (match["part"] or "").lower())
            if number is not None:
                day = date(int(match["year"]), number, _PART_DAY.get(part, 1))
                return day if day > today else None
    for value in extracted.values():
        iso = re.fullmatch(r"\s*(20\d\d)-(0[1-9]|1[0-2])\s*", str(value))
        if iso:
            day = date(int(iso.group(1)), int(iso.group(2)), 1)
            return day if day > today else None
    return False


# Festival dates, fixed and checked (Drik Panchang / BankBazaar, Lakshmi Puja day), never from the model.
# Only festivals whose date the sources agree on; a year not listed is asked, not guessed.
FESTIVALS: dict[str, dict[int, date]] = {
    "diwali": {2026: date(2026, 11, 8), 2027: date(2027, 10, 29), 2028: date(2028, 10, 17)},
}
_FESTIVAL_NAMES = {"diwali": "diwali", "deepavali": "diwali", "divali": "diwali"}
_FESTIVAL = re.compile(r"\b(?P<name>diwali|deepavali|divali)\b(?:\s+(?P<year>20\d\d))?", re.I)


def festival_in_words(texts: list[str], today: date) -> date | None:
    """'before Diwali next year', 'by Deepavali 2028': the festival's date from FESTIVALS (a named
    year, else the next one after today). None when that year isn't in the table."""
    for text in texts:
        match = _FESTIVAL.search(text)
        if not match:
            continue
        dates = FESTIVALS[_FESTIVAL_NAMES[match["name"].lower()]]
        if match["year"]:
            day = dates.get(int(match["year"]))
            return day if day and day > today else None
        return next((d for _, d in sorted(dates.items()) if d > today), None)
    return None


def month_in_words(texts: list[str], extracted: dict[str, str], today: date) -> date | None:
    """'in May' -> 1 May, 'mid-Feb' -> 15 Feb, 'end of March' -> 24 Mar: the next such day after today
    (this month: a week from today). From the user's words, or a fact that is only a month name.
    With a year ('May 2027', a '2027-05' fact) it is that month in that year."""
    with_year = _month_with_year(texts, extracted, today)
    if with_year is not False:
        return with_year if isinstance(with_year, date) else None
    found: tuple[str, str] | None = None
    for text in texts:
        match = _MONTH_WORDS.search(text)
        if match:
            when = re.sub(r"\s+", " ", (match["part"] or match["when"]).lower())
            found = (match["month"], when)
            break
    if found is None:
        for value in extracted.values():
            bare = re.fullmatch(rf"\s*(?:(early|mid|late)[\s-]+)?({_MONTH_NAMES})\s*", str(value), re.I)
            if bare:
                found = (bare.group(2), (bare.group(1) or "").lower())
                break
    if found is None:
        return None
    number = _MONTHS.get(found[0][:3].lower())
    if number is None:
        return None
    day = _PART_DAY.get(found[1], 1)
    if number == today.month:
        this_month = max(date(today.year, number, day), today + timedelta(days=7))
        if this_month.month == number:
            return this_month
    year = today.year if number > today.month else today.year + 1
    return date(year, number, day)


_DAILY = re.compile(
    r"\b(?:a|per|each|every)\s+day\b|\bdaily\b|\beveryday\b|\broz(?:ana)?\b|\bhar\s+din\b", re.I
)


def _says_daily(extracted: dict[str, str] | None, texts: list[str] | None = None) -> bool:
    """The user said they'll do it every day ("1 hour a day", "roz 30 min", "daily"), in a fact the
    clarifier picked up or in their own words."""
    facts = (f"{k.replace('_', ' ')} {v}" for k, v in (extracted or {}).items() if v)
    return any(_DAILY.search(text) for text in [*facts, *(texts or [])])


def prefill(
    shape: Shape,
    stated: dict[str, object],
    today: date,
    skip: set[str] | None = None,
    extracted: dict[str, str] | None = None,
    defaults: dict[str, str] | None = None,
    texts: list[str] | None = None,
    evening: bool = False,
) -> Prefill:
    """Answers for the fixed questions from what was said; defaults (a playbook's, e.g. a habit's
    first 4 weeks) fill only what the user did not say."""
    out = Prefill()
    required = REQUIRED_BY_SHAPE[scheduling_shape(shape)]
    date_id = "deadline" if "deadline" in required else "fixed_date"

    start = _date(stated.get("date"))  # type: ignore[arg-type]
    # a trip's length ("10-day honeymoon") is not a deadline: relative time is for the other shapes
    relative = None if shape == Shape.ITINERARY else relative_end(stated, today, extracted)
    if relative is None:  # the model left it empty: "in 2 weeks" in the user's own words (G052)
        relative = relative_in_words(texts or [], today, trip=shape == Shape.ITINERARY)
    if start is None and relative is not None and relative > today:
        start = relative
    tonight = relative == today and shape != Shape.ITINERARY  # "by tonight": today is the deadline
    if start is None and tonight:
        start = today
    if start is None:  # "in May", "mid-Feb": the month the user named, not a question (G005, G006)
        # "before Diwali next year": the festival's date from the fixed table (G026)
        start = month_in_words(texts or [], extracted or {}, today) or festival_in_words(texts or [], today)
        if start is not None:
            out.assumed[date_id] = start.isoformat()  # shown as an "I assumed" chip, editable
    end = _date(stated.get("end_date"))  # type: ignore[arg-type]
    # "plan my weekend", "this weekend": the coming Saturday and Sunday, today when it is the weekend.
    # For a day-by-day plan the words win over the model's date; elsewhere they only fill a missing one.
    days_off = next((w for w in (weekend(t, today, evening) for t in reversed(texts or [])) if w), None)
    over = weekend_is_over((texts or [""])[-1], today, evening)
    if days_off and over and (shape == Shape.ITINERARY or start is None):
        pick = days_off[1] if shape == Shape.EFFORT else days_off[0]
        later = pick + timedelta(days=7)
        ask = (
            "This weekend is as good as over, so rest up tonight. Shall I plan next weekend instead "
            f"({_day(days_off[0])} and {_day(days_off[1])})?"
        )
        yes = Option(f"Yes, {_day(pick)}", pick.isoformat())
        out.questions.append(
            Question(date_id, ask, QuestionKind.DATE, [yes, Option(_day(later), later.isoformat())])
        )
        start = end = days_off = None
        out.assumed.pop(date_id, None)
    if days_off and (shape == Shape.ITINERARY or start is None):
        start, end = (days_off[1], None) if shape == Shape.EFFORT else days_off
        tonight = start == today
        out.assumed.pop(date_id, None)
    if start is not None:
        if start < today or (start == today and not tonight):
            if start == today:  # "7am today": the next days, never the same date next year (G059)
                ask = f"That's today ({_day(today)}), too soon to plan for. Which day works instead?"
                suggestions = [today + timedelta(days=1), today + timedelta(days=2)]
            else:
                ask = f"{_day(start)} has already passed (today is {_day(today)}). Which date did you mean?"
                suggestions = [_next_year(start, today)]
            out.questions.append(
                Question(
                    date_id, ask, QuestionKind.DATE, [Option(_day(d), d.isoformat()) for d in suggestions]
                )
            )
        elif (start - today).days <= MAX_DAYS_AHEAD and (end is None or end >= start):
            out.answers["deadline"] = start.isoformat()
            out.answers["fixed_date"] = start.isoformat()
            if end is not None:
                out.answers["end_date"] = end.isoformat()

    level = str(stated.get("level") or "").strip().lower()
    if level in LEVELS:
        out.answers["level"] = level
    elif "level" in (skip or set()):
        out.answers["level"] = DEFAULT_LEVEL

    for key, high in (("sessions_per_week", MAX_SESSIONS_PER_WEEK), ("weeks", MAX_WEEKS)):
        value = stated.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= high:
            out.answers[key] = str(value)
    if (
        "sessions_per_week" in required
        and "sessions_per_week" not in out.answers
        and _says_daily(extracted, texts)
    ):
        out.answers["sessions_per_week"] = str(MAX_SESSIONS_PER_WEEK)  # "1 hour a day", "roz", "daily"
    if "weeks" not in out.answers and relative is not None and relative > today:
        months = _int(stated.get("in_months")) or _int((extracted or {}).get("duration_months"))
        weeks = weeks_of(months, "month") if months else math.ceil((relative - today).days / 7)
        if 1 <= weeks <= MAX_WEEKS:
            out.answers["weeks"] = str(weeks)
    for key, value in (defaults or {}).items():
        out.answers.setdefault(key, value)
    return out
