"""
test_rag_chat.py — The user's Library files answer chat questions (fix/rag-chat, handoff §16 item 0).

Called by: pytest (default run: fake LLM, no paid calls).
Calls:     agents/graph.py with tests/fakes/fake_llm.py (FakeLlm, FakeNotes, FakeInsights).
Tested in: this file.

The passages are the three pages of evaluation/fixtures/10k_guide_fixture.md, uploaded to the Library
(not attached to the chat). The live questions from production, 13 Dec 2026, are routed by a scripted
router (what the model may answer); the code must then use the files, cite stored pages with the file's
name, mix in progress numbers from the database, and label general tips as not from the files.
"""

import re
from pathlib import Path

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.common import AgentDeps
from app.agents.graph import build_graph
from app.agents.notes_agent import FILES_DONT_COVER, GENERAL_TIPS, NO_NOTES, asks_progress, mentions_files
from app.agents.schemas import (
    GeneralTips,
    InsightAnswer,
    InsightChoice,
    Intent,
    NotesAnswer,
    Reply,
    RouterDecision,
    SafetyVerdict,
    Verdict,
)
from tests.fakes.fake_llm import FakeInsights, FakeLlm, FakeNotes, FakePassage, FakeSearch
from tests.unit.agents.test_graph import TODAY, interrupt_of, planner_script

FIXTURE = Path(__file__).parents[4] / "evaluation" / "fixtures" / "10k_guide_fixture.md"
TITLE = "AIm 10K Training Guide"  # what document_service stores for AIm_10K_Training_Guide.pdf
GUIDE = "doc-10k"
ALLOW = SafetyVerdict(verdict=Verdict.ALLOW)
WEEK = ["Fitness: 8 sessions planned this week, 5 done (63%)"]


def guide_pages() -> list[FakePassage]:
    pages = re.split(r"^=== Page \d+ ===\s*$", FIXTURE.read_text(encoding="utf-8"), flags=re.M)[1:]
    return [FakePassage(GUIDE, TITLE, n, " ".join(t.split())) for n, t in enumerate(pages, start=1)]


def run(script, notes=None, insights=None, text="", **graph_input):
    llm = FakeLlm({"SafetyVerdict": [ALLOW], **script})
    deps = AgentDeps(llm=llm, search=FakeSearch(), today=TODAY, notes=notes, insights=insights)
    graph = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": "user-1:rag", "deps": deps}}
    result = graph.invoke({"messages": [HumanMessage(text)], **graph_input}, config)
    return result, llm


def reply_of(result) -> str:
    return str(result["messages"][-1].content)


def route(intent: Intent) -> list[RouterDecision]:
    return [RouterDecision(intent=intent)]


def test_the_guide_pages_are_the_fixture():
    pages = guide_pages()
    assert len(pages) == 3 and "Run 4 times per week" in pages[0].text and "500 ml" in pages[1].text


def test_the_router_is_told_which_files_the_user_has():
    notes = FakeNotes(guide_pages())
    _, llm = run(
        {"RouterDecision": route(Intent.CHAT), "Reply": [Reply(text="Hi!")]}, notes, text="hello there"
    )
    assert f'The user has 1 uploaded file(s) in their Library: "{TITLE}"' in llm.last_prompt("RouterDecision")
    assert notes.calls == []  # not a question: the files are not searched


def test_warm_up_question_without_file_words_is_answered_from_the_library_with_the_file_name():
    notes = FakeNotes(guide_pages())
    said = NotesAnswer(
        text="10 minutes: a 5 min brisk walk, then leg swings, hip circles and 4 strides [1].",
        found=True,
        used=[1],
    )
    result, llm = run(
        {"RouterDecision": route(Intent.CHAT), "NotesAnswer": [said]},
        notes,
        text="How long should my warm-up be, and what's in it?",
    )
    assert reply_of(result).endswith(f"4 strides [{TITLE}, p. 1].")
    assert notes.calls == [("How long should my warm-up be, and what's in it?", None)]  # the whole Library
    assert llm.count("Reply") == 0


def test_water_before_a_run_cites_page_2():
    said = NotesAnswer(text="Drink about 500 ml of water 2 h before the run [2].", found=True, used=[2])
    result, _ = run(
        {"RouterDecision": route(Intent.NOTES_QUESTION), "NotesAnswer": [said]},
        FakeNotes(guide_pages()),
        text="Should I drink water before a run?",
    )
    assert reply_of(result) == f"Drink about 500 ml of water 2 h before the run [{TITLE}, p. 2]."


def test_my_guide_says_how_many_runs_am_i_on_track_gives_the_cited_target_and_the_real_numbers():
    seen = {}

    def worded(system, messages):
        seen["system"] = system
        return InsightAnswer(
            text="Your guide's target is 4 runs a week; this week 5 of 8 fitness sessions are done (63%)."
        )

    insights = FakeInsights(WEEK, period_label="this week")
    result, _ = run(
        {
            "RouterDecision": route(Intent.PROGRESS_QUESTION),  # the model may well call it progress
            "NotesAnswer": [NotesAnswer(text="Your guide plans 4 runs a week [1].", found=True, used=[1])],
            "InsightChoice": [InsightChoice(query="time_done", period="this_week")],
            "InsightAnswer": worded,
        },
        FakeNotes(guide_pages()),
        insights,
        text="My 10K guide says how many runs per week? Am I on track this week?",
    )
    reply = reply_of(result)
    assert reply.startswith(f"From your file: Your guide plans 4 runs a week [{TITLE}, p. 1].")
    assert reply.endswith("5 of 8 fitness sessions are done (63%).")
    assert (
        "From the user's file (say it comes from their file when you compare): Your guide plans 4"
        in (seen["system"])
    )
    assert insights.calls == [("time_done", "this_week")]


def test_a_number_the_model_made_up_is_never_shown():
    insights = FakeInsights(WEEK, period_label="this week")
    result, _ = run(
        {
            "RouterDecision": route(Intent.NOTES_PROGRESS),
            "NotesAnswer": [NotesAnswer(text="Your guide plans 9 runs a week [1].", found=True, used=[1])],
            "InsightChoice": [InsightChoice(query="time_done", period="this_week")],
            "InsightAnswer": [InsightAnswer(text="You did 7 of 9 runs.")],
        },
        FakeNotes(guide_pages()),
        insights,
        text="My guide says how many runs a week, am I on track?",
    )
    reply = reply_of(result)
    assert "9 runs" not in reply and "7 of 9" not in reply
    assert '"Your weekly rhythm Run 4 times per week' in reply and f"[{TITLE}, p. 1]" in reply
    assert reply.endswith("• Fitness: 8 sessions planned this week, 5 done (63%)")  # the plain facts


def test_a_progress_question_that_names_no_file_stays_with_the_numbers():
    notes = FakeNotes(guide_pages())
    result, _ = run(
        {
            "RouterDecision": route(Intent.PROGRESS_QUESTION),
            "InsightChoice": [InsightChoice(query="time_done", period="this_week")],
            "InsightAnswer": [InsightAnswer(text="8 planned, 5 done (63%).")],
        },
        notes,
        FakeInsights(WEEK, period_label="this week"),
        text="How many fitness sessions did I plan this week and complete?",
    )
    assert reply_of(result) == "8 planned, 5 done (63%)."
    assert notes.calls == []


def test_shoes_are_not_in_the_file_so_it_says_so_and_labels_the_general_tips():
    tips = GeneralTips(text="- Get fitted at a running shop [1]\n- Pick comfort over looks [p. 3]")
    result, _ = run(
        {"RouterDecision": route(Intent.CHAT), "GeneralTips": [tips]},
        FakeNotes(guide_pages(), found=False),
        text="What shoes should I buy for a 10K?",
    )
    reply = reply_of(result)
    assert reply.startswith(f"{FILES_DONT_COVER}\n\n{GENERAL_TIPS}\n- Get fitted")
    assert "[" not in reply and "p. 3" not in reply


def test_the_file_found_but_not_answering_also_says_so():
    result, _ = run(
        {
            "RouterDecision": route(Intent.NOTES_QUESTION),
            "NotesAnswer": [NotesAnswer(text="Not covered.", found=False)],
            "GeneralTips": [GeneralTips(text="- Choose a light, cushioned shoe.")],
        },
        FakeNotes(guide_pages()),
        text="What shoes should I buy?",
    )
    assert reply_of(result).startswith(FILES_DONT_COVER)


def test_a_general_question_the_files_dont_answer_goes_on_to_the_normal_chat():
    result, llm = run(
        {
            "RouterDecision": route(Intent.CHAT),
            "NotesAnswer": [NotesAnswer(text="", found=False)],
            "Reply": [Reply(text="Paris.")],
        },
        FakeNotes(guide_pages()),
        text="What's the capital of France?",
    )
    assert reply_of(result) == "Paris." and llm.count("GeneralTips") == 0


def test_without_files_nothing_changes():
    notes = FakeNotes([])
    result, _ = run(
        {"RouterDecision": route(Intent.NOTES_QUESTION)}, notes, text="Explain enzymes from my notes"
    )
    assert reply_of(result) == NO_NOTES
    result, _ = run(
        {"RouterDecision": route(Intent.CHAT), "Reply": [Reply(text="10 minutes is plenty.")]},
        notes,
        text="How long should a warm-up be?",
    )
    assert reply_of(result) == "10 minutes is plenty." and notes.calls == []


def test_plan_requests_still_go_to_the_planner_when_the_user_has_files():
    notes = FakeNotes(guide_pages())
    llm = FakeLlm(planner_script())
    deps = AgentDeps(llm=llm, search=FakeSearch(), today=TODAY, notes=notes)
    config = {"configurable": {"thread_id": "user-1:plan", "deps": deps}}
    first = build_graph(InMemorySaver()).invoke({"messages": [HumanMessage("plan my weekend")]}, config)
    assert interrupt_of(first)["type"] in ("questions", "plan") and notes.calls == []


def test_the_library_ask_box_answers_from_the_files_even_without_a_question_mark():
    said = NotesAnswer(text="6 x 400 m with 90 s rest [2].", found=True, used=[2])
    notes = FakeNotes(guide_pages())
    result, _ = run(
        {"RouterDecision": route(Intent.CHAT), "NotesAnswer": [said]}, notes, text="intervals", ask_files=True
    )
    assert reply_of(result) == f"6 x 400 m with 90 s rest [{TITLE}, p. 2]."


def test_ask_about_this_file_searches_only_that_file_and_cites_the_page():
    said = NotesAnswer(text="Usually 60-70 min [3].", found=True, used=[3])
    notes = FakeNotes([*guide_pages(), FakePassage("doc-other", "Diet notes", 1, "Eat well.")])
    result, _ = run(
        {"RouterDecision": route(Intent.CHAT), "NotesAnswer": [said]},
        notes,
        text="How long does a first 10K take?",
        document_ids=[GUIDE],
        ask_files=True,
    )
    assert notes.calls[0][1] == [GUIDE]
    assert reply_of(result) == "Usually 60-70 min [p. 3]."  # one attached file: the page alone


def test_file_and_progress_words():
    titles = [TITLE]
    assert mentions_files("My 10K guide says how many runs per week?", titles)
    assert mentions_files("What shoes should I buy for a 10K?", titles)
    assert not mentions_files("How many fitness sessions did I plan this week and complete?", titles)
    assert asks_progress("Am I on track this week?") and not asks_progress(
        "Should I drink water before a run?"
    )
