"""
file_progress_agent.py — "My guide says how many runs a week? Am I on track?": a cited fact from the
user's Library files and their own progress numbers, in one reply.

Called by: agents/graph.py (node "file_progress": intent notes_progress, or a question that names a file
           and asks about progress)
Calls:     agents/notes_agent.py (find_fact: the search, the cited fact, pages from the database),
           AgentDeps.insights (area_sessions: allow-listed SQL "sessions_by_area"),
           agents/insights_agent.py (only when the files don't cover the question),
           skills/weekly_target.py (the target, the progress line, the comparison),
           skills/life_areas.py (which area the file is about)
Tested in: tests/unit/agents/test_rag_chat.py, tests/unit/skills/test_weekly_target.py

    question --split (the router's file_question / progress_question; else by sentence in code)-->
    file part only --notes search + notes model--> the fact, cited "[AIm 10K Training Guide, p. 1]"
             --drop any sentence about the user's progress ("I can't tell if you're on track")--
             --output check: every number in the fact is in the passages, else the passage is quoted--
    progress part --code: this week's sessions in the file's area (SQL)--> "This week: 5 of 8 fitness
             sessions done (63%)." + the comparison with the file's weekly target (skills/weekly_target.py)
The model only words the file fact; every progress number and the on-track verdict come from code.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig

from app.agents import insights_agent, notes_agent
from app.agents.common import AgentDeps, AreaSessions, deps_from
from app.agents.insights_agent import NUMBER
from app.agents.state import PilotState
from app.skills import life_areas
from app.skills.weekly_target import compare, progress_line, weekly_target

logger = logging.getLogger(__name__)

FROM_FILE = "From your file:"
NOT_IN_FILES = "Your files don't cover that, so here are your own numbers only."
SENTENCE = re.compile(r"(?<!\bp\.)(?<=[.!?])\s+")  # never inside "[file, p. 1]"
# a sentence where the notes model talks about the user's progress instead of the file
PROGRESS_TALK = re.compile(
    r"\b(?:can(?:no|')?t|cannot|unable to|not able to|don'?t know|do not know)\b.{0,40}"
    r"\b(?:tell|say|know|check|see|judge)\b|\bon track\b|\bbehind\b|\bahead of schedule\b|"
    r"\byour (?:progress|runs so far|sessions so far)\b|\bwhich week you\b|\bwhat (?:runs|sessions) you\b|"
    r"\byou(?:'ve| have) (?:done|completed|logged)\b",
    re.I,
)


def answer(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    question = notes_agent.last_user_text(state)
    file_part, progress_part = split(state, question)
    passages = list(deps.notes.search(file_part, None)) if deps.notes is not None else []
    fact = notes_agent.find_fact(deps, file_part, passages, named=True)
    if fact is None:
        progress = insights_agent.answer_question(progress_part, config)
        return _say(f"{NOT_IN_FILES}\n\n{progress}")
    fact = checked(without_progress_talk(fact, passages), passages)
    plain = notes_agent.CITATION.sub("", fact)
    area = life_areas.area_in_text(" ".join([passages[0].document_title, file_part, plain]))
    return _say(f"{FROM_FILE} {fact}\n\n{progress_text(deps, area, plain)}")


def split(state: PilotState, question: str) -> tuple[str, str]:
    """(file part, progress part): the router's split when it made one; else the sentences that ask
    about progress are the progress part and the rest the file part."""
    file_part = (state.get("file_question") or "").strip()
    progress_part = (state.get("progress_question") or "").strip()
    if file_part and progress_part:
        return file_part, progress_part
    sentences = [s for s in re.split(r"(?<=[?.!])\s+", question.strip()) if s]
    asks = [s for s in sentences if notes_agent.asks_progress(s)]
    rest = [s for s in sentences if s not in asks]
    return (" ".join(rest) or question), (" ".join(asks) or question)


def without_progress_talk(fact: str, passages: list[Any]) -> str:
    """The fact without sentences about the user's own progress; a citation dropped with them is kept."""
    sentences = SENTENCE.split(fact.strip())
    kept = [s for s in sentences if not PROGRESS_TALK.search(notes_agent.CITATION.sub("", s))]
    if not kept:  # the whole answer was about progress: quote the top passage instead
        top = passages[0]
        return f'"{" ".join(top.text.split())[:300]}" [{top.document_title}, p. {top.page}]'
    text = " ".join(kept)
    if not notes_agent.CITATION.search(text):
        cited = notes_agent.CITATION.findall(fact)
        text = f"{text} {cited[0]}" if cited else text
    return text


def checked(fact: str, passages: list[Any]) -> str:
    """The cited fact, if every number in it (outside the [file, p. N] citations) is in the passages;
    otherwise the top passage itself, quoted with its citation."""
    words = notes_agent.CITATION.sub("", fact)
    source = " ".join(p.text for p in passages)
    if set(NUMBER.findall(words)) <= set(NUMBER.findall(source)):
        return fact
    top = passages[0]
    return f'"{" ".join(top.text.split())[:300]}" [{top.document_title}, p. {top.page}]'


def progress_text(deps: AgentDeps, area: str | None, fact: str) -> str:
    """This week's progress line and the comparison with the file's target: every number from SQL or
    from the checked file fact, joined by code."""
    if deps.insights is None:
        return insights_agent.NOT_AVAILABLE
    try:
        rows = deps.insights.area_sessions("this_week")
    except Exception as error:  # noqa: BLE001 - a friendly reply, the details go to the log
        logger.warning("Area sessions failed (%s)", type(error).__name__)
        return insights_agent.NOT_AVAILABLE
    name, planned, done = _pick(rows, area)
    line = progress_line(name, planned, done)
    comparison = compare(weekly_target(fact), planned, done)
    return f"{line} {comparison}".strip()


def _pick(rows: list[AreaSessions], area: str | None) -> tuple[str, int, int]:
    """(name for the sentence, planned, done): the file's area, or all areas when it has none."""
    if area is None:
        return "", sum(r.planned for r in rows), sum(r.done for r in rows)
    row = next((r for r in rows if r.area == area), None)
    name = row.name if row is not None else life_areas.DEFAULT_NAMES[area]
    if name == life_areas.DEFAULT_NAMES[area]:
        name = name.lower()  # "fitness sessions"; a name the user chose stays as they wrote it
    return (name, row.planned, row.done) if row is not None else (name, 0, 0)


def _say(text: str) -> dict[str, Any]:
    return {"messages": [AIMessage(text)]}
