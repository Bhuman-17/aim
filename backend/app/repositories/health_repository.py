"""
health_repository.py — The readiness probe's one query: can the app role reach the database?

Called by: services/health_service.py
Calls:     SQLAlchemy (SELECT 1; reads no table, so no user data whatever row-level security allows)
Tested in: tests/unit/api/test_app_security.py (through the service, with a fake), and by hand
"""

from sqlalchemy import text
from sqlalchemy.orm import Session


def ping(db: Session) -> bool:
    return db.execute(text("SELECT 1")).scalar_one() == 1
