"""
FastAPI AI Backend - Main Application

Updated with JWT authentication
"""

import logging
import traceback

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from app.api.v1.api import api_router
from app.core.config import settings
from app.core.error_handlers import (
    app_exception_handler,
    generic_exception_handler,
    validation_exception_handler,
)
from app.core.exceptions import AppException
from app.db.session import close_db
from app.db.utils import check_database_connection, get_database_info
from app.middleware.logging_middleware import LoggingMiddleware
from app.middleware.performance_middleware import PerformanceMiddleware
from app.services.rag.lightweight_embeddings import get_embedding_function
from app.utils.logger import logger


# =========================================================
# GLOBAL LOGGING CONFIGURATION
# =========================================================

logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    ),
)

# Reduce noisy third-party logs
logging.getLogger("uvicorn.access").setLevel(logging.INFO)
logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)

# Enable SQLAlchemy debug logs if needed
# logging.getLogger("sqlalchemy.engine").setLevel(logging.DEBUG)
logging.getLogger("httpcore").disabled = True

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events"""

    print("\n================================================")
    print(f"🚀 Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    print(f"📝 Environment: {settings.ENVIRONMENT}")
    print(f"🔧 Debug mode: {settings.DEBUG}")
    print("================================================\n")

    try:
        # =========================================================
        # PRELOAD EMBEDDING MODEL
        # =========================================================

        print("🧠 Initializing AI models...")
        get_embedding_function()
        print("✅ Embedding model loaded")

        # =========================================================
        # DATABASE CHECK
        # =========================================================

        print("🔍 Checking database connection...")

        db_connected = await check_database_connection()

        if db_connected:
            print("✅ Database connection successful")

            try:
                db_info = await get_database_info()
                print(
                    f"📊 PostgreSQL version: "
                    f"{db_info.get('version', 'unknown')}"
                )
            except Exception:
                print("⚠️ Could not retrieve database info")

        else:
            print("❌ Database connection failed!")

        print("\n================================================")
        print("✅ APPLICATION STARTUP COMPLETE")
        print("================================================\n")

    except Exception as e:

        print("\n================================================")
        print("💥 STARTUP FAILURE")
        print(f"TYPE: {type(e).__name__}")
        print(f"ERROR: {repr(e)}")
        print("TRACEBACK:")
        traceback.print_exc()
        print("================================================\n")

        raise

    yield

    print("\n================================================")
    print(f"👋 Shutting down {settings.APP_NAME}")
    print("================================================\n")

    try:
        await close_db()
        print("✅ Database connections closed")
    except Exception as e:
        print(f"⚠️ Failed to close database cleanly: {e}")


def create_application() -> FastAPI:
    """Application factory pattern"""

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="""
        A production-ready FastAPI backend for AI applications.
        
        ## Features
        * **JWT Authentication** with access and refresh tokens
        * **Role-Based Access Control** (RBAC)
        * **Password Management** (change, reset, verification)
        * **Email Verification** workflow
        * **OAuth2 Password Flow** for Swagger UI
        * **Database Integration** with PostgreSQL
        * **Async Operations** for high performance
        * **Repository Pattern** for clean data access
        * **Advanced Validation** with Pydantic
        * **Comprehensive Error Handling**
        * **Structured Logging**
        
        ## Authentication
        
        1. **Register**: POST /api/v1/auth/register
        2. **Login**: POST /api/v1/auth/login
        3. **Use Token**: Add `Authorization: Bearer <token>` header
        4. **Refresh**: POST /api/v1/auth/refresh when token expires
        
        ## Security
        
        * Passwords hashed with bcrypt
        * JWT tokens with expiration
        * Refresh token rotation
        * Role-based permissions
        * Password reset via email tokens
        * Email verification
        """,
        debug=settings.DEBUG,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # =========================================================
    # DEBUG REQUEST/RESPONSE MIDDLEWARE
    # =========================================================

    @app.middleware("http")
    async def debug_requests(request: Request, call_next):

        print("\n================================================")
        print(f"🚀 REQUEST: {request.method} {request.url}")
        print("================================================")

        try:
            response = await call_next(request)

            print("\n================================================")
            print(f"✅ RESPONSE STATUS: {response.status_code}")
            print("================================================\n")

            return response

        except Exception as e:

            print("\n================================================")
            print("💥 MIDDLEWARE CAUGHT EXCEPTION")
            print(f"TYPE: {type(e).__name__}")
            print(f"ERROR: {repr(e)}")
            print("TRACEBACK:")
            traceback.print_exc()
            print("================================================\n")

            raise

    # =========================================================
    # CORS
    # =========================================================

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

    # =========================================================
    # CUSTOM MIDDLEWARE
    # =========================================================

    # app.add_middleware(
    #     PerformanceMiddleware,
    #     slow_request_threshold=1.0
    # )

    # app.add_middleware(LoggingMiddleware)

    # =========================================================
    # EXCEPTION HANDLERS
    # =========================================================

    app.add_exception_handler(
        AppException,
        app_exception_handler
    )

    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler
    )

    app.add_exception_handler(
        ValidationError,
        validation_exception_handler
    )

    app.add_exception_handler(
        Exception,
        generic_exception_handler
    )

    # =========================================================
    # ROUTERS
    # =========================================================

    app.include_router(
        api_router,
        prefix=settings.API_V1_PREFIX
    )

    print("\n================================================")
    print("✅ FastAPI application created successfully")
    print("================================================\n")

    return app


# =========================================================
# APPLICATION INSTANCE
# =========================================================

app = create_application()