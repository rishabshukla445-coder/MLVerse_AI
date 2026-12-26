import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("mlverse")

REQUEST_ID_HEADER = "X-Request-ID"


class AppHTTPException(StarletteHTTPException):
    """HTTP error carrying a machine-readable code and optional headers."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(status_code=status_code, detail=message, headers=headers)
        self.code = code
        self.message = message


def get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: list[dict] | None = None,
) -> JSONResponse:
    request_id = get_request_id(request)
    body: dict = {"code": code, "message": message}
    if details:
        body["details"] = details
    return JSONResponse(
        status_code=status_code,
        content={"error": body, "request_id": request_id},
        headers={REQUEST_ID_HEADER: request_id},
    )


def register_error_handling(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request.state.request_id = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request.state.request_id
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        default_code = "not_found" if exc.status_code == 404 else "http_error"
        code = getattr(exc, "code", default_code)
        response = error_response(request, exc.status_code, code, str(exc.detail))
        for name, value in (getattr(exc, "headers", None) or {}).items():
            response.headers[name] = value
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]}
            for e in exc.errors()
        ]
        return error_response(
            request, 422, "validation_error", "The request contains invalid values.", details
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error (request_id=%s)", get_request_id(request))
        return error_response(
            request, 500, "internal_error", "Something went wrong. Please try again."
        )
