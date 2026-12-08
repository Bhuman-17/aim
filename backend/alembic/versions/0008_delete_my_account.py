"""
0008_delete_my_account.py — "Delete my account": removes the signed-in user and only their own data.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0007

ADDITIVE: no table, column, policy or data changes. It adds one function, granted to pilot_app.

  app_delete_my_account()  acts ONLY on app_current_user_id(); takes no user id, so nobody can name
                           someone else. In this order:
    1. Teams I own are deleted exactly like "Delete team" (app_delete_team, 0006): every shared goal
       goes back to its creator with its steps and sessions, every event and note goes back to its
       owner's personal space. Nothing of anyone else's is deleted.
    2. Teams I'm in are left exactly like "Leave team" (app_release_member, 0006): my shared goals
       come back to me (and are deleted in step 3), my steps on other people's goals are unassigned,
       my future planned sessions there go to each goal's creator.
    3. What is still mine is deleted: my sessions (including past ones I did on a teammate's goal:
       they are my record), my goals (steps, answers, sessions, plan changes go with them), my events,
       my notes (chunks go with them), plan changes I requested, invitations I sent, my chat threads
       (checkpoint rows whose thread id starts with my id), my personal space, my memberships, my
       preferences, and my user row. Invitations I accepted keep their row, with accepted_by cleared.
  Returns {"teams_deleted": n, "teams_left": n} as jsonb.

The Auth0 login itself is not touched (the app has no Auth0 management key): signing in again later
starts a new, empty account.

Called by: repositories/user_repository.py (delete_my_account) <- services/me_service.py
Tested in: tests/integration/test_delete_account.py (runs only once the database is at 0008)
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE FUNCTION app_delete_my_account() RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_me       uuid := app_current_user_id();
    v_space    uuid;
    v_deleted  integer := 0;
    v_left     integer := 0;
BEGIN
    IF v_me IS NULL OR NOT EXISTS (SELECT 1 FROM users WHERE id = v_me) THEN
        RAISE EXCEPTION 'not signed in' USING ERRCODE = '42501';
    END IF;

    -- 1. Teams I own: "Delete team" for each (its own owner check passes: I am the owner).
    FOR v_space IN
        SELECT m.space_id FROM memberships m JOIN spaces s ON s.id = m.space_id AND s.kind = 'team'
         WHERE m.user_id = v_me AND m.role = 'owner'
    LOOP
        PERFORM app_delete_team(v_space);
        v_deleted := v_deleted + 1;
    END LOOP;

    -- 2. Teams I'm in: "Leave team" for each.
    FOR v_space IN
        SELECT m.space_id FROM memberships m JOIN spaces s ON s.id = m.space_id AND s.kind = 'team'
         WHERE m.user_id = v_me
    LOOP
        PERFORM app_release_member(v_space, v_me);
        v_left := v_left + 1;
    END LOOP;

    -- 3. Everything still mine. Every statement is filtered by my id (or my own goals / threads).
    UPDATE steps SET assignee_id = NULL WHERE assignee_id = v_me;
    DELETE FROM work_sessions WHERE user_id = v_me;
    DELETE FROM plan_changes WHERE requested_by = v_me;
    DELETE FROM goals WHERE created_by = v_me;
    DELETE FROM events WHERE owner_id = v_me;
    DELETE FROM documents WHERE owner_id = v_me;
    DELETE FROM invitations WHERE invited_by = v_me;
    UPDATE invitations SET accepted_by = NULL WHERE accepted_by = v_me;
    DELETE FROM checkpoint_writes WHERE split_part(thread_id, ':', 1) = v_me::text;
    DELETE FROM checkpoint_blobs WHERE split_part(thread_id, ':', 1) = v_me::text;
    DELETE FROM checkpoints WHERE split_part(thread_id, ':', 1) = v_me::text;
    DELETE FROM spaces WHERE kind = 'personal' AND owner_id = v_me;
    DELETE FROM users WHERE id = v_me;  -- memberships and preferences go with it (ON DELETE CASCADE)

    RETURN jsonb_build_object('teams_deleted', v_deleted, 'teams_left', v_left);
END;
$$;

REVOKE EXECUTE ON FUNCTION app_delete_my_account() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_delete_my_account() TO pilot_app;
"""

DOWNGRADE_SQL = """
DROP FUNCTION IF EXISTS app_delete_my_account();
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
