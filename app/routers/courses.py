"""UC1 - Catalogue de formations, et définition de l'évaluation d'une formation (UC6)."""

from fastapi import APIRouter, Response, status

from app.dependencies import DbSession, error_responses
from app.models import Domain, Level, Modality
from app.schemas import (
    AssessmentPublic,
    AssessmentUpsert,
    CourseCreate,
    CourseRead,
    CourseUpdate,
    ModuleCreate,
)
from app.services.assessment_service import AssessmentService
from app.services.catalog_service import CatalogService

router = APIRouter(prefix="/courses", tags=["Catalogue (UC1)"])


@router.get("", response_model=list[CourseRead])
def list_courses(
    db: DbSession,
    domain: Domain | None = None,
    level: Level | None = None,
    modality: Modality | None = None,
    skill: str | None = None,
    q: str | None = None,
) -> list[CourseRead]:
    """Recherche dans le catalogue par domaine, niveau, modalité, compétence ou texte libre."""
    courses = CatalogService(db).list_courses(domain, level, modality, skill, q)
    return [CourseRead.model_validate(c) for c in courses]


@router.post(
    "",
    response_model=CourseRead,
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(404, 409),
)
def create_course(data: CourseCreate, db: DbSession) -> CourseRead:
    return CourseRead.model_validate(CatalogService(db).create_course(data))


@router.get("/{course_id}", response_model=CourseRead, responses=error_responses(404))
def get_course(course_id: int, db: DbSession) -> CourseRead:
    return CourseRead.model_validate(CatalogService(db).get_course(course_id))


@router.patch("/{course_id}", response_model=CourseRead, responses=error_responses(404, 422))
def update_course(course_id: int, data: CourseUpdate, db: DbSession) -> CourseRead:
    return CourseRead.model_validate(CatalogService(db).update_course(course_id, data))


@router.delete(
    "/{course_id}", status_code=status.HTTP_204_NO_CONTENT, responses=error_responses(404, 409)
)
def delete_course(course_id: int, db: DbSession) -> Response:
    CatalogService(db).delete_course(course_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{course_id}/modules",
    response_model=CourseRead,
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(404),
)
def add_module(course_id: int, data: ModuleCreate, db: DbSession) -> CourseRead:
    return CourseRead.model_validate(CatalogService(db).add_module(course_id, data))


@router.put(
    "/{course_id}/assessment",
    response_model=AssessmentPublic,
    tags=["Évaluation et certification (UC6)"],
    responses=error_responses(404),
)
def upsert_assessment(course_id: int, data: AssessmentUpsert, db: DbSession) -> AssessmentPublic:
    """Crée ou remplace le QCM de fin de formation."""
    return AssessmentService(db).upsert_assessment(course_id, data)


@router.get(
    "/{course_id}/assessment",
    response_model=AssessmentPublic,
    tags=["Évaluation et certification (UC6)"],
    responses=error_responses(404),
)
def get_assessment(course_id: int, db: DbSession) -> AssessmentPublic:
    """Retourne le QCM sans les bonnes réponses."""
    return AssessmentService(db).get_public_assessment(course_id)


@router.delete(
    "/{course_id}/assessment",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Évaluation et certification (UC6)"],
    responses=error_responses(404),
)
def delete_assessment(course_id: int, db: DbSession) -> Response:
    AssessmentService(db).delete_assessment(course_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
