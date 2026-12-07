"""
0006_team_management.py — Delete a team, unshare a goal, leave or remove someone, without ever deleting
anyone's goal, steps or sessions; and close a hole in the `spaces` policy.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0005

ADDITIVE: no table or column is created, changed or dropped, and no data is touched by the upgrade.
It adds four functions and replaces one policy with stricter ones. The previous app version keeps
working (it never wrote `spaces` directly, only through app_create_team / app_get_or_create_user).

  app_return_goal_internal(goal)    NOT callable by the app. Moves one goal from its team space back
                                    to its creator's personal space: steps unassigned; future planned
                                    sessions of other people go to the creator (past and done
                                    sessions keep who did them); notes attached to it go to their
                                    owners' personal spaces. Returns how many sessions moved.
  app_unshare_goal(goal)            team OWNER only. The goal, its steps and sessions are kept.
  app_release_member(space, user)   leave (anyone but the owner) or remove (owner; a lead may remove
                                    members and viewers). Goals that person shared come back to them;
                                    their steps on the team's other goals are unassigned and their
                                    future planned sessions there go to each goal's creator; their
                                    team-space events and notes go to their personal space.
  app_delete_team(space)            team OWNER only. Every shared goal returns to its creator (as
                                    above), every event and note returns to its owner's personal
                                    space, then invitations, memberships and the team space go.
                                    Nothing personal is deleted.

Policy fix (`spaces`): 0001's spaces_member (FOR ALL) let ANY member, even a viewer, DELETE the team
row (cascading to every shared goal) or set owner_id to themselves. No route did that, but the app
role could. Now: members read; only the owner may rename (owner_id can't change); creating and
deleting spaces happens only through the SECURITY DEFINER functions above and in 0001/0005.
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE FUNCTION app_return_goal_internal(p_goal uuid) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_creator  uuid;
    v_team     uuid;
    v_personal uuid;
    v_moved    integer;
BEGIN
    SELECT created_by, space_id INTO v_creator, v_team FROM goals WHERE id = p_goal FOR UPDATE;
    SELECT id INTO v_personal FROM spaces WHERE kind = 'personal' AND owner_id = v_creator;
    IF v_creator IS NULL OR v_personal IS NULL THEN
        RAISE EXCEPTION 'goal or personal space not found' USING ERRCODE = 'P0002';
    END IF;

    UPDATE work_sessions ws SET user_id = v_creator
      FROM steps s
     WHERE ws.step_id = s.id AND s.goal_id = p_goal
       AND ws.status = 'planned' AND ws.starts_at >= now() AND ws.user_id <> v_creator;
    GET DIAGNOSTICS v_moved = ROW_COUNT;

    UPDATE steps SET assignee_id = NULL WHERE goal_id = p_goal AND assignee_id IS NOT NULL;

    UPDATE documents d
       SET space_id = (SELECT p.id FROM spaces p WHERE p.kind = 'personal' AND p.owner_id = d.owner_id),
           goal_id  = CASE WHEN d.owner_id = v_creator THEN d.goal_id ELSE NULL END
     WHERE d.goal_id = p_goal AND d.space_id = v_team;

    UPDATE goals SET space_id = v_personal WHERE id = p_goal;
    RETURN v_moved;
END;
$$;

CREATE FUNCTION app_unshare_goal(p_goal uuid) RETURNS integer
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

CREATE FUNCTION app_release_member(p_space uuid, p_user uuid) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_me       uuid := app_current_user_id();
    v_my_role  text := app_space_role(p_space);
    v_role     text;
    v_personal uuid;
    v_goal     uuid;
    v_moved    integer := 0;
    v_n        integer;
BEGIN
    SELECT role INTO v_role FROM memberships m
      JOIN spaces s ON s.id = m.space_id AND s.kind = 'team'
     WHERE m.space_id = p_space AND m.user_id = p_user;
    IF v_my_role IS NULL OR v_role IS NULL THEN
        RAISE EXCEPTION 'member not found' USING ERRCODE = 'P0002';
    END IF;
    IF v_role = 'owner' THEN
        RAISE EXCEPTION 'the owner cannot leave or be removed' USING ERRCODE = '42501';
    END IF;
    IF p_user IS DISTINCT FROM v_me THEN
        IF v_my_role NOT IN ('owner', 'lead') OR (v_role = 'lead' AND v_my_role <> 'owner') THEN
            RAISE EXCEPTION 'not allowed to remove this member' USING ERRCODE = '42501';
        END IF;
    END IF;
    SELECT id INTO v_personal FROM spaces WHERE kind = 'personal' AND owner_id = p_user;

    FOR v_goal IN SELECT id FROM goals WHERE space_id = p_space AND created_by = p_user LOOP
        v_moved := v_moved + app_return_goal_internal(v_goal);
    END LOOP;

    UPDATE work_sessions ws SET user_id = g.created_by
      FROM steps s JOIN goals g ON g.id = s.goal_id
     WHERE ws.step_id = s.id AND g.space_id = p_space AND ws.user_id = p_user
       AND ws.status = 'planned' AND ws.starts_at >= now();
    GET DIAGNOSTICS v_n = ROW_COUNT;
    v_moved := v_moved + v_n;

    UPDATE steps s SET assignee_id = NULL
      FROM goals g WHERE g.id = s.goal_id AND g.space_id = p_space AND s.assignee_id = p_user;

    UPDATE events SET space_id = v_personal WHERE space_id = p_space AND owner_id = p_user;
    UPDATE documents SET space_id = v_personal, goal_id = NULL WHERE space_id = p_space AND owner_id = p_user;

    DELETE FROM memberships WHERE space_id = p_space AND user_id = p_user;
    RETURN v_moved;
END;
$$;

CREATE FUNCTION app_delete_team(p_space uuid) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_kind  text;
    v_role  text := app_space_role(p_space);
    v_goal  uuid;
    v_moved integer := 0;
BEGIN
    SELECT kind INTO v_kind FROM spaces WHERE id = p_space FOR UPDATE;
    IF v_kind IS DISTINCT FROM 'team' OR v_role IS NULL THEN
        RAISE EXCEPTION 'team not found' USING ERRCODE = 'P0002';
    END IF;
    IF v_role <> 'owner' THEN
        RAISE EXCEPTION 'only the team owner can delete the team' USING ERRCODE = '42501';
    END IF;

    FOR v_goal IN SELECT id FROM goals WHERE space_id = p_space LOOP
        v_moved := v_moved + app_return_goal_internal(v_goal);
    END LOOP;

    UPDATE events e
       SET space_id = (SELECT p.id FROM spaces p WHERE p.kind = 'personal' AND p.owner_id = e.owner_id)
     WHERE e.space_id = p_space;
    UPDATE documents d
       SET space_id = (SELECT p.id FROM spaces p WHERE p.kind = 'personal' AND p.owner_id = d.owner_id),
           goal_id  = NULL
     WHERE d.space_id = p_space;

    DELETE FROM invitations WHERE space_id = p_space;
    DELETE FROM spaces WHERE id = p_space;  -- memberships go with it (ON DELETE CASCADE); nothing else is left
    RETURN v_moved;
END;
$$;

DROP POLICY spaces_member ON spaces;
CREATE POLICY spaces_read ON spaces FOR SELECT
    USING (id IN (SELECT app_user_space_ids()));
CREATE POLICY spaces_rename ON spaces FOR UPDATE
    USING (owner_id = app_current_user_id())
    WITH CHECK (owner_id = app_current_user_id());

REVOKE EXECUTE ON FUNCTION app_return_goal_internal(uuid) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION app_unshare_goal(uuid), app_release_member(uuid, uuid), app_delete_team(uuid)
    FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_unshare_goal(uuid), app_release_member(uuid, uuid), app_delete_team(uuid)
    TO pilot_app;
"""

DOWNGRADE_SQL = """
DROP POLICY IF EXISTS spaces_read ON spaces;
DROP POLICY IF EXISTS spaces_rename ON spaces;
CREATE POLICY spaces_member ON spaces
    USING (id IN (SELECT app_user_space_ids()))
    WITH CHECK (owner_id = app_current_user_id());
DROP FUNCTION IF EXISTS app_delete_team(uuid);
DROP FUNCTION IF EXISTS app_release_member(uuid, uuid);
DROP FUNCTION IF EXISTS app_unshare_goal(uuid);
DROP FUNCTION IF EXISTS app_return_goal_internal(uuid);
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
