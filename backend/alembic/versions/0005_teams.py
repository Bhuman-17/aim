"""
0005_teams.py — Teams-lite: invitations, safe membership rules, and busy/free-only views of teammates.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0004

  invitations         an invite to a team space by email: only a hash of the token is stored; it
                      expires after 7 days and can be accepted once, by the invited email only.
  app_space_role      the caller's role in a space (owner | lead | member | viewer | NULL).
  app_create_team     creates a team space with the caller as owner (one call, so the owner row
                      can be written before the caller is a member).
  app_accept_invite   joins the team for a valid, unexpired invite sent to the caller's email.
  app_team_members    names, emails and roles of a team the caller belongs to.
  app_team_busy       for a team the caller belongs to: each member's BUSY TIMES ONLY (start, end,
                      repeat rule, and whether it is an event or a planned session) from their own
                      events in any space and their planned sessions. Ranges are capped at 62 days.
                      No titles, no ids, no descriptions, no space: teammates see busy/free only.

Membership rules (fixes a hole in 0001, where any member could add people or change roles):
reading stays "my spaces"; adding, changing or removing members needs owner or lead; nobody can
create, change or remove an owner row through the app; anyone may leave a team (not the owner).
Personal events never become visible: they live in the owner's personal space, which has no
other members, and app_team_busy returns times only.
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE TABLE invitations (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    space_id     uuid NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
    email        varchar(320) NOT NULL CHECK (email = lower(email) AND position('@' IN email) > 1),
    role         varchar(16) NOT NULL CHECK (role IN ('lead', 'member', 'viewer')),
    token_hash   varchar(64) NOT NULL UNIQUE,
    invited_by   uuid NOT NULL REFERENCES users(id),
    created_at   timestamptz NOT NULL DEFAULT now(),
    expires_at   timestamptz NOT NULL,
    accepted_at  timestamptz,
    accepted_by  uuid REFERENCES users(id)
);
CREATE INDEX ix_invitations_space ON invitations (space_id);

CREATE FUNCTION app_space_role(p_space uuid) RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT role FROM memberships WHERE space_id = p_space AND user_id = app_current_user_id()
$$;

CREATE FUNCTION app_create_team(p_name text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_user  uuid := app_current_user_id();
    v_space uuid;
BEGIN
    IF v_user IS NULL THEN
        RAISE EXCEPTION 'not signed in' USING ERRCODE = '42501';
    END IF;
    IF length(btrim(coalesce(p_name, ''))) = 0 OR length(p_name) > 200 THEN
        RAISE EXCEPTION 'team name must be 1-200 characters' USING ERRCODE = '22023';
    END IF;
    INSERT INTO spaces (kind, name, owner_id) VALUES ('team', btrim(p_name), v_user) RETURNING id INTO v_space;
    INSERT INTO memberships (space_id, user_id, role) VALUES (v_space, v_user, 'owner');
    RETURN v_space;
END;
$$;

CREATE FUNCTION app_accept_invite(p_token_hash text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_user   uuid := app_current_user_id();
    v_email  text;
    v_invite invitations%ROWTYPE;
BEGIN
    SELECT lower(email) INTO v_email FROM users WHERE id = v_user;
    SELECT * INTO v_invite FROM invitations WHERE token_hash = p_token_hash FOR UPDATE;
    IF v_invite.id IS NULL OR v_invite.accepted_at IS NOT NULL OR v_invite.expires_at < now() THEN
        RAISE EXCEPTION 'invite not valid' USING ERRCODE = 'P0002';
    END IF;
    IF v_email IS NULL OR v_email <> v_invite.email THEN
        RAISE EXCEPTION 'invite is for another email' USING ERRCODE = '42501';
    END IF;
    INSERT INTO memberships (space_id, user_id, role) VALUES (v_invite.space_id, v_user, v_invite.role)
    ON CONFLICT (space_id, user_id) DO NOTHING;
    UPDATE invitations SET accepted_at = now(), accepted_by = v_user WHERE id = v_invite.id;
    RETURN v_invite.space_id;
END;
$$;

CREATE FUNCTION app_team_members(p_space uuid)
RETURNS TABLE (user_id uuid, display_name text, email text, role text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT u.id, u.display_name::text, u.email::text, m.role::text
    FROM memberships m JOIN users u ON u.id = m.user_id
    WHERE m.space_id = p_space
      AND EXISTS (SELECT 1 FROM memberships me WHERE me.space_id = p_space AND me.user_id = app_current_user_id())
    ORDER BY CASE m.role WHEN 'owner' THEN 0 WHEN 'lead' THEN 1 WHEN 'member' THEN 2 ELSE 3 END, u.display_name
$$;

CREATE FUNCTION app_team_busy(p_space uuid, p_start timestamptz, p_end timestamptz)
RETURNS TABLE (user_id uuid, starts_at timestamptz, ends_at timestamptz, recurrence text,
               skipped_starts timestamptz[], source text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    WITH team AS (
        SELECT m.user_id FROM memberships m
        WHERE m.space_id = p_space
          AND EXISTS (SELECT 1 FROM memberships me
                      WHERE me.space_id = p_space AND me.user_id = app_current_user_id())
          AND p_end > p_start AND p_end - p_start <= interval '62 days'
    )
    SELECT e.owner_id, e.starts_at, e.ends_at, e.recurrence::text, e.skipped_starts, 'event'::text
    FROM events e JOIN team t ON t.user_id = e.owner_id
    WHERE e.recurrence IS NOT NULL OR (e.starts_at < p_end AND e.ends_at > p_start)
    UNION ALL
    SELECT ws.user_id, ws.starts_at, ws.ends_at, NULL::text, NULL::timestamptz[], 'session'::text
    FROM work_sessions ws JOIN team t ON t.user_id = ws.user_id
    WHERE ws.status = 'planned' AND ws.starts_at < p_end AND ws.ends_at > p_start
$$;

DROP POLICY memberships_member ON memberships;
CREATE POLICY memberships_read ON memberships FOR SELECT
    USING (space_id IN (SELECT app_user_space_ids()));
CREATE POLICY memberships_add ON memberships FOR INSERT
    WITH CHECK (app_space_role(space_id) IN ('owner', 'lead') AND role <> 'owner');
CREATE POLICY memberships_change ON memberships FOR UPDATE
    USING (app_space_role(space_id) IN ('owner', 'lead') AND role <> 'owner')
    WITH CHECK (app_space_role(space_id) IN ('owner', 'lead') AND role <> 'owner');
CREATE POLICY memberships_remove ON memberships FOR DELETE
    USING (role <> 'owner' AND (app_space_role(space_id) IN ('owner', 'lead') OR user_id = app_current_user_id()));

ALTER TABLE invitations ENABLE ROW LEVEL SECURITY;
CREATE POLICY invitations_by_leads ON invitations
    USING (app_space_role(space_id) IN ('owner', 'lead'))
    WITH CHECK (app_space_role(space_id) IN ('owner', 'lead') AND invited_by = app_current_user_id());

GRANT SELECT, INSERT, UPDATE, DELETE ON invitations TO pilot_app;
GRANT EXECUTE ON FUNCTION app_space_role(uuid), app_create_team(text), app_accept_invite(text),
    app_team_members(uuid), app_team_busy(uuid, timestamptz, timestamptz) TO pilot_app;
REVOKE EXECUTE ON FUNCTION app_space_role(uuid), app_create_team(text), app_accept_invite(text),
    app_team_members(uuid), app_team_busy(uuid, timestamptz, timestamptz) FROM PUBLIC;
"""

DOWNGRADE_SQL = """
DROP POLICY IF EXISTS memberships_read ON memberships;
DROP POLICY IF EXISTS memberships_add ON memberships;
DROP POLICY IF EXISTS memberships_change ON memberships;
DROP POLICY IF EXISTS memberships_remove ON memberships;
CREATE POLICY memberships_member ON memberships
    USING (space_id IN (SELECT app_user_space_ids()))
    WITH CHECK (space_id IN (SELECT app_user_space_ids()));
DROP FUNCTION IF EXISTS app_team_busy(uuid, timestamptz, timestamptz);
DROP FUNCTION IF EXISTS app_team_members(uuid);
DROP FUNCTION IF EXISTS app_accept_invite(text);
DROP FUNCTION IF EXISTS app_create_team(text);
DROP TABLE IF EXISTS invitations;
DROP FUNCTION IF EXISTS app_space_role(uuid);
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
