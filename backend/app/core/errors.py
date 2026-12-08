"""
errors.py — AIm's own error types and how each becomes an HTTP response.

Called by: services raise these; app/main.py registers `add_error_handlers`
Calls:     FastAPI
Tested in: tests/integration/test_errors.py (Day 2)

Why: services should not know about HTTP. A service raises NotFoundError("Goal");
this file turns it into a clean 404 with a readable message, never a raw stack trace.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class PilotError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(PilotError):
    status_code = 404
    code = "not_found"

    def __init__(self, thing: str) -> None:
        super().__init__(f"{thing} not found.")


class NoStoredFileError(PilotError):
    """The document exists and is yours, but its original PDF was not kept (or can't be reached)."""

    status_code = 404
    code = "no_file"


class ForbiddenError(PilotError):
    status_code = 403
    code = "forbidden"


class ValidationFailedError(PilotError):
    status_code = 422
    code = "validation_failed"


class ConflictError(PilotError):
    """The data changed since the user looked at it (e.g. a re-plan proposal went stale)."""

    status_code = 409
    code = "conflict"


class UsageLimitError(PilotError):
    """A daily AI limit is used up (core/usage_limit.py). Friendly: it says what still works."""

    status_code = 429
    code = "limit_reached"


class UnauthorizedError(PilotError):
    status_code = 401
    code = "unauthorized"


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(PilotError)
    async def handle_pilot_error(_: Request, error: PilotError) -> JSONResponse:
        return JSONResponse(
            status_code=error.status_code, content={"code": error.code, "message": error.message}
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, error: Exception) -> JSONResponse:
        logger.exception("Unexpected error: %s", type(error).__name__)
        return JSONResponse(status_code=500, content={"code": "internal", "message": "Something went wrong."})
