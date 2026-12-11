"""
0020_life_areas.py — Life areas for personal goals (AIm v2): every goal has an area (Office, Learning,
Travel, Fitness, Family, Personal) and the user can rename the areas.

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0019

  goals.area              office | learning | travel | fitness | family | personal, or NULL for a
                          team goal. Existing personal goals get an area from their domain/title
                          words (the same rules as skills/life_areas.area_for, simplified).
  preferences.area_names  {"office": "Work", ...}: the user's own names (empty = the defaults).

Row-level security: unchanged; the existing policies on goals and preferences cover the new columns.
ADDITIVE: new nullable / defaulted columns; the previous app version keeps working.

Called by: models/goal.py, models/preferences (user_repository), services/goal_service.py
Tested in: tests/integration/test_life_areas.py
"""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

UPGRADE_SQL = r"""
ALTER TABLE goals ADD COLUMN area varchar(16)
    CHECK (area IS NULL OR area IN ('office', 'learning', 'travel', 'fitness', 'family', 'personal'));

UPDATE goals g SET area = CASE
    WHEN concat_ws(' ', g.domain, g.title) ~* '\m(trip|travel|holiday|vacation|tour|itinerary|visa|flight|trek|honeymoon)\M' THEN 'travel'
    WHEN concat_ws(' ', g.domain, g.title) ~* '\m(fitness|run|running|5k|10k|marathon|gym|workout|yoga|weight|swim|cycling|health)\M' THEN 'fitness'
    WHEN concat_ws(' ', g.domain, g.title) ~* '\m(exam|study|gate|upsc|cat|jee|neet|course|learn|learning|language|thesis|certification|school|college)\M' THEN 'learning'
    WHEN concat_ws(' ', g.domain, g.title) ~* '\m(office|work|client|deliverable|job|career|project|launch|interview|business|startup|meeting)\M' THEN 'office'
    WHEN concat_ws(' ', g.domain, g.title) ~* '\m(wedding|family|parent|parents|kid|kids|child|children|birthday|anniversary|baby|home|moving|house)\M' THEN 'family'
    ELSE 'personal'
END
FROM spaces s
WHERE s.id = g.space_id AND s.kind = 'personal';

ALTER TABLE preferences ADD COLUMN area_names jsonb NOT NULL DEFAULT '{}'::jsonb
    CHECK (jsonb_typeof(area_names) = 'object');
"""

DOWNGRADE_SQL = """
ALTER TABLE preferences DROP COLUMN IF EXISTS area_names;
ALTER TABLE goals DROP COLUMN IF EXISTS area;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
