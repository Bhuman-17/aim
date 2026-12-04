# app/rag/

Retrieval over the user's own notes (uploaded PDFs). Called by `services/document_service.py`.

- `pdf_reader.py` — PDF bytes → the text of each page (pypdf). Refuses scanned, encrypted or huge files with a friendly message.
- `chunker.py` — pure: page texts → ~1,000-character chunks that never cross a page, with a little overlap. Every chunk keeps its page, so citations ("p. N") come from data, never from the model.
- `embedder.py` — text → 1536-number vectors (`text-embedding-3-small`) in batches. Tests use `tests/fakes/fake_embedder.py`.
- `fusion.py` — pure: Reciprocal Rank Fusion, `1 / (60 + rank)` summed across lists.
- `retriever.py` — keyword search (Postgres `tsvector`) + meaning search (pgvector), 24 candidates each → RRF → top 6 passages. SQL lives in `repositories/document_repository.py`; row-level security limits both searches to documents the user may see.

The question is embedded before any database transaction opens, so no transaction waits on the embeddings API.
