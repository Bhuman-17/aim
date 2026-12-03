# app/core/

App-wide basics: `config.py` (every env var, typed), `logging.py`, `security.py` (Auth0 token check), `errors.py` (Pilot errors -> HTTP), `user_context.py` (who is asking + their DB session). Nothing here knows about goals or calendars.
