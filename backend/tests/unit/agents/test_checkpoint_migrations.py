"""Migration 0002 copies langgraph-checkpoint-postgres's schema (MIGRATIONS 0-9) so it can add RLS.

If the library adds a migration, this test fails: write a new Alembic migration with the new SQL
(and keep RLS on any new table), then update the expected count here.
"""

from langgraph.checkpoint.postgres.base import BasePostgresSaver


def test_checkpoint_schema_matches_migration_0002():
    assert len(BasePostgresSaver.MIGRATIONS) == 10
