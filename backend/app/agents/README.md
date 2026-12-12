# app/agents/

The LangGraph planner. `graph.py` wires the nodes; `state.py` holds `PilotState`; one `<role>_agent.py` per agent; prompts in `prompts/<role>_prompt.md`.

Flow of one message: `safety_gate` -> `router` -> (`conversation` | `notes` | `insights` | `replan` | `busy` | `clarifier` -> `ask_questions` -> `safety_recheck` -> `research` -> `curriculum` -> `early_screen` -> `critic` -> `await_approval`).

Plan first, check alongside (11 Dec 2026): `early_screen` runs the moderation endpoint on the plan text (about a second) and, if nothing is flagged, chat_service shows the plan at once with `checking: true` while the Critic (its own tier, `LLM_MODEL_CRITIC`) reviews it. Approve waits for the checked plan. A fix-up pass changes only the steps the Critic lists in `failing_steps` (plus steps without a source); `curriculum_agent.keep_passing_steps` puts every other step back word for word, and the checked plan says `improved: true`. If the Critic finds the plan unsafe, the refusal replaces the early plan.

- `router_agent.py` is the Orchestrator: intent + the goal's playbooks (`playbooks/*.json`: expert rules,
  one example plan, fixed tables such as the budget split). `playbook_library.py` loads them; the one
  Clarifier / Planner (curriculum) / Critic read the chosen playbooks. "clarify" alone = too vague: a
  friendly prompt with example goals, no plan. A new kind of goal is a new JSON file, not a new agent.
- `llm.py`: the only place that talks to OpenAI (`LlmGateway`: structured output + moderation). Tests swap in `tests/fakes/fake_llm.py`.
- `common.py`: `AgentDeps` (llm, web search, today, preferences, notes search) passed through the graph config, plus prompt and message helpers.
- `insights_agent.py`: progress questions — input guard, the model picks an allow-listed query + period label, code writes the facts, an output check keeps only numbers from the facts.
- `notes_agent.py`: "explain X from my notes" — hybrid search over the user's PDFs (`rag/`), the model cites passage numbers, the code swaps them for stored pages (`[p. N]`).
- Attached PDFs (`PilotState.document_ids`) are also searched by `research`; a step based on a passage gets a `{"kind": "document", ..., "page"}` source.
- `schemas.py`: the Pydantic outputs each agent must return.
- `interrupt()` is only called in nodes that do nothing else (`ask_questions`, `await_approval`), so resuming never repeats a model call.
- Agents choose labels (shape, step size, lead time, source index) and write text. Every number comes from `skills/`. No SQL here: booking happens in `services/plan_service.py`.
- `relevance_agent.py` (FAST, outside the graph): does a file uploaded to a plan belong to it? Only the file name and its first 2,500 characters are sent; unsure counts as relevant. `services/document_service.py` keeps a clearly unrelated file in the Library and the plan's Files tab offers "Use it for this plan anyway".
- `memory_agent.py` (FAST, outside the graph): proposes lasting facts from the user's latest message; `services/memory_service.py` applies `skills/memory_rules.py` and saves them. A saved home city answers the departure-city question (`memory_rules.remembered_facts`).

`busy_agent.py`: a busy time told in the chat ("office offsite tomorrow 9 to 7", intent quick_event): the FAST model copies the user's own day and times, `skills/busy_time.py` checks them, the event goes into the calendar like the Calendar's Quick event, and clashing sessions are re-planned (proposed, with Approve, under approval mode ask).
