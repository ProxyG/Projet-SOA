"""UC3 - Sessions de formation."""

from fastapi import APIRouter, Response, status

from app.dependencies import DbSession, error_responses
from app.schemas import SessionCreate, SessionRead, SessionUpdate
from app.services.session_service import SessionService

router = APIRouter(prefix="/sessions", tags=["Sessions (UC3)"])


@router.get("", response_model=list[SessionRead])
def list_sessions(
    db: DbSession, course_id: int | None = None, upcoming: bool = False
) -> list[SessionRead]:
    sessions = SessionService(db).list_sessions(course_id, upcoming)
    return [SessionRead.model_validate(s) for s in sessions]


@router.post(
    "",
    response_model=SessionRead,
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(404, 422),
)
def create_session(data: SessionCreate, db: DbSession) -> SessionRead:
    return SessionRead.model_validate(SessionService(db).create_session(data))


@router.get("/{session_id}", response_model=SessionRead, responses=error_responses(404))
def get_session(session_id: int, db: DbSession) -> SessionRead:
    return SessionRead.model_validate(SessionService(db).get_session(session_id))


@router.patch("/{session_id}", response_model=SessionRead, responses=error_responses(404, 422))
def update_session(session_id: int, data: SessionUpdate, db: DbSession) -> SessionRead:
    return SessionRead.model_validate(SessionService(db).update_session(session_id, data))


@router.delete(
    "/{session_id}", status_code=status.HTTP_204_NO_CONTENT, responses=error_responses(404, 409)
)
def delete_session(session_id: int, db: DbSession) -> Response:
    SessionService(db).delete_session(session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
