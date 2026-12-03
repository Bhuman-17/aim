# app/db/

Database plumbing: `base.py` (model base class), `session.py` (connections, `set_current_user` for row-level security, first sign-in), `connect_retry.py` (retries a failed connect a few times: Neon wake-up, DNS hiccups), `checkpointer.py` (LangGraph conversation memory on a `pilot_app` connection with `app.user_id` set, so RLS keeps threads private). Tables themselves live in `models/`, SQL queries in `repositories/`.
