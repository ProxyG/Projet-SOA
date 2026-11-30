"""UC3 - Sessions de formation."""

from datetime import date

from sqlalchemy.orm import Session

from app.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models import TrainingSession
from app.repositories import EnrollmentRepository, SessionRepository
from app.schemas import SessionCreate, SessionUpdate
from app.services.catalog_service import CatalogService


class SessionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.sessions = SessionRepository(db)
        self.enrollments = EnrollmentRepository(db)
        self.catalog = CatalogService(db)

    def get_session(self, session_id: int) -> TrainingSession:
        session = self.sessions.get(session_id)
        if session is None:
            raise NotFoundError(f"Session {session_id} introuvable")
        return session

    def list_sessions(
        self, course_id: int | None = None, upcoming_only: bool = False
    ) -> list[TrainingSession]:
        return self.sessions.list(course_id, date.today() if upcoming_only else None)

    def create_session(self, data: SessionCreate) -> TrainingSession:
        self.catalog.get_course(data.course_id)
        if data.start_date < date.today():
            raise BusinessRuleError("Une session ne peut pas être planifiée dans le passé")
        session = TrainingSession(**data.model_dump(), reserved_seats=0)
        self.sessions.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    def update_session(self, session_id: int, data: SessionUpdate) -> TrainingSession:
        session = self.get_session(session_id)
        fields = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
        start = fields.get("start_date", session.start_date)
        end = fields.get("end_date", session.end_date)
        if end < start:
            raise BusinessRuleError("end_date doit être postérieure ou égale à start_date")
        capacity = fields.get("capacity", session.capacity)
        if capacity < session.reserved_seats:
            raise BusinessRuleError(
                f"La capacité ne peut pas être inférieure aux {session.reserved_seats} places "
                "déjà réservées"
            )
        for name, value in fields.items():
            setattr(session, name, value)
        self.db.commit()
        return session

    def delete_session(self, session_id: int) -> None:
        session = self.get_session(session_id)
        if self.enrollments.count_active_for_session(session_id) > 0:
            raise ConflictError("Impossible de supprimer une session avec des inscrits actifs")
        self.sessions.delete(session)
        self.db.commit()
