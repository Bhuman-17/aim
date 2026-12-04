"""
0004_documents_chunks.py — Uploaded notes (PDFs) and their page-tagged chunks for retrieval (RAG).

Run with:  cd backend && uv run alembic upgrade head   (uses DB_MIGRATION_URL, the owner role)
Undo with: uv run alembic downgrade 0003

  documents  one uploaded file: who owns it, which space it is in, optionally which goal it belongs to.
  chunks     ~1,000-character pieces of ONE page each (so every answer can cite "p. N"), with
             an embedding (pgvector, 1536 dimensions, text-embedding-3-small) for meaning search and
             a generated tsvector for keyword search. rag/retriever.py fuses the two (RRF).

Row-level security: a document is visible to the members of its space (a personal space = only you),
like events; only its owner may add or change it. Chunks follow their document. The `vector`
extension already exists on the database (created by the owner).
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE documents (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    space_id    uuid NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
    owner_id    uuid NOT NULL REFERENCES users(id),
    goal_id     uuid REFERENCES goals(id) ON DELETE SET NULL,
    title       varchar(300) NOT NULL,
    filename    varchar(300) NOT NULL,
    page_count  integer NOT NULL CHECK (page_count >= 0),
    size_bytes  integer NOT NULL CHECK (size_bytes >= 0),
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_documents_space ON documents (space_id);
CREATE INDEX ix_documents_owner ON documents (owner_id);

CREATE TABLE chunks (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id  uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page         integer NOT NULL CHECK (page >= 1),
    position     integer NOT NULL CHECK (position >= 0),
    text         text NOT NULL,
    embedding    vector(1536) NOT NULL,
    tsv          tsvector GENERATED ALWAYS AS (to_tsvector('english'::regconfig, text)) STORED,
    UNIQUE (document_id, position)
);
CREATE INDEX ix_chunks_document ON chunks (document_id);
CREATE INDEX ix_chunks_tsv ON chunks USING gin (tsv);
CREATE INDEX ix_chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops);

GRANT SELECT, INSERT, UPDATE, DELETE ON documents, chunks TO pilot_app;

ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks    ENABLE ROW LEVEL SECURITY;

CREATE POLICY documents_in_my_spaces ON documents
    USING (space_id IN (SELECT app_user_space_ids()))
    WITH CHECK (space_id IN (SELECT app_user_space_ids()) AND owner_id = app_current_user_id());

-- Chunks inherit visibility from their document (the subquery is itself filtered by its policy);
-- only the document's owner may write them.
CREATE POLICY chunks_via_document ON chunks
    USING (document_id IN (SELECT id FROM documents))
    WITH CHECK (document_id IN (SELECT id FROM documents WHERE owner_id = app_current_user_id()));
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS chunks;
DROP TABLE IF EXISTS documents;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
