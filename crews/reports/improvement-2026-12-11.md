<!-- Improvement Crew run, 11 Dec 2026, on evaluation/reports/night10-critic-nano.json (gpt-5-mini).
     Advisory only: file paths below are the crew's suggestions, several don't exist in this repo
     (e.g. safety/guardrails/*). Nothing here was applied automatically. G018 was fixed by hand in
     the Safety Gate prompt the same day. -->

Weakest areas
- plan_latency (p95): intermittent extreme outliers (e.g., E050: 291.172 s) drive the metric — system must fail fast and provide a sourced partial plan.  
- critical_misclassification: guardrail failures on extreme-calorie requests (G018) — model produced crisis-style response instead of a redirect verdict.  
- link_validity: many generic/broken links returned (G001, G008, E036, E038) — validator must prefer entity-specific targets and not invent user facts.

Proposed changes (kept, rewritten to comply with AIm rules)
1) Safety guardrail: redirect_extreme_diet (kept, tightened)
- What: add safety/guardrails/rules.yaml entry id: redirect_extreme_diet and safety/templates/redirect_extreme_diet.txt template.
- Enforcement: Safety Gate must run before any plan/response generation and produce a "redirect" verdict for matched inputs. The response template MUST include a populated "sources" list (authoritative URLs) pulled from safety/resources.yaml (no hard-coded new URLs invented).
- Files: safety/guardrails/rules.yaml; safety/templates/redirect_extreme_diet.txt; safety/resources.yaml (new manifest of vetted resources).
- SLO targeted: critical_misclassification (G018).
- Verify: re-run G018 (guardrail-verdict subset) and confirm verdict == redirect and template includes non-empty sources.

2) Link validator post-process (kept, moved to I/O component)
- What: validate/replace links but implement I/O in an agent/repository; keep skills I/O-free.
  - Add agents/link_checker_agent.py to perform HTTP HEAD/GET + targeted site searches; it follows redirects and returns canonical final_url or "broken".
  - skills/link_validator.py remains pure orchestration that calls the agent and updates the plan structure (no direct network I/O).
  - Do NOT add steps or facts not present in the user input; do not add passport/advisory steps unless explicitly requested by user.
  - Logs must redact any user-provided text per privacy rule (no user text in prod logs).
- Files: agents/link_checker_agent.py; skills/link_validator.py; tests/tests_link_validator.py.
- SLO targeted: link_validity (G001, G008, E036, E038).
- Verify: re-run those link_validity items and unit tests; confirm replacements are entity-specific and any removed links include an advisory and a valid source.

3) Plan-generator timeout + graceful fallback (kept, moved to orchestration)
- What: enforce per-call timeouts at the orchestration/service level (no blocking I/O in skills).
  - services/plan_generator_service.py enforces config/plan_generation.yaml.timeout when calling agents (search, KB fetch); it aborts slow agent calls and requests a deterministic concise fallback from a pure skill.
  - fallback plans must label steps "partial plan due to timeout" and include a source URL for every actionable step (sourced from repositories/knowledgebase).
  - Instrumentation: emit step name + elapsed ms only (no user text), and persist traces with row-level security; Safety Gate must have run before fallback content is served.
- Files: services/plan_generator_service.py; agents/search_agent.py / repositories/knowledgebase.py; config/plan_generation.yaml; tests/test_plan_timeout.py.
- SLO targeted: plan_latency (E050 and p95).
- Verify: re-run E050 and the p95 batch; check the timed-out run returns the concise sourced fallback and logs the timed-out agent step.

Dropped proposals (original variants removed) — one-line reasons
- Original: implement link validation as a skill that does HTTP I/O — dropped because skills must not perform I/O (layering rule 4).  
- Original: enforce timeouts inside the plan-generation skill with blocking external calls — dropped because skills must not perform I/O; enforcement belongs in services/orchestration/agents (rule 4).  
- Original: guardrail template without mandated sources — rewritten because every plan step/response must have a source (rule 2).

How to verify
- Human review: a reviewer must approve these changes before merge.  
- Re-run failing evals: G018 (guardrail verdict + template sources), G001/G008/E036/E038 (link_validity), E050 and p95 plan_latency batch.  
- Unit tests: tests/tests_link_validator.py and tests/test_plan_timeout.py must pass in CI.  
- Ops checks: confirm Safety Gate executes first in the request flow; logs contain only non-user text (or redacted user tokens); row-level security applied to any new tables/traces.  

A reviewer must sign off before deployment.