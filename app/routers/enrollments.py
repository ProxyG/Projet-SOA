"""UC4 - Inscriptions (saga), UC5 - Progression, UC6 - Tentatives d'évaluation."""

from fastapi import APIRouter, Query, status

from app.dependencies import DbSession, Profiles, error_responses
from app.models import EnrollmentStatus
from app.schemas import (
    AttemptRead,
    AttemptResult,
    AttemptSubmit,
    EnrollmentCreate,
    EnrollmentRead,
    ProgressRead,
    SagaTrace,
)
from app.services.assessment_service import AssessmentService
from app.services.enrollment_service import EnrollmentService
from app.services.progress_service import ProgressService

router = APIRouter(prefix="/enrollments", tags=["Inscriptions (UC4)"])


@router.post(
    "",
    response_model=EnrollmentRead,
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(404, 409, 422, 503),
)
def enroll(data: EnrollmentCreate, db: DbSession, profiles: Profiles) -> EnrollmentRead:
    """Inscrit un ingénieur à une session via une saga orchestrée.

    En cas d'échec, la réponse contient le saga_id et l'enrollment_id : la trace des étapes
    et des compensations est consultable sur GET /enrollments/{id}/saga.
    """
    return EnrollmentRead.model_validate(EnrollmentService(db, profiles).enroll(data))


@router.get("", response_model=list[EnrollmentRead])
def list_enrollments(
    db: DbSession,
    engineer_id: str | None = None,
    session_id: int | None = None,
    status_filter: EnrollmentStatus | None = Query(default=None, alias="status"),
) -> list[EnrollmentRead]:
    enrollments = EnrollmentService(db).list_enrollments(engineer_id, session_id, status_filter)
    return [EnrollmentRead.model_validate(e) for e in enrollments]


@router.get("/{enrollment_id}", response_model=EnrollmentRead, responses=error_responses(404))
def get_enrollment(enrollment_id: int, db: DbSession) -> EnrollmentRead:
    return EnrollmentRead.model_validate(EnrollmentService(db).get_enrollment(enrollment_id))


@router.post(
    "/{enrollment_id}/cancel", response_model=EnrollmentRead, responses=error_responses(404, 422)
)
def cancel_enrollment(enrollment_id: int, db: DbSession) -> EnrollmentRead:
    """Annule l'inscription et libère la place réservée."""
    return EnrollmentRead.model_validate(EnrollmentService(db).cancel(enrollment_id))


@router.get("/{enrollment_id}/saga", response_model=SagaTrace, responses=error_responses(404))
def get_saga_trace(enrollment_id: int, db: DbSession) -> SagaTrace:
    """Journal des étapes et compensations de la saga d'inscription."""
    return EnrollmentService(db).saga_trace(enrollment_id)


@router.post(
    "/{enrollment_id}/modules/{module_id}/complete",
    response_model=ProgressRead,
    tags=["Progression (UC5)"],
    responses=error_responses(404, 422),
)
def complete_module(enrollment_id: int, module_id: int, db: DbSession) -> ProgressRead:
    return ProgressService(db).complete_module(enrollment_id, module_id)


@router.get(
    "/{enrollment_id}/progress",
    response_model=ProgressRead,
    tags=["Progression (UC5)"],
    responses=error_responses(404),
)
def get_progress(enrollment_id: int, db: DbSession) -> ProgressRead:
    return ProgressService(db).get_progress(enrollment_id)


@router.post(
    "/{enrollment_id}/attempts",
    response_model=AttemptResult,
    status_code=status.HTTP_201_CREATED,
    tags=["Évaluation et certification (UC6)"],
    responses=error_responses(404, 409, 422),
)
def submit_attempt(enrollment_id: int, data: AttemptSubmit, db: DbSession) -> AttemptResult:
    """Corrige le QCM et délivre un certificat si le score atteint le seuil."""
    return AssessmentService(db).submit_attempt(enrollment_id, data)


@router.get(
    "/{enrollment_id}/attempts",
    response_model=list[AttemptRead],
    tags=["Évaluation et certification (UC6)"],
    responses=error_responses(404),
)
def list_attempts(enrollment_id: int, db: DbSession) -> list[AttemptRead]:
    return [
        AttemptRead.model_validate(a) for a in AssessmentService(db).list_attempts(enrollment_id)
    ]
