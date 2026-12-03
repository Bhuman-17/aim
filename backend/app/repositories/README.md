# app/repositories/

All SQL lives here (`<subject>_repository.py`). Functions take a database session and return models. Row-level security already filters by user; filters here are for meaning, not security.
