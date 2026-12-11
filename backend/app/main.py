"""
main.py — Creates the FastAPI app: settings, logging, errors, abuse guard, CORS, security headers, routers.

Called by: uvicorn (`uv run uvicorn app.main:app --reload`) and the Dockerfile
Calls:     core/*, api/routes/*, jobs/reminders.py (the reminder job, in the lifespan)
Tested in: tests/unit/api/test_app_security.py (starts, health, CORS, headers, production refusals)

Production (APP_ENV=production): the app refuses to start while Settings.production_problems() is
not empty (local sign-in, http/localhost FRONTEND_URL, owner DB role, DEBUG logs, ...); /docs,
/redoc and /openapi.json are off. The API sets no cookies: sign-in is a Bearer token, so CORS does
not allow credentials and only FRONTEND_URL may call it from a browser.

Read this file first: it is the table of contents of the backend. Every route the API
offers is registered below, under the /api/v1 prefix.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    admin_routes,
    calendar_routes,
    chat_routes,
    document_routes,
    event_routes,
    feedback_routes,
    goal_routes,
    health_routes,
    me_routes,
    plan_change_routes,
    progress_routes,
    public_routes,
    session_routes,
    team_routes,
    voice_routes,
)
from app.core.abuse_guard import GuardLimits, add_abuse_guard
from app.core.config import get_settings
from app.core.error_reporting import init_error_reporting
from app.core.errors import add_error_handlers
from app.core.logging import configure_logging
from app.core.network import force_ipv4
from app.core.security_headers import add_security_headers
from app.jobs.reminders import start_scheduler, stop_scheduler

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """The reminder job runs while the app runs (jobs/reminders.py; REMINDER_ENGINE_ENABLED=false: off)."""
    scheduler = start_scheduler()
    try:
        yield
    finally:
        stop_scheduler(scheduler)


def create_app() -> FastAPI:
    settings = get_settings()
    force_ipv4(settings.net_force_ipv4)  # NET_FORCE_IPV4: broken-IPv6 networks (local development)
    configure_logging(settings.log_level)
    problems = settings.production_problems()
    if problems:
        raise RuntimeError("Not safe for production:\n- " + "\n- ".join(problems))

    init_error_reporting(settings)  # off without SENTRY_DSN; never sends secrets or users' text

    docs = not settings.is_production
    app = FastAPI(
        title="AIm API",
        version="0.1.0",
        description="Agentic planner for any goal",
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
        lifespan=lifespan,
    )
    add_abuse_guard(  # inside CORS, so a browser can read the friendly 429 / 413
        app,
        GuardLimits(
            per_minute=settings.rate_limit_per_minute,
            public_per_minute=settings.rate_limit_public_per_minute,
            account_per_minute=settings.rate_limit_account_per_minute,
            max_body_bytes=settings.max_body_bytes,
            trusted_proxy_hops=settings.trusted_proxy_hops,
        ),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_url],
        allow_credentials=False,  # Bearer tokens, no cookies
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=600,
    )
    add_security_headers(app, hsts=settings.is_production)
    add_error_handlers(app)

    for router in (
        health_routes.router,
        public_routes.router,
        me_routes.router,
        goal_routes.router,
        goal_routes.revisions_router,
        event_routes.router,
        calendar_routes.router,
        chat_routes.router,
        chat_routes.chats_router,
        plan_change_routes.router,
        session_routes.router,
        document_routes.router,
        progress_routes.router,
        team_routes.router,
        admin_routes.router,
        feedback_routes.router,
        voice_routes.router,
    ):
        app.include_router(router, prefix=API_PREFIX)

    logging.getLogger(__name__).info(
        "AIm API started (env=%s, auth=%s)", settings.app_env, settings.auth_mode
    )
    return app


app = create_app()
