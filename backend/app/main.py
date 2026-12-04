"""
main.py — Creates the FastAPI app: settings, logging, errors, CORS, routers.

Called by: uvicorn (`uv run uvicorn app.main:app --reload`) and the Dockerfile
Calls:     core/*, api/routes/*
Tested in: tests/integration/test_health.py (smoke test: the app starts and answers)

Read this file first: it is the table of contents of the backend. Every route the API
offers is registered below, under the /api/v1 prefix.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    calendar_routes,
    chat_routes,
    document_routes,
    event_routes,
    goal_routes,
    health_routes,
    me_routes,
    plan_change_routes,
    progress_routes,
    session_routes,
    team_routes,
)
from app.core.config import get_settings
from app.core.errors import add_error_handlers
from app.core.logging import configure_logging

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.auth_mode == "local" and settings.app_env == "production":
        raise RuntimeError("AUTH_MODE=local is not allowed in production. Set AUTH_MODE=auth0.")

    if settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.app_env, traces_sample_rate=0.1)

    app = FastAPI(title="AIm API", version="0.1.0", description="Agentic planner for any goal")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_url],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    add_error_handlers(app)

    for router in (
        health_routes.router,
        me_routes.router,
        goal_routes.router,
        event_routes.router,
        calendar_routes.router,
        chat_routes.router,
        plan_change_routes.router,
        session_routes.router,
        document_routes.router,
        progress_routes.router,
        team_routes.router,
    ):
        app.include_router(router, prefix=API_PREFIX)

    logging.getLogger(__name__).info(
        "AIm API started (env=%s, auth=%s)", settings.app_env, settings.auth_mode
    )
    return app


app = create_app()
