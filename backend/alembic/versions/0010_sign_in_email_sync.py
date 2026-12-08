"""
0010_sign_in_email_sync.py — Every sign-in keeps the user's VERIFIED email up to date.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0009

Why: app_get_or_create_user (0001) saves the email only when the user row is created. Someone whose
first Auth0 sign-in had email_verified=false got no email, and verifying later never filled it in,
so team invites to them could never be accepted (app_accept_invite matches users.email).

ADDITIVE: no table, column, policy or data changes; app_get_or_create_user is unchanged, so the
previous app version keeps working. It adds one function (granted to pilot_app) and one index.

  app_sign_in(sub, email, name) -> (user_id, email_status)
      Finds or creates the user exactly like app_get_or_create_user, but never stores the email
      there; then, when `email` is given, makes it the user's email unless another user already has
      it. The CALLER passes an email only when the token said email_verified is exactly true
      (core/security.py); this function trusts that and normalises it (trim + lower case).
      email_status:
        'none'       no email given (unverified token, or none in the token): nothing changes
        'unchanged'  the user already has this email
        'updated'    the email was empty or different and is now this one
        'taken'      another AIm user has this email: nothing changes (the app logs it)
      A transaction-scoped advisory lock per email makes two simultaneous sign-ins with the same
      address take turns, so they can't both claim it.
  users_email_lower_idx  index on lower(email), for the "is it taken?" check.

Called by: app/db/session.py (get_or_create_user_id) <- api/deps.py, on every request
Tested in: tests/integration/test_email_sync.py (runs only once the database is at 0010)
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE INDEX IF NOT EXISTS users_email_lower_idx ON users (lower(email));

CREATE FUNCTION app_sign_in(p_sub text, p_email text, p_name text)
RETURNS TABLE (user_id uuid, email_status text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_user_id uuid;
    v_current text;
    v_email   text := lower(btrim(coalesce(p_email, '')));
BEGIN
    v_user_id := app_get_or_create_user(p_sub, NULL, p_name);

    IF v_email = '' OR position('@' IN v_email) < 2 OR length(v_email) > 320 THEN
        RETURN QUERY SELECT v_user_id, 'none'::text;
        RETURN;
    END IF;

    SELECT lower(u.email) INTO v_current FROM users u WHERE u.id = v_user_id;
    IF v_current IS NOT DISTINCT FROM v_email THEN
        RETURN QUERY SELECT v_user_id, 'unchanged'::text;
        RETURN;
    END IF;

    PERFORM pg_advisory_xact_lock(hashtext('aim:user-email:' || v_email));
    IF EXISTS (SELECT 1 FROM users u WHERE lower(u.email) = v_email AND u.id <> v_user_id) THEN
        RETURN QUERY SELECT v_user_id, 'taken'::text;
        RETURN;
    END IF;

    UPDATE users SET email = v_email WHERE id = v_user_id;
    RETURN QUERY SELECT v_user_id, 'updated'::text;
END;
$$;

REVOKE EXECUTE ON FUNCTION app_sign_in(text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_sign_in(text, text, text) TO pilot_app;
"""

DOWNGRADE_SQL = """
DROP FUNCTION IF EXISTS app_sign_in(text, text, text);
DROP INDEX IF EXISTS users_email_lower_idx;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
