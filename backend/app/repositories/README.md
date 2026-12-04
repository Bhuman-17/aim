# app/repositories/

All SQL lives here (`<subject>_repository.py`). Functions take a database session and return models. Row-level security already filters by user; filters here are for meaning, not security.

- `document_repository.py`: documents and chunks; `keyword_search` (tsvector) and `vector_search` (pgvector cosine) each return ranked chunk ids for `rag/retriever.py`.
