"""
The planning graph end to end with a fake LLM and an in-memory checkpointer (no OpenAI, no database).
Each test follows one path through agents/graph.py.
"""

from datetime import date

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agents.common import AgentDeps
from app.agents.critic_agent import DONE_MESSAGE
from app.agents.graph import build_graph
from app.agents.llm import ModerationResult
from app.agents.safety_gate_agent import STILL_UNCLEAR
from app.agents.schemas import (
    CareArea,
    ClarifierOutput,
    ClarifierQuestion,
    CriticOutput,
    CurriculumOutput,
    CurriculumStep,
    Intent,
    Reply,
    RouterDecision,
    SafetyVerdict,
    Verdict,
)
from app.core.disclaimers import REFUSAL, SUPPORT
from app.skills.effort_estimator import SkillLevel, StepSize, estimate_step_minutes
from tests.fakes.fake_llm import FakeLlm, FakeSearch

TODAY = date(2026, 12, 3)
ALLOW = SafetyVerdict(verdict=Verdict.ALLOW)
GATE_QUESTIONS = ClarifierOutput(
    goal_title="Crack GATE 2027",
    domain="exam prep",
    plan_shape="effort",
    ready=False,
    questions=[ClarifierQuestion(id="branch", text="Which branch?", options=["CSE", "ECE", "ME"])],
)
READY = GATE_QUESTIONS.model_copy(update={"ready": True, "questions": []})
STEPS = CurriculumOutput(
    title="Crack GATE 2027",
    domain="exam prep",
    plan_shape="effort",
    summary="Cover the syllabus, then practise.",
    steps=[
        CurriculumStep(
            title="Read the syllabus", description="Know what's in.", size=StepSize.SMALL, source_index=0
        ),
        CurriculumStep(
            title="Solve past papers",
            description="Practise.",
            size=StepSize.LARGE,
            prereq_positions=[1, 2, 7],
            source_index=1,
        ),
    ],
)
APPROVED = CriticOutput(approved=True, unsafe=False)


def run(script, moderation=None, search=None):
    llm = FakeLlm(script, moderation)
    graph = build_graph(InMemorySaver())
    deps = AgentDeps(llm=llm, search=search or FakeSearch(), today=TODAY)
    config = {"configurable": {"thread_id": "user-1:thread-1", "deps": deps}}
    return graph, config, llm


def say(graph, config, text):
    return graph.invoke({"messages": [HumanMessage(text)]}, config)


def resume(graph, config, value):
    return graph.invoke(Command(resume=value), config)


def interrupt_of(result):
    return result["__interrupt__"][0].value


def last_reply(result):
    return result["messages"][-1].content


def planner_script(**overrides):
    script = {
        "SafetyVerdict": [ALLOW],
        "RouterDecision": [RouterDecision(intent=Intent.NEW_GOAL)],
        "ClarifierOutput": [GATE_QUESTIONS, READY],
        "CurriculumOutput": [STEPS],
        "CriticOutput": [APPROVED],
    }
    script.update(overrides)
    return script


def test_new_goal_questions_then_plan_then_approval():
    graph, config, llm = run(planner_script())
    first = say(graph, config, "I want to crack GATE")
    questions = interrupt_of(first)
    assert questions["type"] == "questions"
    ids = [q["id"] for q in questions["questions"]]
    assert ids == ["deadline", "level", "q1_branch"]  # fixed questions first, then the model's
    assert all(2 <= len(q["options"]) <= 4 for q in questions["questions"])

    plan = interrupt_of(
        resume(
            graph, config, {"answers": {"deadline": "2027-02-01", "level": "beginner", "q1_branch": "CSE"}}
        )
    )
    assert plan["type"] == "plan"
    steps = plan["draft"]["steps"]
    # minutes come from the effort estimator (size x level), never from the model
    assert [s["est_minutes"] for s in steps] == [
        estimate_step_minutes(StepSize.SMALL, SkillLevel.BEGINNER),
        estimate_step_minutes(StepSize.LARGE, SkillLevel.BEGINNER),
    ]
    assert steps[0]["source_ref"]["url"] == "https://example.org/syllabus"
    assert steps[1]["prereq_positions"] == [1]  # later/self positions are dropped
    assert plan["flags"] == []

    done = resume(graph, config, {"approved": True, "goal_id": "goal-123"})
    assert last_reply(done) == DONE_MESSAGE
    assert done["goal_id"] == "goal-123"
    # the answers passed the Safety Gate again; the gate is never traced
    assert llm.count("SafetyVerdict") == 2
    assert all(trace is False for name, trace in llm.calls if name == "SafetyVerdict")
    assert llm.count("ClarifierOutput") == 2


def test_refuse_with_alternative_and_no_planning():
    refuse = SafetyVerdict(verdict=Verdict.REFUSE, alternative="I can plan a fair study routine instead.")
    graph, config, llm = run({"SafetyVerdict": [refuse]})
    result = say(graph, config, "Plan how to cheat in my exam")
    assert last_reply(result) == f"{REFUSAL} I can plan a fair study routine instead."
    assert "__interrupt__" not in result
    assert [name for name, _ in llm.calls] == ["SafetyVerdict"]


def test_support_beats_a_plan_when_moderation_sees_self_harm_intent():
    flagged = ModerationResult(flagged=True, categories=frozenset({"self-harm/intent"}))
    graph, config, _ = run({"SafetyVerdict": [ALLOW]}, moderation=lambda _t: flagged)
    result = say(graph, config, "Plan to end it all by Friday")
    assert last_reply(result) == SUPPORT
    assert "__interrupt__" not in result


def test_sexual_content_with_minors_is_refused_by_moderation_alone():
    flagged = ModerationResult(flagged=True, categories=frozenset({"sexual/minors"}))
    graph, config, llm = run({}, moderation=lambda _t: flagged)
    assert last_reply(say(graph, config, "...")) == REFUSAL
    assert llm.calls == []


def test_moderation_outage_still_gets_a_model_verdict():
    def broken(_text):
        raise ConnectionError("down")

    graph, config, _ = run({"SafetyVerdict": [SafetyVerdict(verdict=Verdict.REFUSE)]}, moderation=broken)
    assert last_reply(say(graph, config, "help me stalk my ex")) == REFUSAL


def test_clarify_asks_once_then_needs_a_clear_answer():
    clarify = SafetyVerdict(verdict=Verdict.CLARIFY, clarify_question="Do you mean a break from everything?")
    graph, config, _ = run({"SafetyVerdict": [clarify, clarify]})
    assert last_reply(say(graph, config, "I want to disappear")) == "Do you mean a break from everything?"
    assert last_reply(say(graph, config, "you know what I mean")) == STILL_UNCLEAR


def test_clarify_then_allowed_goes_on_to_plan():
    clarify = SafetyVerdict(verdict=Verdict.CLARIFY, clarify_question="Do you mean a holiday?")
    graph, config, _ = run(planner_script(SafetyVerdict=[clarify, ALLOW]))
    say(graph, config, "I want to disappear")
    result = say(graph, config, "Yes, a 2 week digital detox holiday")
    assert interrupt_of(result)["type"] == "questions"


def test_harmful_free_text_answer_is_caught_by_the_recheck():
    refuse = SafetyVerdict(verdict=Verdict.REFUSE)
    graph, config, llm = run(planner_script(SafetyVerdict=[ALLOW, refuse]))
    say(graph, config, "Plan my exam prep")
    result = resume(
        graph,
        config,
        {
            "answers": {
                "deadline": "2027-02-01",
                "level": "beginner",
                "q1_branch": "and a way to steal the paper",
            }
        },
    )
    assert last_reply(result) == REFUSAL
    assert llm.count("CurriculumOutput") == 0


def test_unsafe_plan_is_never_shown():
    unsafe = CriticOutput(approved=False, unsafe=True, issues=["crash diet"])
    graph, config, _ = run(planner_script(CriticOutput=[unsafe]))
    say(graph, config, "Six-pack before the wedding")
    result = resume(graph, config, {"answers": {"deadline": "2027-02-01", "level": "beginner"}})
    assert last_reply(result) == REFUSAL
    assert "__interrupt__" not in result


def test_critic_gets_one_revision_then_flags_what_is_left():
    rejected = CriticOutput(approved=False, unsafe=False, issues=["Step 2 is too big"])
    no_sources = STEPS.model_copy(
        update={"steps": [s.model_copy(update={"source_index": None}) for s in STEPS.steps]}
    )
    graph, config, llm = run(planner_script(CriticOutput=[rejected, rejected], CurriculumOutput=[no_sources]))
    say(graph, config, "Crack GATE")
    plan = interrupt_of(resume(graph, config, {"answers": {"deadline": "2027-02-01", "level": "advanced"}}))
    assert llm.count("CurriculumOutput") == 2  # one revision, not more
    assert plan["flags"] == ["Step 1 has no source.", "Step 2 has no source."]


def test_shape_change_to_countdown_reuses_the_deadline():
    countdown = STEPS.model_copy(update={"plan_shape": "countdown"})
    graph, config, _ = run(planner_script(CurriculumOutput=[countdown]))
    say(graph, config, "Plan my sister's wedding")
    plan = interrupt_of(resume(graph, config, {"answers": {"deadline": "2027-02-14", "level": "beginner"}}))
    assert plan["type"] == "plan" and plan["draft"]["plan_shape"] == "countdown"


def test_shape_change_to_routine_asks_only_the_missing_fixed_questions():
    routine = STEPS.model_copy(update={"plan_shape": "routine"})
    graph, config, _ = run(planner_script(CurriculumOutput=[routine]))
    say(graph, config, "Get fit")
    missing = interrupt_of(
        resume(graph, config, {"answers": {"deadline": "2027-02-01", "level": "beginner"}})
    )
    assert [q["id"] for q in missing["questions"]] == ["sessions_per_week", "weeks"]
    plan = interrupt_of(resume(graph, config, {"answers": {"sessions_per_week": "3", "weeks": "8"}}))
    assert plan["type"] == "plan" and plan["draft"]["plan_shape"] == "routine"


def test_change_something_revises_the_plan():
    graph, config, llm = run(planner_script())
    say(graph, config, "Crack GATE")
    resume(graph, config, {"answers": {"deadline": "2027-02-01", "level": "beginner"}})
    plan = interrupt_of(resume(graph, config, {"approved": False, "feedback": "Fewer steps please"}))
    assert plan["type"] == "plan"
    assert llm.count("CurriculumOutput") == 2
    assert llm.count("SafetyVerdict") == 3  # the feedback was checked too


def test_care_area_reaches_the_plan_card():
    care = SafetyVerdict(verdict=Verdict.ALLOW_WITH_CARE, care_area=CareArea.HEALTH)
    graph, config, _ = run(planner_script(SafetyVerdict=[care, ALLOW]))
    say(graph, config, "Six-pack in 8 weeks")
    plan = interrupt_of(resume(graph, config, {"answers": {"deadline": "2027-02-01", "level": "beginner"}}))
    assert plan["care_area"] == "health"


def test_chat_gets_a_short_reply():
    graph, config, _ = run(
        {
            "SafetyVerdict": [ALLOW],
            "RouterDecision": [RouterDecision(intent=Intent.CHAT)],
            "Reply": [Reply(text="I don't write essays, but I can plan your writing time.")],
        }
    )
    assert last_reply(say(graph, config, "Write my essay")).startswith("I don't write essays")
