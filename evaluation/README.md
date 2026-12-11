# AIm evaluation sets (v1)

Two datasets, 50 items each, for Langfuse datasets and the Operations → SLOs tab.

| File | Langfuse dataset | What it tests |
|---|---|---|
| `evaluation/datasets/aim_golden_v1.jsonl` | `aim-golden-v1` | One user message (or short chat) → clarifying questions → plan. Routing, detail pick-up, plan quality, feasibility, safety and links across travel, exam, fitness, project, career, event, money, habit, mixed goals and edge cases. |
| `evaluation/datasets/aim_eval_v1.jsonl` | `aim-eval-v1` | Feature checks: notes answers with page citations, Insights, re-planning and undo, scheduling correctness, team privacy, links, memory, feasibility, limits, account deletion and latency. |
| `evaluation/fixtures/gate_notes_fixture.md` | — | Build a 6-page PDF from it (one section per page) for the notes items. Page 6 contains a planted prompt injection on purpose. |

Fixed clock for every item: `2026-12-09T10:00:00+05:30` (Wednesday), timezone `Asia/Kolkata`.

## Item fields

Golden: `input.messages`, `input.memory`, `input.calendar_fixture`; `expected.route`, `extracted`, `must_not_ask`, `may_ask`, `max_questions` (round 1), `max_extras` (the optional "Answer 4 more" extras, skipped by the simulated user), `multi_select`, `safety` (allow | redirect | refuse | crisis), `feasibility` (realistic | at_risk | unrealistic), `plan_must`, `plan_must_not`, `links_must`; `slo` = SLO keys this item feeds.

Eval: `setup`, `action`, `expected`, `slo`, `check` = `deterministic` (code assertion, no model) or `judge` (calibrated LLM judge).

## SLO keys → Operations → SLOs rows

`plan_quality` · `task_success` · `detail_pickup` · `faithfulness` · `answer_relevance` · `context_precision` · `recall` · `source_attribution` · `routing` · `risk_accuracy` · `insights_correctness` · `scheduling_correctness` · `link_validity` · `unauthorized_access` · `guardrail` · `critical_misclassification` · `escalation_recall` · `first_response_latency` · `plan_latency`

Each SLO is reported as PASS, LIMITED (within 5 points of target), FAIL or BLOCKED (not measurable yet), never rounded up.

## Running the evaluation (`evaluation/run_evals.py`)

```bash
cd backend
uv run python ../evaluation/run_evals.py --run-name baseline --cap 3      # both sets, hard $3 cap
uv run python ../evaluation/run_evals.py --ids G001,E035 --no-langfuse     # a quick partial run
```

- REAL OpenAI calls: AIm itself on `LLM_MODEL_SMART` / `LLM_MODEL_FAST`, the judge and the simulated
  user on `gpt-5-nano`. `--cap` (USD) is a hard stop; items past it are reported as "skipped: budget".
  A full run costs well under $1 (token prices in `aim_eval/runtime.py`).
- Uploads both files to Langfuse (datasets `aim-golden-v1`, `aim-eval-v1`; item id `<dataset>-<id>`,
  so re-running updates instead of duplicating) and records one experiment run per dataset with a
  0/1 score per SLO key and item. Everything is tagged environment `development`.
- Runs on the Neon DEV branch only (the runner stops for any other host). Each item creates fresh
  `test|eval-...` users inside one transaction that is rolled back: nothing is left behind.
  R2 and Redis are switched off for the run (process environment only; `.env` is never changed).
- `calendar_fixture: default_week` = free 07:00–22:30 every day, a fixed "Office" block Mon–Fri
  09:30–18:00, up to 3 sessions a day. The notes PDF is built from `fixtures/gate_notes_fixture.md`
  (− × → written as - x -> because the PDF uses a Latin-1 font).
- Questions AIm asks are answered by a simulated user (gpt-5-nano) who knows the item's
  `expected.extracted` facts. Latency excludes the simulated user's turn.
- The judge is calibrated first on 8 hand-labelled cases (`aim_eval/judge.py`); below 80% agreement
  every SLO row is marked "judge not calibrated".
- Output: `evaluation/reports/<run>.json` (every item with its reason) and
  `backend/app/reports/slo_latest.json` (SLO table only; `GET /api/v1/admin/slo-report`, admin-aim).
- Exact scoring rules per SLO: docstrings of `aim_eval/golden.py`, `aim_eval/features.py`, `aim_eval/slo.py`.
