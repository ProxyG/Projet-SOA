"""Exceptions métier et leur traduction en réponses HTTP."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DomainError(Exception):
    """Erreur métier générique."""

    status_code: int = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409


class BusinessRuleError(DomainError):
    status_code = 422


class ExternalServiceError(DomainError):
    """Un service distant (autre microservice) est indisponible ou a répondu de façon inattendue."""

    status_code = 503


class SagaFailedError(DomainError):
    """Une saga a échoué : les étapes déjà réalisées ont été compensées."""

    def __init__(
        self, message: str, status_code: int, saga_id: str, enrollment_id: int | None
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.saga_id = saga_id
        self.enrollment_id = enrollment_id


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def handle_domain_error(_: Request, exc: DomainError) -> JSONResponse:
        body: dict[str, object] = {"error": type(exc).__name__, "message": exc.message}
        if isinstance(exc, SagaFailedError):
            body["saga_id"] = exc.saga_id
            body["enrollment_id"] = exc.enrollment_id
        return JSONResponse(status_code=exc.status_code, content=body)
