"""
Global exception handlers

Centralized error handling for the entire application
"""

import logging
import traceback
from datetime import datetime
from typing import Union

from fastapi import Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.core.exceptions import AppException
from app.models.error import (
    ErrorResponse,
    ValidationErrorResponse,
    ValidationError as ValidationErrorModel,
)

# =========================================================
# LOGGER
# =========================================================

logger = logging.getLogger(__name__)


# =========================================================
# APP EXCEPTION HANDLER
# =========================================================

async def app_exception_handler(
    request: Request,
    exc: AppException
) -> JSONResponse:
    """
    Handler for custom application exceptions

    Returns standardized error response
    """

    logger.exception(
        f"❌ APP EXCEPTION | "
        f"path={request.url.path} | "
        f"method={request.method} | "
        f"error_code={exc.error_code}"
    )

    error_response = ErrorResponse(
        error_code=exc.error_code,
        message=exc.detail,
        path=str(request.url.path),
        details={
            "type": type(exc).__name__,
            "traceback": traceback.format_exc(),
            "timestamp": datetime.utcnow().isoformat(),
        } if request.app.debug else None,
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=jsonable_encoder(error_response.model_dump()),
    )


# =========================================================
# VALIDATION EXCEPTION HANDLER
# =========================================================

async def validation_exception_handler(
    request: Request,
    exc: Union[RequestValidationError, ValidationError]
) -> JSONResponse:
    """
    Handles:
    - Request body validation errors
    - Response validation errors
    - Pydantic schema validation errors
    """

    logger.exception(
        f"❌ VALIDATION ERROR | "
        f"path={request.url.path} | "
        f"method={request.method}"
    )

    print("\n================ VALIDATION ERROR ================")
    print(f"PATH: {request.url.path}")
    print(f"METHOD: {request.method}")
    print(f"ERROR TYPE: {type(exc).__name__}")
    print("RAW ERRORS:")
    print(exc.errors())
    print("FULL TRACEBACK:")
    traceback.print_exc()
    print("==================================================\n")

    errors = []

    for error in exc.errors():
        field = " -> ".join(
            str(loc)
            for loc in error.get("loc", [])
            if loc != "body"
        )

        errors.append(
            ValidationErrorModel(
                field=field or "unknown",
                message=error.get("msg", "Validation error"),
                error_type=error.get("type", "unknown_error"),
            )
        )

    error_response = ValidationErrorResponse(
        errors=errors,
        message=f"Validation failed for {len(errors)} field(s)"
    )

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=jsonable_encoder(error_response.model_dump()),
    )


# =========================================================
# GENERIC EXCEPTION HANDLER
# =========================================================

async def generic_exception_handler(
    request: Request,
    exc: Exception
) -> JSONResponse:
    """
    Handler for any unhandled exceptions

    Last resort error handler
    """

    logger.exception(
        f"💥 UNHANDLED EXCEPTION | "
        f"path={request.url.path} | "
        f"method={request.method}"
    )

    print("\n================ UNHANDLED EXCEPTION ================")
    print(f"PATH: {request.url.path}")
    print(f"METHOD: {request.method}")
    print(f"ERROR TYPE: {type(exc).__name__}")
    print(f"ERROR: {repr(exc)}")
    print("FULL TRACEBACK:")
    traceback.print_exc()
    print("=====================================================\n")

    error_response = ErrorResponse(
        error_code="INTERNAL_SERVER_ERROR",
        message=(
            str(exc)
            if request.app.debug
            else "An unexpected error occurred"
        ),
        details={
            "type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "timestamp": datetime.utcnow().isoformat(),
        } if request.app.debug else None,
        path=str(request.url.path),
    )

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=jsonable_encoder(error_response.model_dump()),
    )