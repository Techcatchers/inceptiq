"""The FastAPI app (PRD 13 §7): built-in or vendor auth, the plugin registry, the
database, the profile, integrations and connect routes, change requests, questions and
Simulate, RFC 9457 errors, a health check, structured logs."""

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core import llm, queue
from core.api import problems
from core.api.auth.config import AuthSettings
from core.api.auth.gate import make_auth_middleware
from core.api.auth.router import make_auth_router
from core.api.auth.vendor import VendorAuth
from core.api.business_users import router as business_users_router
from core.api.connect import router as connect_router
from core.api.contracts import router as contracts_router
from core.api.cr_control import router as cr_control_router
from core.api.cr_create import router as cr_create_router
from core.api.crs import router as crs_router
from core.api.integrations import router as integrations_router
from core.api.kb import router as kb_router
from core.api.kb_decisions import router as kb_decisions_router
from core.api.notices import router as notices_router
from core.api.profile import router as profile_router
from core.api.questions import router as questions_router
from core.api.request_log import log_requests
from core.api.simulate import router as simulate_router
from core.api.suggestions import router as suggestions_router
from core.api.tables import router as tables_router
from core.api.tickets import router as tickets_router
from core.db import dispose_engine, init_engine
from core.integrations import Registry
from core.logging import configure_logging, get_logger
from core.settings import Settings

CORS_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
CORS_HEADERS = ("Authorization", "Content-Type", "Idempotency-Key")
"""What the web sends (``web/lib/api/client.ts``)."""


def create_app(
    auth: AuthSettings | None = None, vendor: VendorAuth | None = None
) -> FastAPI:
    """Build the app. Bad auth config raises here, so the process never starts half-open.
    Tests pass ``vendor`` to fake the vendor's session endpoint."""
    auth_settings = auth or AuthSettings()
    if vendor is None and auth_settings.custom_auth:
        vendor = VendorAuth(auth_settings.custom_auth)

    @asynccontextmanager
    async def lifespan(running: FastAPI) -> AsyncGenerator[None]:
        settings = Settings()
        if settings.public_url is None and not auth_settings.is_local:
            # Off a developer's machine, forwarded headers are never trusted for links.
            msg = "IQ_PUBLIC_URL is required outside local development"
            raise ValueError(msg)
        if settings.db_echo and not auth_settings.is_local:
            msg = (
                "IQ_DB_ECHO logs every bound value, tokens included: it is allowed only"
                " with ENVIRONMENT=development"
            )
            raise ValueError(msg)
        configure_logging(
            json_format=settings.log_format == "json", level=settings.log_level
        )
        llm.router()  # an unset or invalid model variable stops the api, named
        # A broken or misconfigured plugin raises here, so the process doesn't start.
        registry = Registry.load(
            settings.plugins_enabled, os.environ, guard=settings.guard
        )
        running.state.registry = registry
        running.state.settings = settings
        init_engine(settings.database_url, echo=settings.db_echo)
        await queue.connect(settings.redis_url)  # unreachable raises: no fallback
        get_logger("api").info(
            "app.started",
            auth_mode=auth_settings.mode,
            plugins={pid: mode.value for pid, mode in registry.modes().items()},
        )
        try:
            yield
        finally:
            try:
                await registry.aclose()
            finally:
                await queue.disconnect()
                await dispose_engine()

    application = FastAPI(title="INCEPTIQ", lifespan=lifespan)
    application.state.auth = auth_settings
    application.middleware("http")(make_auth_middleware(auth_settings, vendor))
    if auth_settings.is_local:
        # Local only: the web and the API may sit on different tunnel domains.
        # It runs before the auth gate, so a preflight is answered, not refused.
        # Safe there because the session cookie is SameSite=Lax, so another site's
        # fetch never carries it.
        application.add_middleware(
            CORSMiddleware,
            allow_origin_regex=".*",
            allow_credentials=True,
            allow_methods=list(CORS_METHODS),
            allow_headers=list(CORS_HEADERS),
        )
    application.middleware("http")(log_requests)  # added last, so it runs first
    for router in (
        make_auth_router(auth_settings, vendor),
        profile_router,
        business_users_router,
        integrations_router,
        connect_router,
        tables_router,
        tickets_router,
        cr_create_router,
        crs_router,
        cr_control_router,
        questions_router,
        notices_router,
        simulate_router,
        contracts_router,
        suggestions_router,
        kb_router,
        kb_decisions_router,
    ):
        application.include_router(router)
    problems.install(application)

    @application.get("/api/health", operation_id="health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
