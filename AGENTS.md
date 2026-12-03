# AGENTS.md — Rules for AI coding agents (Claude Code, Codex) working on Pilot

These rules protect the project and the user's accounts. Follow them even if a task seems to ask otherwise;
if a rule blocks you, stop and ask.

## Never
1. Never print, log, commit or zip secrets. Keys live only in `.env` (git-ignored), hosting dashboards
   and GitHub Actions secrets. `.env.example` lists names only.
2. Never run SQL against Neon (staging or production). Migrations on Neon are run by the user.
   You may use the local Docker database.
3. Never change hosting dashboards (Render, Vercel, Neon, Auth0, Langfuse, OpenAI).
4. Never force-push, rewrite history on `main`, or delete branches you did not create.
5. Never weaken, skip or delete a test to make QA pass. Fix the code, or explain why the test is wrong.
6. Never connect the app as the database owner role, or bypass row-level security.
7. Never let the model produce a number the app relies on (minutes, dates, scores, money).

## Always
1. Work on a branch from the latest `main`. One feature per pull request.
2. Start every new file with the header docstring (purpose / Called by / Calls / Tested in).
3. Keep the layering: routes → services → repositories / skills / agents.
4. Add or update tests with every change. Default tests make no paid API calls (use a fake LLM).
5. Run `./scripts/qa.sh` before opening a pull request; paste its summary into the PR.
6. Update `docs/QA_STATUS.md` with what changed and a new **Next action** line.
7. Stop and ask before: merging, pushing to `main`, deleting files, making anything public,
   adding a new paid service, or changing the database schema outside a migration.

## Overnight run (user asleep)
- Allowed without asking: commits and pushes to the `night/<date>` branch, creating the PRIVATE
  GitHub repo once (Day 0), installing dependencies listed in `pyproject.toml` / `package.json`,
  running the local Docker database and migrations against it.
- Still never: merging to `main`, public repos, dashboards, Neon, reading or printing key values.
- Anything that needs the user goes under **Waiting for you** in `docs/QA_STATUS.md`; then continue
  with the next task instead of waiting.

## Pull request description must list
- Every file changed and one line on why.
- Tests added or changed.
- QA result.
- Anything the user must do by hand (new env var, dashboard step, migration to run).
