"""
0009_document_file_key.py — Remembers where an uploaded PDF's original file is kept (Cloudflare R2).

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0008

ADDITIVE: one new nullable column, documents.file_key (the R2 object key,
users/<user id>/documents/<document id>.pdf). NULL means "no stored file": every document uploaded
before this migration, any upload while R2 is not configured, and any upload where R2 failed.
Those documents keep working exactly as before; they just can't be opened as a PDF.

No policy or grant changes: row-level security on documents is per row, and pilot_app's table-level
SELECT/INSERT/UPDATE/DELETE (0004) already covers the new column. The previous app version keeps
working: it never reads or writes the column.

Called by: alembic (`upgrade head`)
Tested in: tests/integration/test_document_files.py (runs only once the database is at 0009)
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE documents ADD COLUMN file_key varchar(300)")


def downgrade() -> None:
    op.execute("ALTER TABLE documents DROP COLUMN file_key")
