"""UC5 - Suivi de progression."""

from sqlalchemy.orm import Session

from app.exceptions import BusinessRuleError, NotFoundError
from app.models import Enrollment, EnrollmentStatus, ModuleCompletion
from app.repositories import CourseRepository, EnrollmentRepository
from app.schemas import CourseSummary, PathProgressRead, PathProgressStep, ProgressRead
from app.services.enrollment_service import EnrollmentService
from app.services.path_service import PathService

TRACKED_STATUSES = (EnrollmentStatus.CONFIRMED, EnrollmentStatus.COMPLETED)


class ProgressService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.courses = CourseRepository(db)
        self.enrollments = EnrollmentRepository(db)
        self.enrollment_service = EnrollmentService(db)
        self.path_service = PathService(db)

    def complete_module(self, enrollment_id: int, module_id: int) -> ProgressRead:
        enrollment = self.enrollment_service.get_enrollment(enrollment_id)
        if enrollment.status not in TRACKED_STATUSES:
            raise BusinessRuleError("L'inscription doit être confirmée pour suivre des modules")
        module = self.courses.get_module(module_id)
        if module is None or module.course_id != enrollment.course_id:
            raise NotFoundError(f"Module {module_id} introuvable dans cette formation")

        if module_id not in {c.module_id for c in enrollment.completions}:
            enrollment.completions.append(ModuleCompletion(module_id=module_id))
        total = len(enrollment.session.course.modules)
        if len(enrollment.completions) >= total:
            enrollment.status = EnrollmentStatus.COMPLETED
        self.db.commit()
        return self.build_progress(enrollment)

    def get_progress(self, enrollment_id: int) -> ProgressRead:
        return self.build_progress(self.enrollment_service.get_enrollment(enrollment_id))

    def engineer_progress(self, engineer_id: str) -> list[ProgressRead]:
        return [
            self.build_progress(e)
            for e in self.enrollments.list(engineer_id=engineer_id)
            if e.status in TRACKED_STATUSES
        ]

    def path_progress(self, path_id: int, engineer_id: str) -> PathProgressRead:
        path = self.path_service.get_path(path_id)
        completed_ids = self.enrollments.completed_course_ids(engineer_id)
        steps = [
            PathProgressStep(
                position=step.position,
                course_id=step.course_id,
                course_title=step.course.title,
                completed=step.course_id in completed_ids,
            )
            for step in path.steps
        ]
        done = sum(1 for s in steps if s.completed)
        next_step = next((s for s in path.steps if s.course_id not in completed_ids), None)
        return PathProgressRead(
            path_id=path.id,
            title=path.title,
            engineer_id=engineer_id,
            total_courses=len(steps),
            completed_courses=done,
            percent=_percent(done, len(steps)),
            next_course=CourseSummary.model_validate(next_step.course) if next_step else None,
            steps=steps,
        )

    @staticmethod
    def build_progress(enrollment: Enrollment) -> ProgressRead:
        course = enrollment.session.course
        completed_ids = sorted(c.module_id for c in enrollment.completions)
        return ProgressRead(
            enrollment_id=enrollment.id,
            engineer_id=enrollment.engineer_id,
            course_id=course.id,
            course_title=course.title,
            status=enrollment.status,
            total_modules=len(course.modules),
            completed_modules=len(completed_ids),
            percent=_percent(len(completed_ids), len(course.modules)),
            completed_module_ids=completed_ids,
        )


def _percent(part: int, total: int) -> float:
    return round(100 * part / total, 2) if total else 0.0
