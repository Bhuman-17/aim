# tests/perf/

Measurements run by hand, not by pytest (no `test_` files here).

- `measure_upload_memory.py`: peak memory of one 300-page, ~15 MB PDF upload with a fake embedder,
  each case in a fresh process. Run: `cd backend && uv run python -m tests.perf.measure_upload_memory`.
  Results on 7 Dec 2026 (Windows, Python 3.13), upload only (whole process in brackets):

  | Case | Chunks | Before (one big embed, float lists) | After (groups of 480, 4-byte floats) |
  | --- | --- | --- | --- |
  | text-heavy (worst case) | 17,043 | +1,041 MB (1,181 MB) | +182 MB (323 MB) |
  | image-heavy (typical) | 900 | +43 MB (184 MB) | +45 MB (186 MB) |

  The API process with everything imported uses about 152 MB, so the worst case peaks near 335 MB,
  under 512 MB. The database insert is stubbed here (it now flushes 500 rows at a time).
