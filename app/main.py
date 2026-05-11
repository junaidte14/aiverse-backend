"""
FastAPI AI Backend - Main Application
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.api.v1.api import api_router
from app.core.config import settings
from app.core.error_reporting import (
    logger,
    log_startup,
    log_shutdown,
    request_logging_middleware,
    app_exception_handler,
    validation_exception_handler,
    generic_exception_handler,
)
from app.core.exceptions import AppException

from app.db.session import close_db
from app.db.utils import (
    check_database_connection,
    get_database_info,
)

from app.services.rag.lightweight_embeddings import (
    get_embedding_function,
)


# =========================================================
# APPLICATION LIFESPAN
# =========================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application startup/shutdown lifecycle
    """

    try:

        # =====================================================
        # STARTUP LOGGING
        # =====================================================

        log_startup()

        # =====================================================
        # LOAD EMBEDDING MODEL
        # =====================================================

        logger.info("Initializing embedding model")

        get_embedding_function()

        logger.info("Embedding model loaded")

        # =====================================================
        # DATABASE CONNECTION CHECK
        # =====================================================

        logger.info("Checking database connection")

        db_connected = await check_database_connection()

        if db_connected:

            logger.info("Database connection successful")

            try:

                db_info = await get_database_info()

                logger.info(
                    f"PostgreSQL: "
                    f"{db_info.get('version', 'unknown')}"
                )

            except Exception:

                logger.warning(
                    "Could not retrieve database info"
                )

        else:

            logger.error(
                "Database connection failed"
            )

        logger.info("Application startup complete")

    except Exception:

        logger.exception(
            "Application startup failed"
        )

        raise

    yield

    # =========================================================
    # SHUTDOWN
    # =========================================================

    try:

        log_shutdown()

        await close_db()

        logger.info(
            "Database connections closed"
        )

    except Exception:

        logger.exception(
            "Shutdown cleanup failed"
        )


# =========================================================
# APPLICATION FACTORY
# =========================================================

def create_application() -> FastAPI:
    """
    Application factory
    """

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Production-ready AI backend",
        debug=settings.DEBUG,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # =====================================================
    # CORS
    # =====================================================

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "https://iversana.vercel.app",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # =====================================================
    # REQUEST LOGGING MIDDLEWARE
    # =====================================================

    app.middleware("http")(
        request_logging_middleware
    )

    # =====================================================
    # EXCEPTION HANDLERS
    # =====================================================

    app.add_exception_handler(
        AppException,
        app_exception_handler,
    )

    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )

    app.add_exception_handler(
        ValidationError,
        validation_exception_handler,
    )

    app.add_exception_handler(
        Exception,
        generic_exception_handler,
    )

    # =====================================================
    # ROUTERS
    # =====================================================

    app.include_router(
        api_router,
        prefix=settings.API_V1_PREFIX,
    )

    logger.info(
        "FastAPI application initialized"
    )

    return app


# =========================================================
# APPLICATION INSTANCE
# =========================================================

app = create_application()