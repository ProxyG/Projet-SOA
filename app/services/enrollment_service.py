"""UC4 - Inscription à une session, implémentée comme une saga orchestrée.

Déroulé (chaque étape est une transaction locale validée immédiatement) :

    1. create_enrollment   inscription créée en PENDING   compensation : passage en FAILED
    2. reserve_seat        place réservée (UPDATE atomique) compensation : libération de la place
    3. verify_engineer     appel REST au service profil   (lecture seule, pas de compensation)
    4. confirm_enrollment  inscription passée en CONFIRMED

Si l'étape 3 échoue (ingénieur inconnu, service profil en panne), la place réservée à l'étape 2
est libérée et l'inscription passe en FAILED : la base reste cohérente sans verrou distribué.
"""

from datetime import date
from uuid import uuid4

from sqlalchemy.orm import Session

from app.clients.profile_client import ProfileClient
from app.exceptions import (
    BusinessRuleError,
    ConflictError,
    DomainError,
    NotFoundError,
    SagaFailedError,
)
from app.models import Course, Enrollment, EnrollmentStatus
from app.repositories import EnrollmentRepository, SagaLogRepository, SessionRepository
from app.saga import SagaOrchestrator, SagaStep
from app.schemas import EnrollmentCreate, SagaLogRead, SagaTrace
from app.services.session_service import SessionService


class EnrollmentService:
    def __init__(self, db: Session, profiles: ProfileClient | None = None) -> None:
        self.db = db
        self.profiles = profiles
        self.enrollments = EnrollmentRepository(db)
        self.seats = SessionRepository(db)
        self.sessions = SessionService(db)
        self.saga_logs = SagaLogRepository(db)

    def get_enrollment(self, enrollment_id: int) -> Enrollment:
        enrollment = self.enrollments.get(enrollment_id)
        if enrollment is None:
            raise NotFoundError(f"Inscription {enrollment_id} introuvable")
        return enrollment

    def list_enrollments(
        self,
        engineer_id: str | None = None,
        session_id: int | None = None,
        status: EnrollmentStatus | None = None,
    ) -> list[Enrollment]:
        return self.enrollments.list(engineer_id, session_id, status)

    def enroll(self, data: EnrollmentCreate) -> Enrollment:
        if self.profiles is None:
            raise RuntimeError("Un ProfileClient est requis pour inscrire un ingénieur")
        profiles = self.profiles

        # Contrôles locaux préalables : aucune écriture tant qu'ils ne passent pas.
        session = self.sessions.get_session(data.session_id)
        if session.start_date < date.today():
            raise BusinessRuleError("La session a déjà commencé, l'inscription est fermée")
        if self.enrollments.find_active(data.engineer_id, data.session_id) is not None:
            raise ConflictError("Cet ingénieur est déjà inscrit à cette session")
        self._check_prerequisites(data.engineer_id, session.course)

        saga = SagaOrchestrator(self.db, saga_id=str(uuid4()))
        holder: dict[str, Enrollment] = {}

        def create_enrollment() -> None:
            enrollment = Enrollment(
                engineer_id=data.engineer_id,
                session_id=data.session_id,
                status=EnrollmentStatus.PENDING,
                saga_id=saga.saga_id,
            )
            self.enrollments.add(enrollment)
            self.db.commit()
            holder["enrollment"] = enrollment
            saga.enrollment_id = enrollment.id

        def mark_enrollment_failed() -> None:
            holder["enrollment"].status = EnrollmentStatus.FAILED
            self.db.commit()

        def reserve_seat() -> None:
            if not self.seats.reserve_seat(data.session_id):
                raise ConflictError("Plus aucune place disponible dans cette session")
            self.db.commit()

        def release_seat() -> None:
            self.seats.release_seat(data.session_id)
            self.db.commit()

        def verify_engineer() -> None:
            if not profiles.engineer_exists(data.engineer_id):
                raise NotFoundError(f"Ingénieur {data.engineer_id} inconnu du service profil")

        def confirm_enrollment() -> None:
            holder["enrollment"].status = EnrollmentStatus.CONFIRMED
            self.db.commit()

        steps = [
            SagaStep("create_enrollment", create_enrollment, mark_enrollment_failed),
            SagaStep("reserve_seat", reserve_seat, release_seat),
            SagaStep("verify_engineer", verify_engineer),
            SagaStep("confirm_enrollment", confirm_enrollment),
        ]
        try:
            saga.run(steps)
        except DomainError as exc:
            if "enrollment" in holder:
                holder["enrollment"].failure_reason = exc.message
                self.db.commit()
            raise SagaFailedError(
                exc.message, exc.status_code, saga.saga_id, saga.enrollment_id
            ) from exc
        return holder["enrollment"]

    def cancel(self, enrollment_id: int) -> Enrollment:
        enrollment = self.get_enrollment(enrollment_id)
        if enrollment.status not in (EnrollmentStatus.PENDING, EnrollmentStatus.CONFIRMED):
            raise BusinessRuleError(
                f"Une inscription au statut {enrollment.status.value} ne peut pas être annulée"
            )
        self.seats.release_seat(enrollment.session_id)
        enrollment.status = EnrollmentStatus.CANCELLED
        self.db.commit()
        return enrollment

    def saga_trace(self, enrollment_id: int) -> SagaTrace:
        enrollment = self.get_enrollment(enrollment_id)
        logs = self.saga_logs.list_by_saga(enrollment.saga_id)
        return SagaTrace(
            saga_id=enrollment.saga_id,
            enrollment_id=enrollment.id,
            steps=[SagaLogRead.model_validate(log) for log in logs],
        )

    def _check_prerequisites(self, engineer_id: str, course: Course) -> None:
        if not course.prerequisites:
            return
        completed = self.enrollments.completed_course_ids(engineer_id)
        missing = [p.code for p in course.prerequisites if p.id not in completed]
        if missing:
            raise BusinessRuleError(f"Prérequis non validés : {', '.join(missing)}")
