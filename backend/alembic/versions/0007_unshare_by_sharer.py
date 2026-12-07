"""
0007_unshare_by_sharer.py — The person who shared a goal may unshare it too, not only the team owner.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0006

ADDITIVE: no table, column, policy or data changes. It replaces one function, app_unshare_goal,
with the same signature, the same "not found" / "not allowed" errors and the same work (it still
calls app_return_goal_internal from 0006: the goal, its steps and sessions are kept and go back to
the creator's personal space). The only change is who may call it successfully:
  before: the team's owner
  after:  the team's owner, or the goal's creator (the person who shared it; only a goal's creator
          can share it, see services/team_service.share_goal) while still a member of the team.
A viewer who created the goal can unshare it too (it is their goal); a lead or member who did NOT
share it still cannot. The previous app version keeps working: it only called this for owners.

Called by: alembic (`upgrade head`)
Tested in: tests/integration/test_unshare_by_sharer.py (runs only once the database is at 0007)
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION app_unshare_goal(p_goal uuid) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_space   uuid;
    v_kind    text;
    v_creator uuid;
    v_role    text;
BEGIN
    SELECT g.space_id, s.kind, g.created_by INTO v_space, v_kind, v_creator
      FROM goals g JOIN spaces s ON s.id = g.space_id WHERE g.id = p_goal;
    v_role := CASE WHEN v_space IS NULL THEN NULL ELSE app_space_role(v_space) END;
    IF v_kind IS DISTINCT FROM 'team' OR v_role IS NULL THEN
        RAISE EXCEPTION 'shared goal not found' USING ERRCODE = 'P0002';
    END IF;
    IF v_role <> 'owner' AND v_creator IS DISTINCT FROM app_current_user_id() THEN
        RAISE EXCEPTION 'only the team owner or the person who shared it can unshare a goal'
              USING ERRCODE = '42501';
    END IF;
    RETURN app_return_goal_internal(p_goal);
END;
$$;
"""

# 0006's version, restored by the downgrade (owner only).
PREVIOUS_SQL = """
CREATE OR REPLACE FUNCTION app_unshare_goal(p_goal uuid) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_space uuid;
    v_kind  text;
    v_role  text;
BEGIN
    SELECT g.space_id, s.kind INTO v_space, v_kind
      FROM goals g JOIN spaces s ON s.id = g.space_id WHERE g.id = p_goal;
    v_role := CASE WHEN v_space IS NULL THEN NULL ELSE app_space_role(v_space) END;
    IF v_kind IS DISTINCT FROM 'team' OR v_role IS NULL THEN
        RAISE EXCEPTION 'shared goal not found' USING ERRCODE = 'P0002';
    END IF;
    IF v_role <> 'owner' THEN
        RAISE EXCEPTION 'only the team owner can unshare a goal' USING ERRCODE = '42501';
    END IF;
    RETURN app_return_goal_internal(p_goal);
END;
$$;
"""

# CREATE OR REPLACE keeps the function's owner and grants (0006: EXECUTE for pilot_app only),
# but re-state them so the end state never depends on that.
GRANTS_SQL = """
REVOKE EXECUTE ON FUNCTION app_unshare_goal(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_unshare_goal(uuid) TO pilot_app;
"""


def upgrade() -> None:
    op.execute(FUNCTION_SQL)
    op.execute(GRANTS_SQL)


def downgrade() -> None:
    op.execute(PREVIOUS_SQL)
    op.execute(GRANTS_SQL)
