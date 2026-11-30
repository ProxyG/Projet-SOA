"""Couche d'accès aux données : seule couche qui écrit des requêtes SQLAlchemy."""

from collections.abc import Sequence
from datetime import date

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import (
    ACTIVE_STATUSES,
    Assessment,
    Attempt,
    Certificate,
    Course,
    Domain,
    Enrollment,
    EnrollmentStatus,
    LearningPath,
    Level,
    Modality,
    Module,
    ModuleCompletion,
    SagaLog,
    TrainingSession,
)


class CourseRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, course_id: int) -> Course | None:
        return self.db.get(Course, course_id)

    def get_by_code(self, code: str) -> Course | None:
        return self.db.scalar(select(Course).where(Course.code == code))

    def get_many(self, course_ids: Sequence[int]) -> list[Course]:
        if not course_ids:
            return []
        return list(self.db.scalars(select(Course).where(Course.id.in_(course_ids))))

    def list(
        self,
        domain: Domain | None = None,
        level: Level | None = None,
        modality: Modality | None = None,
    ) -> list[Course]:
        stmt = select(Course).order_by(Course.id)
        if domain is not None:
            stmt = stmt.where(Course.domain == domain)
        if level is not None:
            stmt = stmt.where(Course.level == level)
        if modality is not None:
            stmt = stmt.where(Course.modality == modality)
        return list(self.db.scalars(stmt))

    def get_module(self, module_id: int) -> Module | None:
        return self.db.get(Module, module_id)

    def add(self, course: Course) -> None:
        self.db.add(course)

    def delete(self, course: Course) -> None:
        self.db.delete(course)


class PathRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, path_id: int) -> LearningPath | None:
        return self.db.get(LearningPath, path_id)

    def list(self, target_role: str | None = None) -> list[LearningPath]:
        stmt = select(LearningPath).order_by(LearningPath.id)
        if target_role:
            stmt = stmt.where(LearningPath.target_role.ilike(f"%{target_role}%"))
        return list(self.db.scalars(stmt))

    def add(self, path: LearningPath) -> None:
        self.db.add(path)

    def delete(self, path: LearningPath) -> None:
        self.db.delete(path)


class SessionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, session_id: int) -> TrainingSession | None:
        return self.db.get(TrainingSession, session_id)

    def list(
        self, course_id: int | None = None, starting_from: date | None = None
    ) -> list[TrainingSession]:
        stmt = select(TrainingSession).order_by(TrainingSession.start_date, TrainingSession.id)
        if course_id is not None:
            stmt = stmt.where(TrainingSession.course_id == course_id)
        if starting_from is not None:
            stmt = stmt.where(TrainingSession.start_date >= starting_from)
        return list(self.db.scalars(stmt))

    def add(self, session: TrainingSession) -> None:
        self.db.add(session)

    def delete(self, session: TrainingSession) -> None:
        self.db.delete(session)

    def reserve_seat(self, session_id: int) -> bool:
        """Réserve une place de façon atomique : l'UPDATE conditionnel évite la surréservation
        même si deux inscriptions arrivent en même temps."""
        result = self.db.execute(
            update(TrainingSession)
            .where(
                TrainingSession.id == session_id,
                TrainingSession.reserved_seats < TrainingSession.capacity,
            )
            .values(reserved_seats=TrainingSession.reserved_seats + 1)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    def release_seat(self, session_id: int) -> None:
        self.db.execute(
            update(TrainingSession)
            .where(TrainingSession.id == session_id, TrainingSession.reserved_seats > 0)
            .values(reserved_seats=TrainingSession.reserved_seats - 1)
            .execution_options(synchronize_session=False)
        )


class EnrollmentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, enrollment_id: int) -> Enrollment | None:
        return self.db.get(Enrollment, enrollment_id)

    def list(
        self,
        engineer_id: str | None = None,
        session_id: int | None = None,
        status: EnrollmentStatus | None = None,
    ) -> list[Enrollment]:
        stmt = select(Enrollment).order_by(Enrollment.id)
        if engineer_id is not None:
            stmt = stmt.where(Enrollment.engineer_id == engineer_id)
        if session_id is not None:
            stmt = stmt.where(Enrollment.session_id == session_id)
        if status is not None:
            stmt = stmt.where(Enrollment.status == status)
        return list(self.db.scalars(stmt))

    def add(self, enrollment: Enrollment) -> None:
        self.db.add(enrollment)

    def find_active(self, engineer_id: str, session_id: int) -> Enrollment | None:
        return self.db.scalar(
            select(Enrollment).where(
                Enrollment.engineer_id == engineer_id,
                Enrollment.session_id == session_id,
                Enrollment.status.in_(ACTIVE_STATUSES),
            )
        )

    def completed_course_ids(self, engineer_id: str) -> set[int]:
        rows = self.db.scalars(
            select(TrainingSession.course_id)
            .join(Enrollment, Enrollment.session_id == TrainingSession.id)
            .where(
                Enrollment.engineer_id == engineer_id,
                Enrollment.status == EnrollmentStatus.COMPLETED,
            )
        )
        return set(rows)

    def count_active_for_course(self, course_id: int) -> int:
        return (
            self.db.scalar(
                select(func.count(Enrollment.id))
                .join(TrainingSession, Enrollment.session_id == TrainingSession.id)
                .where(
                    TrainingSession.course_id == course_id,
                    Enrollment.status.in_(ACTIVE_STATUSES),
                )
            )
            or 0
        )

    def count_active_for_session(self, session_id: int) -> int:
        return (
            self.db.scalar(
                select(func.count(Enrollment.id)).where(
                    Enrollment.session_id == session_id,
                    Enrollment.status.in_(ACTIVE_STATUSES),
                )
            )
            or 0
        )

    def add_completion(self, enrollment_id: int, module_id: int) -> None:
        self.db.add(ModuleCompletion(enrollment_id=enrollment_id, module_id=module_id))


class AssessmentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_for_course(self, course_id: int) -> Assessment | None:
        return self.db.scalar(select(Assessment).where(Assessment.course_id == course_id))

    def add(self, item: Assessment | Attempt | Certificate) -> None:
        self.db.add(item)

    def delete(self, assessment: Assessment) -> None:
        self.db.delete(assessment)

    def list_attempts(self, enrollment_id: int) -> list[Attempt]:
        return list(
            self.db.scalars(
                select(Attempt).where(Attempt.enrollment_id == enrollment_id).order_by(Attempt.id)
            )
        )

    def get_certificate_by_code(self, code: str) -> Certificate | None:
        return self.db.scalar(select(Certificate).where(Certificate.code == code))

    def get_certificate_for_enrollment(self, enrollment_id: int) -> Certificate | None:
        return self.db.scalar(select(Certificate).where(Certificate.enrollment_id == enrollment_id))

    def list_certificates(self, engineer_id: str) -> list[Certificate]:
        return list(
            self.db.scalars(
                select(Certificate)
                .where(Certificate.engineer_id == engineer_id)
                .order_by(Certificate.issued_at)
            )
        )


class SagaLogRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, log: SagaLog) -> None:
        self.db.add(log)

    def list_by_saga(self, saga_id: str) -> list[SagaLog]:
        return list(
            self.db.scalars(select(SagaLog).where(SagaLog.saga_id == saga_id).order_by(SagaLog.id))
        )
