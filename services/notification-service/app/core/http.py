import json
import logging
from collections.abc import Awaitable, Callable, Mapping
from contextvars import ContextVar
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse, Response

from app.core.config import settings

correlation_id: ContextVar[str] = ContextVar("correlation_id", default="")
logger = logging.getLogger(settings.service_name)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "service": settings.service_name,
                "level": record.levelname,
                "correlation_id": correlation_id.get(),
                "message": record.getMessage(),
            }
        )


def configure_http(app: FastAPI) -> None:
    """Install structured request logging and the shared error envelope."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.handlers[:] = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False

    @app.middleware("http")
    async def correlate(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        value = request.headers.get("X-Correlation-Id") or str(uuid4())
        reset = correlation_id.set(value)
        try:
            try:
                response = await call_next(request)
            except Exception:
                logger.exception("Unhandled request error")
                response = error(500, "INTERNAL_ERROR", "Internal server error")
            response.headers["X-Correlation-Id"] = value
            logger.info(
                "%s %s %s", request.method, request.url.path, response.status_code
            )
            return response
        finally:
            correlation_id.reset(reset)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict):
            return error(
                exc.status_code, exc.detail["code"], exc.detail["message"], exc.headers
            )
        return error(
            exc.status_code, f"HTTP_{exc.status_code}", str(exc.detail), exc.headers
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return error(422, "VALIDATION_ERROR", "Invalid request data")


def error(
    status: int, code: str, message: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "correlation_id": correlation_id.get(),
            }
        },
        headers=headers,
    )
