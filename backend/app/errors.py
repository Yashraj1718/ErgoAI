"""
One error format for the whole API:

    {"error": {"code": "setup_not_found", "message": "...", "fields": {...}, "request_id": "..."}}

`code` is stable and meant for the frontend to branch on; `message` is for
people. Internal details (stack traces, SQL) are logged, never returned.
"""

import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.db import DatabaseUnavailable

log = logging.getLogger("ergoai")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str,
                 fields: dict | None = None, headers: dict | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields or {}
        self.headers = headers or {}


def not_found(what: str) -> ApiError:
    """404 for both 'does not exist' and 'belongs to someone else'."""
    return ApiError(404, f"{what}_not_found", f"That {what.replace('_', ' ')} was not found.")


class BodyTooLarge(HTTPException):
    """
    Raised by the body-size middleware while the body is being read. It is an
    HTTPException on purpose: FastAPI re-raises those from body parsing,
    whereas any other exception there becomes a generic 400.
    """

    def __init__(self):
        super().__init__(status_code=413, detail="The request body is too large.")


def _body(request: Request, code: str, message: str, fields: dict | None = None) -> dict:
    error = {"code": code, "message": message}
    if fields:
        error["fields"] = fields
    request_id = getattr(request.state, "request_id", None)
    if request_id:
        error["request_id"] = request_id
    return {"error": error}


def _field_name(loc: tuple) -> str:
    # ("body", "password") -> "password"; ("query", "days") -> "days"
    parts = [str(p) for p in loc if p not in ("body", "query", "path")]
    return ".".join(parts) or "request"


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError):
        return JSONResponse(_body(request, exc.code, exc.message, exc.fields),
                            status_code=exc.status, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError):
        fields = {}
        for err in exc.errors():
            name = _field_name(tuple(err.get("loc", ())))
            message = err.get("msg", "Invalid value.")
            # Pydantic prefixes custom errors with "Value error, "
            fields.setdefault(name, message.removeprefix("Value error, "))
        return JSONResponse(_body(request, "validation_failed", "Some fields need attention.", fields),
                            status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http(request: Request, exc: StarletteHTTPException):
        codes = {404: "route_not_found", 405: "method_not_allowed", 413: "body_too_large"}
        code = codes.get(exc.status_code, "http_error")
        return JSONResponse(_body(request, code, str(exc.detail)), status_code=exc.status_code)

    async def handle_db_down(request: Request, exc: Exception):
        log.error("database unavailable request_id=%s: %s",
                  getattr(request.state, "request_id", "-"), exc)
        return JSONResponse(_body(request, "database_unavailable",
                                  "The database is unavailable. Try again shortly."),
                            status_code=503)

    # exception_handler() takes one class at a time, so register each.
    for exc_class in DatabaseUnavailable:
        app.add_exception_handler(exc_class, handle_db_down)

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception):
        log.exception("unhandled error request_id=%s", getattr(request.state, "request_id", "-"))
        return JSONResponse(_body(request, "internal_error",
                                  "Something went wrong on the server. Quote the request id if you report it."),
                            status_code=500)
