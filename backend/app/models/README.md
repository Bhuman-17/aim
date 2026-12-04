# app/models/

One file per table (or two closely related tables). Must match the migrations in `alembic/versions/`. Change a table = change the model AND add a migration.

- `document.py`: `documents` (uploaded PDFs) and `chunks` (page-tagged text, `embedding vector(1536)`, generated `tsv`). Day 4, migration 0004.
