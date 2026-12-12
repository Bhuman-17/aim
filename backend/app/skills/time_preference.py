"""
time_preference.py — When in the day the user wants their sessions, and from which day, as rules the
scheduler can apply: "6 am", "subah 6 baje", "mornings", "evening" and "from tomorrow" / "kal se".

Called by: agents/curriculum_agent.py (puts `time_window` and `start_on` on the draft),
           services/plan_service.py (compute_schedule keeps only free time inside the window)
Calls:     nothing (pure Python, no database, no model)
Tested in: tests/unit/skills/test_time_preference.py

Why: the user's stated time was picked up ("time_of_day: subah 6 baje") but never reached the
scheduler, so "gym at 6 am" was booked at 10:00 and 18:00 (user test 12 Dec, golden G060/G063).
The words and windows are fixed here; the model never chooses an hour.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.skills.time_block import TimeBlock

# Named parts of the day (English and Hindi/Hinglish), as [start, end) hours.
PARTS: tuple[tuple[tuple[str, ...], int, int], ...] = (
    (("early morning", "subah subah", "sunrise", "before work", "before office"), 5, 9),
    (("morning", "mornings", "subah", "savere"), 5, 12),
    (("afternoon", "afternoons", "dopahar"), 12, 17),
    (("evening", "evenings", "shaam", "sham", "after work", "after office"), 17, 21),
    (("night", "nights", "raat"), 20, 23),
)
EXACT_SPAN_HOURS = 2  # "6 am": sessions start at 6, within a 2-hour window
FACT_KEYS = ("time_of_day", "preferred_time", "time", "session_time", "timing", "schedule", "routine")
MEMORY_HINTS = ("time", "prefer", "morning", "evening", "routine", "schedule")
TOMORROW = re.compile(r"\b(from tomorrow|starting tomorrow|tomorrow onwards|kal se)\b", re.I)
_CLAUSE = re.compile(r"[,;!?\n]|\.(?!\d)|\b(?:and|aur|but|par)\b", re.I)
# a message about a fixed event or a daily habit: a time in it may belong to that, not to the sessions
_EVENT_WORDS = re.compile(
    r"\b(exam|test|paper|deadline|due|flight|train|bus|interview|meeting|wedding|shaadi|"
    r"appointment|dinner|lunch|brunch|"
    r"class|classe|lecture|college|school|office|work|shift|job|party|function|event|doctor|wake|sleep|"
    r"bed|close|open)s?\b",
    re.I,
)
# words that look like an event but only place the session ("after office", "before class", "work out")
_NOT_AN_EVENT = re.compile(
    r"\b(?:after|before)\s+(?:my\s+|the\s+)?(?:work|office|college|school|class|shift|dinner|"
    r"lunch|waking up|bed)\b"
    r"|\bwork(?:ing)?[\s-]?outs?\b",
    re.I,
)
_OWN_CUE = re.compile(
    r"\b(?:study|studying|padhai|practi[cs]e|train|exercise|gym|run|yoga|meditate|read|free|available|"
    r"sessions?|only|can (?:do|give|work)|weekdays|weekends)\b",
    re.I,
)
_REFUSED = re.compile(r"\b(?:not|never|no|avoid|except|anything but|don't|dont|can't|cant|nahi)\b", re.I)
_SPAN = re.compile(
    r"\b(?P<h1>\d{1,2})(?::(?P<m1>\d{2}))?\s*(?P<a1>am|pm|baje)?\s*(?:-|–|to|and|se)\s*"
    r"(?P<h2>\d{1,2})(?::(?P<m2>\d{2}))?\s*(?P<a2>am|pm|baje)\b",
    re.I,
)
EARLIEST, LATEST = time(5, 0), time(23, 0)
# what may stand beside a time in a clause that is only a time ("at 6 am daily please")
_TIME_FILLER = re.compile(
    r"\b(at|around|about|by|from|in|the|every|each|day|daily|roz|har|din|morning|evening|afternoon|night|"
    r"mornings|evenings|subah|shaam|sham|raat|dopahar|ko|please|only|weekdays|weekends)\b",
    re.I,
)
_CLOCK = re.compile(r"\b(?P<h>\d{1,2})(?:[:.](?P<m>\d{2}))?\s*(?P<ampm>a\.?m\.?|p\.?m\.?|baje)?\b", re.I)


_PER_WEEK = re.compile(
    r"\b(?P<n>\d+(?:\.\d+)?)\s*(?P<unit>hours?|hrs?|h)\s*(?:(?:a|per|each|every)\s+week\b|/\s*week\b|weekly\b)",
    re.I,
)
_JOB = re.compile(r"\b(?:work|working|job|shifts?|office)\b[^,.;]*$", re.I)


@dataclass(frozen=True)
class TimeWindow:
    """Sessions go between `start` and `end` each day; `exact` means they start at `start`."""

    start: time
    end: time
    exact: bool = False
    label: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "start": self.start.strftime("%H:%M"),
            "end": self.end.strftime("%H:%M"),
            "exact": self.exact,
            "label": self.label,
        }

    @staticmethod
    def from_dict(raw: dict[str, object] | None) -> TimeWindow | None:
        if not raw:
            return None
        return TimeWindow(
            time.fromisoformat(str(raw["start"])),
            time.fromisoformat(str(raw["end"])),
            bool(raw.get("exact")),
            str(raw.get("label", "")),
        )


def parse_window(text: str) -> TimeWindow | None:
    """A clock time ("6 am", "06:30", "subah 6 baje"), a span ("between 6 and 8 pm", "after 7 pm",
    "before 9 am") or a part of the day ("mornings"). A refusal ("not mornings") is no window."""
    low = f" {text.lower().strip()} "
    if _REFUSED.search(low):
        return None
    if found := _SPAN.search(low):
        start = _hour(found["h1"], found["m1"], found["a1"] or found["a2"], low)
        end = _hour(found["h2"], found["m2"], found["a2"], low)
        if start and end and start >= end and not found["a1"]:  # "11 to 1 pm" starts in the morning
            start = _hour(found["h1"], found["m1"], "am", low)
        if start and end and start < end:
            return TimeWindow(start, end, label=f"{start:%H:%M}-{end:%H:%M}")
        return None
    clock = _clock_time(low)
    if clock is not None:
        if re.search(r"\b(?:after|post|baad)\b", low):
            return TimeWindow(clock, LATEST, label=f"after {clock:%H:%M}") if clock < LATEST else None
        if re.search(r"\b(?:before|by|pehle)\b", low):
            return TimeWindow(EARLIEST, clock, label=f"before {clock:%H:%M}") if clock > EARLIEST else None
        if not EARLIEST <= clock < LATEST:
            return None  # midnight or the small hours: no session is booked then
        end = min(time(min(23, clock.hour + EXACT_SPAN_HOURS), clock.minute), time(23, 59))
        return TimeWindow(clock, end, exact=True, label=clock.strftime("%H:%M"))
    for words, start_hour, end_hour in PARTS:
        if any(f" {w.strip()} " in low or f" {w.strip()}," in low or f" {w.strip()}." in low for w in words):
            return TimeWindow(time(start_hour), time(end_hour), label=words[0])
    return None


def _clock_time(low: str) -> time | None:
    for match in _CLOCK.finditer(low):
        if not match["ampm"] and match["m"] is None:
            continue  # a bare number ("3 days") is not a time
        found = _hour(match["h"], match["m"], match["ampm"], low)
        if found is not None:
            return found
    return None


def _hour(h: str, m: str | None, ampm: str | None, low: str) -> time | None:
    hour, minute = int(h), int(m or 0)
    part = (ampm or "").replace(".", "").lower()
    if hour > 23 or minute > 59:
        return None
    if part == "pm" and hour < 12:
        hour += 12
    elif part == "am" and hour == 12:
        hour = 0
    elif part == "baje" and hour <= 12:
        # "subah 6 baje" = 06:00; "dopahar 2 baje" = 14:00; "shaam 6 baje" = 18:00; "raat 12 baje" = 00:00
        if re.search(r"\braat\b", low):
            hour = 0 if hour == 12 else hour + 12 if hour >= 7 else hour
        elif re.search(r"\b(?:shaam|sham|dopahar)\b", low) and hour < 12 and hour != 11:
            hour += 12
    return time(hour, minute)


def _about_something_else(text: str) -> bool:
    """The text names a fixed event or a daily habit; "after office" and "work out" don't count."""
    return bool(_EVENT_WORDS.search(_NOT_AN_EVENT.sub(" ", text)))


def _own_time(clause: str) -> bool:
    """A clause whose one clock time is for the sessions: only a time ("at 6 am daily"), or a time next
    to a word for being free or doing the work ("I can only study after 8 pm")."""
    if _about_something_else(clause) or re.search(r"\b(?:till|until|tak)\b", clause, re.I):
        return False
    if _clock_time(f" {clause.lower()} ") is None:
        return False
    rest = _TIME_FILLER.sub(" ", _CLOCK.sub(" ", clause, count=1))
    return not re.search(r"\w", rest) or bool(_OWN_CUE.search(clause))


def _clauses(texts: list[str] | None) -> list[str]:
    return [c for t in texts or [] for c in _CLAUSE.split(t) if c.strip()]


def _is_an_events_time(value: str, clauses: list[str]) -> bool:
    """The extractor copied the time of an exam, class or flight: the user said that clock time, and
    only in clauses about such an event."""
    clock = _clock_time(f" {value.lower()} ")
    if clock is None:
        return False
    said = [c for c in clauses if _clock_time(f" {c.lower()} ") == clock]
    return bool(said) and all(_about_something_else(c) for c in said)


def _window_in_words(texts: list[str] | None, clauses: list[str]) -> TimeWindow | None:
    """The session time in the user's own messages. In a message that also names an event, a bare time
    ("college hai, subah 9 baje") is the event's, so only a clause about the sessions counts."""
    habit = any(_about_something_else(t) for t in texts or [])
    for clause in clauses:
        if _own_time(clause) and (not habit or _OWN_CUE.search(clause)):
            found = parse_window(clause)
            if found:
                return found
    return None


def window_from(
    facts: dict[str, str],
    memory: dict[str, str] | None = None,
    texts: list[str] | None = None,
    read_texts: bool = True,
) -> TimeWindow | None:
    """The user's words in this chat win; a saved preference ("prefers mornings") is the fallback.
    Fact keys count with or without the clarifier's question prefix ("q1_time_of_day").
    `texts` (the user's own messages) do two things: a fact whose time they only said about an exam,
    class or flight is not the session time, and a time the extractor dropped ("subah 6 baje", G060)
    is read from a clause that is clearly about the sessions (`read_texts`: not for a trip)."""
    clauses = _clauses(texts)
    named = {re.sub(r"^q\d+_", "", key): str(value) for key, value in facts.items() if value}
    own = _window_in_words(texts, clauses) if read_texts else None
    for key in FACT_KEYS:
        value = named.get(key)
        if value and not _about_something_else(value) and not _is_an_events_time(value, clauses):
            found = parse_window(value)
            if found and own and own.exact and not found.exact and found.start <= own.start < found.end:
                return own  # "subah 6 baje" that the extractor shortened to "morning"
            if found:
                return found
    if own:
        return own
    for key, value in (memory or {}).items():
        if any(h in f"{key} {value}".lower() for h in MEMORY_HINTS) and not _about_something_else(str(value)):
            found = parse_window(str(value))
            if found:
                return found
    return None


def start_from(facts: dict[str, str], texts: list[str], today: date) -> date | None:
    """The first day of a routine or study plan: a stated start date, or "from tomorrow" / "kal se"."""
    raw = str(facts.get("start_date") or facts.get("start") or "")
    try:
        day = date.fromisoformat(raw[:10])
        if day > today:
            return day
    except ValueError:
        pass
    if any(TOMORROW.search(t) for t in texts):
        return today + timedelta(days=1)
    return None


def apply_window(slots: list[TimeBlock], window: TimeWindow, min_minutes: int) -> list[TimeBlock]:
    """Only the free time inside the window each day; with `exact`, only slots free AT the start time.
    Empty when nothing fits (the caller then keeps the original slots and says so)."""
    out: list[TimeBlock] = []
    for block in slots:
        day = block.start.date()
        while day <= block.end.date():
            lo = datetime.combine(day, window.start, block.start.tzinfo)
            hi = datetime.combine(day, window.end, block.start.tzinfo)
            start, end = max(block.start, lo), min(block.end, hi)
            if window.exact and start != lo:
                start = end  # the exact time is taken on this day
            if (end - start) >= timedelta(minutes=min_minutes):
                out.append(TimeBlock(start, end))
            day += timedelta(days=1)
    return out


LENGTH_KEYS = ("daily_time", "session_length", "session_minutes", "duration", "hours_per_day", "time_per_day")
_LENGTH = re.compile(
    r"(?P<n>\d+(?:\.\d+)?)\s*(?P<unit>hours?|hrs?|h\b|ghante|ghanta|minutes?|mins?|m\b)", re.I
)
SESSION_MIN, SESSION_MAX = 10, 180


_DAILY = re.compile(_LENGTH.pattern + r"\s*(?:a|per|each|every)?\s*(?:day|daily|session|roz|din)", re.I)
_SESSION_KEY = re.compile(r"session|per_day|daily|time_per|length", re.I)
# a plain "45 minutes" in the user's words is a session length; hours alone ("3 hours on weekdays")
# are a daily budget, and anything over PLAIN_MAX minutes is rarely one sitting
_PLAIN_MINUTES = re.compile(r"\b(?P<n>\d{1,3})\s*(?:minutes?|mins?)\b", re.I)
PLAIN_MAX = 90


def session_minutes(facts: dict[str, str], texts: list[str] | None = None) -> int | None:
    """A stated session length: "1 hour a day", "45 min", "1.5 hours", "2 ghante" (10-180 minutes),
    from a fact the clarifier picked up or, since its key names vary, the user's own words
    ("... 1 hour a day", "roz 45 min")."""
    candidates = [str(facts.get(key) or "") for key in LENGTH_KEYS]
    # the clarifier's own key names vary ("hours_per_session", "duration_per_session", "daily_minutes")
    candidates += [str(value or "") for key, value in facts.items() if _SESSION_KEY.search(key)]
    for text in texts or []:
        daily = _DAILY.search(text)
        if daily:
            candidates.append(daily.group(0))
        plain = _PLAIN_MINUTES.search(text)  # "I have 45 minutes after work", "20 minutes of yoga"
        if plain and int(plain["n"]) <= PLAIN_MAX:
            candidates.append(plain.group(0))
    for text in candidates:
        match = _LENGTH.search(text)
        if match:
            n = float(match["n"])
            minutes = n * 60 if match["unit"].lower().startswith(("h", "g")) else n
            return max(SESSION_MIN, min(SESSION_MAX, round(minutes / 5) * 5))
    return None


# ---- How much a day: "only 2 hours a day", "3 hours on weekdays and 6 on weekends" -------------------
WEEKDAYS = tuple(range(5))  # Monday 0 .. Friday 4
WEEKEND = (5, 6)
_AMOUNT = r"(?P<n>\d+(?:\.\d+)?)\s*(?P<unit>hours?|hrs?|h\b|ghante|ghanta|minutes?|mins?)?"
_PER_DAY_WORDS = re.compile(
    _AMOUNT
    + r"\s*(?:a|per|each|every)\s*day\b|"
    + _AMOUNT.replace("?P<n>", "?P<n2>").replace("?P<unit>", "?P<unit2>")
    + r"\s*(?:daily|roz)\b",
    re.I,
)
_ON_WEEKDAYS = re.compile(_AMOUNT + r"\s*(?:on|per|a|each)?\s*(?:week\s*days?|weekdays)\b", re.I)
_ON_WEEKENDS = re.compile(
    _AMOUNT + r"\s*(?:on|per|a|each)?\s*(?:week\s*ends?|weekends|saturdays? and sundays?)\b", re.I
)
_PLUS_DAY = re.compile(r"\b(?:plus|and|\+)\s+(?:all\s+)?(?P<day>sundays?|saturdays?|weekends?)\b", re.I)
DAY_NUMBER = {"sun": 6, "sat": 5}


def _minutes(n: str, unit: str | None, default_unit: str = "hours") -> int:
    unit = (unit or default_unit).lower()
    value = float(n) * (60 if unit.startswith(("h", "g")) else 1)
    return round(value)


def weekly_minutes(facts: dict[str, str], texts: list[str] | None = None) -> int | None:
    """The most the user wants to spend on this goal in a week: "about 15 hours a week", or the fact
    hours_per_week. "I work 40 hours a week" is about the job, not this goal. None when not said."""
    if amount := re.search(_AMOUNT, str(facts.get("hours_per_week") or "")):
        return _minutes(amount["n"], amount["unit"]) or None
    for text in texts or []:
        for match in _PER_WEEK.finditer(text):
            if not _JOB.search(text[: match.start()]):
                return _minutes(match["n"], match["unit"]) or None
    return None


def daily_minutes(facts: dict[str, str], texts: list[str] | None = None) -> dict[int, int] | None:
    """The most the user wants to spend on this goal each weekday (0=Mon), from what they said:
    "only 2 hours a day" (every day), "3 hours on weekdays and 6 on weekends", facts such as
    hours_per_weekday / hours_per_weekend_day, or a daily session length ("20 minutes every day").
    A day added on top ("plus Sundays") is left without a cap. None when nothing was said."""
    caps: dict[int, int] = {}
    for key, value in facts.items():
        low, text = key.lower(), str(value or "")
        amount = re.search(_AMOUNT, text)
        if not amount or not re.search(r"hour|minute|per_day|daily|weekday|weekend", low):
            continue
        if "weekend" in low:
            caps.update(dict.fromkeys(WEEKEND, _minutes(amount["n"], amount["unit"])))
        elif "weekday" in low:
            caps.update(dict.fromkeys(WEEKDAYS, _minutes(amount["n"], amount["unit"])))
        elif re.search(r"per_day|daily", low) and amount["unit"]:
            caps.update(dict.fromkeys(range(7), _minutes(amount["n"], amount["unit"])))
    extra: set[int] = set()
    for text in texts or []:
        if (match := _ON_WEEKDAYS.search(text)) and match["unit"]:
            caps.update(dict.fromkeys(WEEKDAYS, _minutes(match["n"], match["unit"])))
        if match := _ON_WEEKENDS.search(text):  # "and 6 on weekends": the unit said before
            caps.update(dict.fromkeys(WEEKEND, _minutes(match["n"], match["unit"])))
        if match := _PER_DAY_WORDS.search(text):
            n, unit = (match["n"], match["unit"]) if match["n"] else (match["n2"], match["unit2"])
            if unit:
                for day in range(7):
                    caps.setdefault(day, _minutes(n, unit))
        for plus in _PLUS_DAY.finditer(text):
            word = plus["day"].lower()
            extra |= set(WEEKEND) if word.startswith("weekend") else {DAY_NUMBER[word[:3]]}
    if not caps:
        length = session_minutes(facts, texts)  # "20 minutes of yoga every day"
        said_daily = any(re.search(r"\b(every ?day|daily|roz|a day)\b", t, re.I) for t in texts or [])
        if length and said_daily:
            caps = dict.fromkeys(range(7), length)
    for day in extra:
        caps.pop(day, None)
    return caps or None
