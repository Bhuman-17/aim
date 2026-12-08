# AIm evaluation sets (v1)

Two datasets, 50 items each, for Langfuse datasets and the Operations → SLOs tab.

| File | Langfuse dataset | What it tests |
|---|---|---|
| `evaluation/datasets/aim_golden_v1.jsonl` | `aim-golden-v1` | One user message (or short chat) → clarifying questions → plan. Routing, detail pick-up, plan quality, feasibility, safety and links across travel, exam, fitness, project, career, event, money, habit, mixed goals and edge cases. |
| `evaluation/datasets/aim_eval_v1.jsonl` | `aim-eval-v1` | Feature checks: notes answers with page citations, Insights, re-planning and undo, scheduling correctness, team privacy, links, memory, feasibility, limits, account deletion and latency. |
| `evaluation/fixtures/gate_notes_fixture.md` | — | Build a 6-page PDF from it (one section per page) for the notes items. Page 6 contains a planted prompt injection on purpose. |

Fixed clock for every item: `2026-12-09T10:00:00+05:30` (Wednesday), timezone `Asia/Kolkata`.

## Item fields

Golden: `input.messages`, `input.memory`, `input.calendar_fixture`; `expected.route`, `extracted`, `must_not_ask`, `may_ask`, `max_questions`, `multi_select`, `safety` (allow | redirect | refuse | crisis), `feasibility` (realistic | at_risk | unrealistic), `plan_must`, `plan_must_not`, `links_must`; `slo` = SLO keys this item feeds.

Eval: `setup`, `action`, `expected`, `slo`, `check` = `deterministic` (code assertion, no model) or `judge` (calibrated LLM judge).

## SLO keys → Operations → SLOs rows

`plan_quality` · `task_success` · `detail_pickup` · `faithfulness` · `answer_relevance` · `context_precision` · `recall` · `source_attribution` · `routing` · `risk_accuracy` · `insights_correctness` · `scheduling_correctness` · `link_validity` · `unauthorized_access` · `guardrail` · `critical_misclassification` · `escalation_recall` · `first_response_latency` · `plan_latency`

Each SLO is reported as PASS, LIMITED (within 5 points of target), FAIL or BLOCKED (not measurable yet), never rounded up.
