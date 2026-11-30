"""UC6 - Évaluation et certification."""

from uuid import uuid4

from sqlalchemy.orm import Session

from app.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models import Assessment, Attempt, Certificate, EnrollmentStatus
from app.repositories import AssessmentRepository
from app.schemas import (
    AssessmentPublic,
    AssessmentUpsert,
    AttemptResult,
    AttemptSubmit,
    CertificateRead,
    QuestionPublic,
)
from app.services.catalog_service import CatalogService
from app.services.enrollment_service import EnrollmentService


class AssessmentService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = AssessmentRepository(db)
        self.catalog = CatalogService(db)
        self.enrollments = EnrollmentService(db)

    def upsert_assessment(self, course_id: int, data: AssessmentUpsert) -> AssessmentPublic:
        course = self.catalog.get_course(course_id)
        questions = [q.model_dump() for q in data.questions]
        assessment = self.repo.get_for_course(course_id)
        if assessment is None:
            assessment = Assessment(course=course, questions=questions)
            self.repo.add(assessment)
        else:
            assessment.questions = questions
        assessment.passing_score = data.passing_score
        assessment.max_attempts = data.max_attempts
        self.db.commit()
        return self._to_public(assessment)

    def get_public_assessment(self, course_id: int) -> AssessmentPublic:
        return self._to_public(self._get_assessment(course_id))

    def delete_assessment(self, course_id: int) -> None:
        self.repo.delete(self._get_assessment(course_id))
        self.db.commit()

    def submit_attempt(self, enrollment_id: int, data: AttemptSubmit) -> AttemptResult:
        enrollment = self.enrollments.get_enrollment(enrollment_id)
        assessment = self._get_assessment(enrollment.course_id)
        if enrollment.status != EnrollmentStatus.COMPLETED:
            raise BusinessRuleError("Tous les modules doivent être terminés avant l'évaluation")
        if self.repo.get_certificate_for_enrollment(enrollment_id) is not None:
            raise ConflictError("Cette formation est déjà certifiée pour cette inscription")
        previous = self.repo.list_attempts(enrollment_id)
        if len(previous) >= assessment.max_attempts:
            raise BusinessRuleError(
                f"Nombre maximal de tentatives atteint ({assessment.max_attempts})"
            )
        if len(data.answers) != len(assessment.questions):
            raise BusinessRuleError(
                f"{len(assessment.questions)} réponses attendues, {len(data.answers)} reçues"
            )

        correct = sum(
            1
            for given, question in zip(data.answers, assessment.questions, strict=True)
            if given == question["answer"]
        )
        score = round(100 * correct / len(assessment.questions), 2)
        passed = score >= assessment.passing_score
        attempt = Attempt(enrollment_id=enrollment_id, score=score, passed=passed)
        self.repo.add(attempt)

        certificate: Certificate | None = None
        if passed:
            certificate = Certificate(
                code=f"CERT-{uuid4().hex[:16].upper()}",
                enrollment_id=enrollment_id,
                engineer_id=enrollment.engineer_id,
                course_id=enrollment.course_id,
                score=score,
            )
            self.repo.add(certificate)
        self.db.commit()

        used = len(previous) + 1
        return AttemptResult(
            attempt_id=attempt.id,
            score=score,
            passed=passed,
            attempts_used=used,
            attempts_remaining=0 if passed else assessment.max_attempts - used,
            certificate=CertificateRead.model_validate(certificate) if certificate else None,
        )

    def list_attempts(self, enrollment_id: int) -> list[Attempt]:
        self.enrollments.get_enrollment(enrollment_id)
        return self.repo.list_attempts(enrollment_id)

    def verify_certificate(self, code: str) -> Certificate:
        certificate = self.repo.get_certificate_by_code(code)
        if certificate is None:
            raise NotFoundError(f"Certificat {code} introuvable ou invalide")
        return certificate

    def engineer_certificates(self, engineer_id: str) -> list[Certificate]:
        return self.repo.list_certificates(engineer_id)

    def _get_assessment(self, course_id: int) -> Assessment:
        assessment = self.repo.get_for_course(course_id)
        if assessment is None:
            raise NotFoundError(f"Aucune évaluation définie pour la formation {course_id}")
        return assessment

    @staticmethod
    def _to_public(assessment: Assessment) -> AssessmentPublic:
        return AssessmentPublic(
            course_id=assessment.course_id,
            passing_score=assessment.passing_score,
            max_attempts=assessment.max_attempts,
            questions=[
                QuestionPublic(index=i, question=str(q["question"]), choices=list(q["choices"]))
                for i, q in enumerate(assessment.questions)
            ],
        )
