"""
measure_upload_memory.py — Peak memory of one PDF upload (300 pages, ~15 MB), with a fake embedder.

Called by: a person, by hand:  cd backend && uv run python -m tests.perf.measure_upload_memory
Calls:     services/document_service.upload (the real code path: read, chunk, embed, build rows),
           tests/fakes/fake_embedder.py (1536 numbers per chunk, like text-embedding-3-small)
Tested in: (a measurement, not a test; tests/unit/services/test_upload_batches.py checks the results)

Why: the free API host has 512 MB of RAM. Each case runs in a FRESH Python process and reports
that process's peak memory (Windows: PeakWorkingSetSize; Linux: ru_maxrss), minus what the process
used before the upload started, so imports don't count. The database step is replaced by a stub that
keeps the rows (a real insert holds them too). No OpenAI call, no database, nothing written.

Cases:
  text    300 pages of dense text (~50 KB each): the worst case, ~17,000 chunks
  images  300 pages with ~48 KB of image data each and ~2 KB of text: a typical scanned-ish handout
"""

from __future__ import annotations

import ctypes
import os
import random
import subprocess
import sys
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace

PAGES = 300
TARGET_BYTES = 15 * 1024 * 1024 - 250_000  # just under the 15 MB upload limit


def peak_bytes() -> int:
    if sys.platform == "win32":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.K32GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(Counters),
            wintypes.DWORD,
        ]
        kernel32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        if not kernel32.K32GetProcessMemoryInfo(
            kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb
        ):
            raise OSError("GetProcessMemoryInfo failed")
        return int(counters.PeakWorkingSetSize)
    import resource

    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024


def _pdf(pages: list[tuple[str, bytes]]) -> bytes:
    """A valid PDF: each page has text (Helvetica) and, optionally, one image XObject of raw bytes."""
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    kids = []
    for text, image in pages:
        page_id, content_id, image_id = len(objects) + 1, len(objects) + 2, len(objects) + 3
        kids.append(f"{page_id} 0 R")
        ops = ["BT", "/F1 9 Tf", "11 TL", "40 800 Td"]
        ops += [f"({line}) Tj T*" for line in text.split("\n")]
        ops.append("ET")
        if image:
            ops.append("q 100 0 0 100 400 40 cm /Im1 Do Q")
        stream = "\n".join(ops).encode("latin-1")
        xobject = f"/XObject << /Im1 {image_id} 0 R >>" if image else ""
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Resources << /Font << /F1 3 0 R >> "
            f"{xobject} >> /Contents {content_id} 0 R >>".encode()
        )
        objects.append(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
        if image:
            objects.append(
                b"<< /Type /XObject /Subtype /Image /Width 128 /Height 128 /ColorSpace /DeviceRGB "
                b"/BitsPerComponent 8 /Filter /DCTDecode /Length "
                + str(len(image)).encode()
                + b" >>\nstream\n"
                + image
                + b"\nendstream"
            )
        else:
            objects.append(b"null")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(pages)} >>".encode()
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


WORDS = (
    "graph dynamic programming shortest path relational algebra normal form deadlock paging cache "
    "pipeline hazard regular language pumping lemma turing machine heap sort binary search tree"
).split()


def _text(rng: random.Random, chars: int) -> str:
    lines, line, size = [], [], 0
    while size < chars:
        word = rng.choice(WORDS)
        line.append(word)
        size += len(word) + 1
        if len(line) == 14:
            lines.append(" ".join(line))
            line = []
    lines.append(" ".join(line))
    return "\n".join(lines)


def build(case: str) -> bytes:
    rng = random.Random(7)
    if case == "text":
        per_page = int(TARGET_BYTES / PAGES / 1.08)  # leave room for the PDF syntax around the text
        return _pdf([(_text(rng, per_page), b"") for _ in range(PAGES)])
    image_bytes = int(TARGET_BYTES / PAGES) - 2_400
    return _pdf([(_text(rng, 2_000), rng.randbytes(image_bytes)) for _ in range(PAGES)])


def run_one(case: str) -> None:
    """In this (fresh) process: build the PDF, then measure one upload."""
    from app.core.user_context import UserContext
    from app.services import document_service
    from tests.fakes.fake_embedder import FakeEmbedder

    data = build(case)
    user = uuid.uuid4()

    @contextmanager
    def open_ctx():
        yield UserContext(db=None, user_id=user)  # type: ignore[arg-type]

    kept: list[object] = []

    def add_document(db, document, chunks):  # the DB step: keep the rows, like a real insert does
        kept.extend(chunks)
        document.id, document.created_at = uuid.uuid4(), datetime.now(UTC)
        return document

    document_service._check_target = lambda ctx, goal: SimpleNamespace(space_id=uuid.uuid4(), goal_id=None)  # type: ignore[assignment]
    document_service.document_repository.add_document = add_document  # type: ignore[assignment]
    embedder = FakeEmbedder()
    before = peak_bytes()
    out = document_service.upload(open_ctx, "big.pdf", data, embedder=lambda: embedder)
    after = peak_bytes()
    print(
        f"{case}: file {len(data) / 1048576:.1f} MB, {out.page_count} pages, {out.chunk_count} chunks, "
        f"{len(embedder.calls)} embed calls, peak during upload {(after - before) / 1048576:.0f} MB "
        f"(process peak {after / 1048576:.0f} MB)"
    )


if __name__ == "__main__":
    if len(sys.argv) == 2:
        os.environ.setdefault("AI_CALLS_PER_USER_PER_DAY", "0")  # measuring memory, not the cost guard
        os.environ.setdefault("AI_CALLS_PER_DAY", "0")
        run_one(sys.argv[1])
    else:
        for name in ("images", "text"):
            subprocess.run([sys.executable, "-m", "tests.perf.measure_upload_memory", name], check=True)
