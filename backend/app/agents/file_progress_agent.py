"""
file_progress_agent.py — "My guide says how many runs a week? Am I on track?": a cited fact from the
user's Library files and their own progress numbers, in one reply.

Called by: agents/graph.py (node "file_progress": intent notes_progress, or a question that names a file
           and asks about progress)
Calls:     agents/notes_agent.py (find_fact: the search, the cited fact, pages from the database),
           agents/insights_agent.py (answer_question: one allow-listed query, numbers from the database)
Tested in: tests/unit/agents/test_rag_chat.py

    question --notes search--> the fact, cited "[AIm 10K Training Guide, p. 1]" (pages from the database)
             --output check: every number in the fact is in the passages, else the passage is quoted--
             --insights (the fact is one more line of facts, marked as from the file)--> progress words
             (every number from the facts or the cited file fact; otherwise the plain facts list)
The model writes the wording only; no number in the reply comes from it.
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig

from app.agents import insights_agent, notes_agent
from app.agents.common import deps_from
from app.agents.insights_agent import NUMBER
from app.agents.state import PilotState

FROM_FILE = "From your file:"
NOT_IN_FILES = "Your files don't cover that, so here are your own numbers only."


def answer(state: PilotState, config: RunnableConfig) -> dict[str, Any]:
    deps = deps_from(config)
    question = notes_agent.last_user_text(state)
    passages = list(deps.notes.search(question, None)) if deps.notes is not None else []
    fact = notes_agent.find_fact(deps, question, passages, named=True)
    if fact is None:
        progress = insights_agent.answer_question(question, config)
        return _say(f"{NOT_IN_FILES}\n\n{progress}")
    fact = checked(fact, passages)
    plain = " ".join(notes_agent.CITATION.sub("", fact).split())
    target = f"From the user's file (say it comes from their file when you compare): {plain}"
    progress = insights_agent.answer_question(question, config, (target,))
    return _say(f"{FROM_FILE} {fact}\n\n{progress}")


def checked(fact: str, passages: list[Any]) -> str:
    """The cited fact, if every number in it (outside the [file, p. N] citations) is in the passages;
    otherwise the top passage itself, quoted with its citation."""
    words = notes_agent.CITATION.sub("", fact)
    source = " ".join(p.text for p in passages)
    if set(NUMBER.findall(words)) <= set(NUMBER.findall(source)):
        return fact
    top = passages[0]
    return f'"{" ".join(top.text.split())[:300]}" [{top.document_title}, p. {top.page}]'


def _say(text: str) -> dict[str, Any]:
    return {"messages": [AIMessage(text)]}
