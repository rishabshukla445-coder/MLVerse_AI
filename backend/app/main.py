import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import auth, explorer, lessons, practice, tutor
from app.api.v1.routes import router as v1_router
from app.core.config import get_settings
from app.core.errors import register_error_handling
from app.core.security import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.db.migrate import run_migrations
from app.db.seed import seed_syllabus
from app.db.session import get_session_factory

logger = logging.getLogger("mlverse")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.validate_for_startup()
    if settings.auto_migrate:
        run_migrations()
        with get_session_factory()() as db:
            seed_syllabus(db)
    if not settings.ai_tutor_enabled:
        logger.info("GROQ_API_KEY not set: AI Tutor is disabled.")
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    public = settings.app_env != "production"  # no interactive API docs in production
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if public else None,
        redoc_url="/redoc" if public else None,
        openapi_url="/openapi.json" if public else None,
    )

    # Innermost first: body limit, CORS, security headers (outermost of the three).
    app.add_middleware(BodySizeLimitMiddleware, settings=settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=settings.cors_allow_header_list,
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(SecurityHeadersMiddleware, settings=settings)
    register_error_handling(app)
    app.include_router(v1_router, prefix=settings.api_v1_prefix)
    for r in (lessons.router, practice.router, tutor.router, explorer.router, auth.router):
        app.include_router(r, prefix=settings.api_v1_prefix)
    return app


app = create_app()
