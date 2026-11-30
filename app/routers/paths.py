"""UC2 - Parcours d'apprentissage."""

from fastapi import APIRouter, Response, status

from app.dependencies import DbSession, error_responses
from app.schemas import PathCreate, PathProgressRead, PathRead, PathUpdate
from app.services.path_service import PathService
from app.services.progress_service import ProgressService

router = APIRouter(prefix="/paths", tags=["Parcours (UC2)"])


@router.get("", response_model=list[PathRead])
def list_paths(db: DbSession, target_role: str | None = None) -> list[PathRead]:
    return [PathRead.model_validate(p) for p in PathService(db).list_paths(target_role)]


@router.post(
    "",
    response_model=PathRead,
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(404, 422),
)
def create_path(data: PathCreate, db: DbSession) -> PathRead:
    return PathRead.model_validate(PathService(db).create_path(data))


@router.get("/{path_id}", response_model=PathRead, responses=error_responses(404))
def get_path(path_id: int, db: DbSession) -> PathRead:
    return PathRead.model_validate(PathService(db).get_path(path_id))


@router.patch("/{path_id}", response_model=PathRead, responses=error_responses(404, 422))
def update_path(path_id: int, data: PathUpdate, db: DbSession) -> PathRead:
    return PathRead.model_validate(PathService(db).update_path(path_id, data))


@router.delete("/{path_id}", status_code=status.HTTP_204_NO_CONTENT, responses=error_responses(404))
def delete_path(path_id: int, db: DbSession) -> Response:
    PathService(db).delete_path(path_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{path_id}/progress/{engineer_id}",
    response_model=PathProgressRead,
    tags=["Progression (UC5)"],
    responses=error_responses(404),
)
def get_path_progress(path_id: int, engineer_id: str, db: DbSession) -> PathProgressRead:
    """Avancement d'un ingénieur dans un parcours et prochaine formation à suivre."""
    return ProgressService(db).path_progress(path_id, engineer_id)
