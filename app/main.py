"""
FastAPI AI Backend - Main Application

Updated with JWT authentication
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from contextlib import asynccontextmanager

from app.core.config import settings
from app.api.v1.api import api_router
from app.core.exceptions import AppException
from app.core.error_handlers import (
    app_exception_handler,
    validation_exception_handler,
    generic_exception_handler,
)
from app.middleware.logging_middleware import LoggingMiddleware
from app.middleware.performance_middleware import PerformanceMiddleware
from app.utils.logger import logger
from app.db.session import close_db
from app.db.utils import check_database_connection, get_database_info
from app.services.rag.lightweight_embeddings import get_embedding_function


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events"""

    print(f"🚀 Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    print(f"📝 Environment: {settings.ENVIRONMENT}")
    print(f"🔧 Debug mode: {settings.DEBUG}")

    # Pre-load Embedding Model (The "Warm-up")
    print("🧠 Initializing AI models...")
    # This triggers the LightweightEmbeddings().__new__ logic
    get_embedding_function() 
    #print("✅ Embedding model loaded and ready")

    # Check database connection
    db_connected = await check_database_connection()
    if db_connected:
        print("✅ Database connection successful")
        #db_info = await get_database_info()
        #print(f"📊 PostgreSQL version: {db_info.get('version', 'unknown')}")
    else:
        print("❌ Database connection failed!")

    #print(f"📚 API Docs: http://{settings.HOST}:{settings.PORT}/docs")

    yield

    # Shutdown
    logger.info("Application shutdown", extra={"app_name": settings.APP_NAME})
    print(f"👋 Shutting down {settings.APP_NAME}")
    #await close_db()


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

    # Middleware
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
    #app.add_middleware(PerformanceMiddleware, slow_request_threshold=1.0)
    #app.add_middleware(LoggingMiddleware)

    # Exception Handlers
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(ValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)

    # Routers
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    return app


app = create_application()
