"""FastAPI application factory, lifespan management, and root metadata endpoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import Settings, get_settings, validate_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import get_logger, setup_logging
from app.database.session import engine, init_db
from app.dependencies import AppSettings
from app.schemas.common import RootResponse

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup validation, database initialization, and graceful shutdown."""
    settings: Settings = validate_settings(get_settings())
    setup_logging(settings.LOG_LEVEL)
    init_db(engine)

    logger.info(
        "Starting %s v%s (env=%s, db_backend=%s, llm_configured=%s)",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.APP_ENV,
        settings.database_backend,
        settings.LLM_API_KEY is not None,
    )
    try:
        yield
    finally:
        engine.dispose()
        logger.info("Shutting down %s", settings.APP_NAME)


def create_app() -> FastAPI:
    """Create and configure the LeadFlow AI FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title=settings.APP_NAME,
        description=settings.APP_DESCRIPTION,
        version=settings.API_VERSION,
        # Keep Starlette debug mode disabled so centralized handlers always sanitize 500 responses.
        debug=False,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    register_exception_handlers(application)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(api_router, prefix=settings.API_V1_PREFIX)

    @application.get(
        "/",
        response_model=RootResponse,
        status_code=status.HTTP_200_OK,
        tags=["System"],
        summary="Application metadata",
    )
    def root(active_settings: AppSettings) -> RootResponse:
        """Return high-level LeadFlow AI application metadata."""
        return RootResponse(
            name=active_settings.APP_NAME,
            description=active_settings.APP_DESCRIPTION,
            version=active_settings.APP_VERSION,
            api_version=active_settings.API_VERSION,
            environment=active_settings.APP_ENV,
            docs_url="/docs",
            redoc_url="/redoc",
        )

    return application


app = create_app()
