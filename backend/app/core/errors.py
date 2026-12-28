"""One error format for the whole API: {"error": {"code": ..., "message": ...}}."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as NoFreeConnectionError
from starlette.exceptions import HTTPException

from app.schemas.errors import ErrorBody, ErrorResponse

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """An expected failure, with a stable code for clients and a message for people."""

    def __init__(
        self, status_code: int, code: str, message: str, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers


def not_found(what: str) -> ApiError:
    return ApiError(404, "NOT_FOUND", f"{what} not found.")


def error_response(
    status_code: int, code: str, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    body = ErrorResponse(error=ErrorBody(code=code, message=message))
    return JSONResponse(body.model_dump(), status_code, headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    def handle_api_error(_: Request, error: ApiError) -> JSONResponse:
        return error_response(error.status_code, error.code, error.message, error.headers)

    @app.exception_handler(RequestValidationError)
    def handle_validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        # Field names and reasons only: the rejected values are not echoed back.
        details = "; ".join(
            f"{'.'.join(str(part) for part in item['loc'][1:]) or item['loc'][0]}: {item['msg']}"
            for item in error.errors()
        )
        return error_response(422, "INVALID_REQUEST", details)

    @app.exception_handler(HTTPException)
    def handle_http_exception(_: Request, error: HTTPException) -> JSONResponse:
        return error_response(
            error.status_code, f"HTTP_{error.status_code}", str(error.detail), error.headers
        )

    @app.exception_handler(OperationalError)
    @app.exception_handler(InterfaceError)
    @app.exception_handler(NoFreeConnectionError)
    def handle_database_error(_: Request, error: Exception) -> JSONResponse:
        logger.error("Database unavailable", exc_info=error)
        return error_response(
            503, "DATABASE_UNAVAILABLE", "The database is unavailable. Please try again shortly."
        )

    @app.exception_handler(Exception)
    def handle_unexpected_error(_: Request, error: Exception) -> JSONResponse:
        logger.error("Unexpected error", exc_info=error)
        return error_response(500, "INTERNAL_ERROR", "Unexpected server error.")
