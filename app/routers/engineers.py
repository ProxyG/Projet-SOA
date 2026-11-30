"""Vue centrée ingénieur : progression (UC5) et certificats (UC6)."""

from fastapi import APIRouter

from app.dependencies import DbSession, error_responses
from app.schemas import CertificateRead, ProgressRead
from app.services.assessment_service import AssessmentService
from app.services.progress_service import ProgressService

router = APIRouter(tags=["Progression (UC5)"])


@router.get("/engineers/{engineer_id}/progress", response_model=list[ProgressRead])
def get_engineer_progress(engineer_id: str, db: DbSession) -> list[ProgressRead]:
    """Avancement de l'ingénieur dans toutes ses formations en cours ou terminées."""
    return ProgressService(db).engineer_progress(engineer_id)


@router.get(
    "/engineers/{engineer_id}/certificates",
    response_model=list[CertificateRead],
    tags=["Évaluation et certification (UC6)"],
)
def get_engineer_certificates(engineer_id: str, db: DbSession) -> list[CertificateRead]:
    certificates = AssessmentService(db).engineer_certificates(engineer_id)
    return [CertificateRead.model_validate(c) for c in certificates]


@router.get(
    "/certificates/{code}",
    response_model=CertificateRead,
    tags=["Évaluation et certification (UC6)"],
    responses=error_responses(404),
)
def verify_certificate(code: str, db: DbSession) -> CertificateRead:
    """Vérifie l'authenticité d'un certificat à partir de son code (usage recruteur, école...)."""
    return CertificateRead.model_validate(AssessmentService(db).verify_certificate(code))
