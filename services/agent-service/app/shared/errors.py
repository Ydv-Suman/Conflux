from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict = {}


# --- Domain exceptions ---


class NotFoundError(Exception):
    def __init__(self, message: str = "Resource not found"):
        self.message = message


class StaleControlError(Exception):
    def __init__(self, message: str = "Control version conflict"):
        self.message = message


class ExpiredInputError(Exception):
    def __init__(self, message: str = "Input has expired"):
        self.message = message


class PayloadTooLargeError(Exception):
    def __init__(self, message: str = "Payload exceeds size limit"):
        self.message = message


class ValidationError(Exception):
    def __init__(self, message: str = "Invalid request", details: dict | None = None):
        self.message = message
        self.details = details or {}


class BudgetExhaustedError(Exception):
    def __init__(self, message: str = "Budget exhausted"):
        self.message = message


class DependencyUnavailableError(Exception):
    def __init__(self, message: str = "Dependency unavailable"):
        self.message = message


class DuplicateRunError(Exception):
    def __init__(self, message: str = "Task already has an active run"):
        self.message = message


class PermissionDeniedError(Exception):
    def __init__(self, message: str = "Permission denied"):
        self.message = message


# --- Exception → HTTP status mapping ---

_EXCEPTION_MAP: dict[type, tuple[int, str]] = {
    NotFoundError: (404, "NOT_FOUND"),
    PermissionDeniedError: (404, "NOT_FOUND"),  # opaque 404 for inaccessible resources
    StaleControlError: (409, "STALE_CONTROL"),
    DuplicateRunError: (409, "DUPLICATE_RUN"),
    ExpiredInputError: (410, "EXPIRED_INPUT"),
    PayloadTooLargeError: (413, "PAYLOAD_TOO_LARGE"),
    ValidationError: (422, "VALIDATION_ERROR"),
    BudgetExhaustedError: (429, "BUDGET_EXHAUSTED"),
    DependencyUnavailableError: (503, "DEPENDENCY_UNAVAILABLE"),
}


def register_exception_handlers(app: FastAPI) -> None:
    for exc_class, (status, code) in _EXCEPTION_MAP.items():
        _register_one(app, exc_class, status, code)

    @app.exception_handler(ConnectionError)
    async def connection_error_handler(request: Request, exc: ConnectionError):
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                code="DEPENDENCY_UNAVAILABLE",
                message=str(exc),
            ).model_dump(),
        )


def _register_one(app: FastAPI, exc_class: type, status: int, code: str) -> None:
    @app.exception_handler(exc_class)
    async def handler(request: Request, exc: Exception):
        body = ErrorResponse(
            code=code,
            message=exc.message,
            details=getattr(exc, "details", {}),
        )
        return JSONResponse(status_code=status, content=body.model_dump())
