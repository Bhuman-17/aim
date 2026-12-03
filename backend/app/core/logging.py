"""
logging.py — One log format for the whole backend.

Called by: app/main.py (once, at start-up); every module then uses `logging.getLogger(__name__)`
Calls:     Python's standard logging module
Tested in: (not unit-tested; checked by the smoke test that starts the app)

Rule: never log secrets, tokens, full documents or users' private event titles.
Log ids and counts instead ("event 3f2a added, 2 conflicts").
"""

from __future__ import annotations

import logging
import sys

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
