"""UC8 - Statistiques et pilotage."""

from collections import Counter, defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Executable

from app.models import (
    ACTIVE_STATUSES,
    Attempt,
    Certificate,
    Course,
    Enrollment,
    EnrollmentStatus,
    LearningPath,
    TrainingSession,
)
from app.schemas import (
    CoursePassRate,
    CoursePopularity,
    OverviewStats,
    SessionFill,
    SkillDemand,
)

ENGAGED_STATUSES = (EnrollmentStatus.CONFIRMED, EnrollmentStatus.COMPLETED)


class StatsService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def overview(self) -> OverviewStats:
        today = date.today()
        by_status = {status.value: 0 for status in EnrollmentStatus}
        for status, count in self.db.execute(
            select(Enrollment.status, func.count(Enrollment.id)).group_by(Enrollment.status)
        ):
            by_status[status.value] = count
        candidates = self._count(select(func.count(func.distinct(Attempt.enrollment_id))))
        certified = self._count(select(func.count(Certificate.id)))
        return OverviewStats(
            courses=self._count(select(func.count(Course.id))),
            learning_paths=self._count(select(func.count(LearningPath.id))),
            sessions=self._count(select(func.count(TrainingSession.id))),
            upcoming_sessions=self._count(
                select(func.count(TrainingSession.id)).where(TrainingSession.start_date >= today)
            ),
            enrollments_by_status=by_status,
            certificates_issued=certified,
            certification_rate=_rate(certified, candidates),
        )

    def top_courses(self, limit: int) -> list[CoursePopularity]:
        rows = self.db.execute(
            select(Course.id, Course.code, Course.title, func.count(Enrollment.id).label("n"))
            .join(TrainingSession, TrainingSession.course_id == Course.id)
            .join(Enrollment, Enrollment.session_id == TrainingSession.id)
            .where(Enrollment.status.in_(ACTIVE_STATUSES))
            .group_by(Course.id, Course.code, Course.title)
            .order_by(func.count(Enrollment.id).desc(), Course.id)
            .limit(limit)
        )
        return [
            CoursePopularity(course_id=r.id, code=r.code, title=r.title, enrollments=r.n)
            for r in rows
        ]

    def pass_rates(self) -> list[CoursePassRate]:
        attempts = self.db.execute(
            select(TrainingSession.course_id, Attempt.enrollment_id, Attempt.score)
            .join(Enrollment, Enrollment.id == Attempt.enrollment_id)
            .join(TrainingSession, TrainingSession.id == Enrollment.session_id)
        ).all()
        certified = Counter(self.db.scalars(select(Certificate.course_id)).all())
        candidates_by_course: dict[int, set[int]] = defaultdict(set)
        scores_by_course: dict[int, list[float]] = defaultdict(list)
        for course_id, enrollment_id, score in attempts:
            candidates_by_course[course_id].add(enrollment_id)
            scores_by_course[course_id].append(score)

        result: list[CoursePassRate] = []
        for course in self.db.scalars(select(Course).order_by(Course.id)):
            if course.id not in candidates_by_course:
                continue
            candidates = len(candidates_by_course[course.id])
            scores = scores_by_course[course.id]
            result.append(
                CoursePassRate(
                    course_id=course.id,
                    code=course.code,
                    title=course.title,
                    candidates=candidates,
                    certified=certified[course.id],
                    pass_rate=_rate(certified[course.id], candidates),
                    average_score=round(sum(scores) / len(scores), 2),
                )
            )
        return result

    def skills_demand(self) -> list[SkillDemand]:
        counter: Counter[str] = Counter()
        rows = self.db.execute(
            select(Course.skills)
            .join(TrainingSession, TrainingSession.course_id == Course.id)
            .join(Enrollment, Enrollment.session_id == TrainingSession.id)
            .where(Enrollment.status.in_(ENGAGED_STATUSES))
        )
        for (skills,) in rows:
            counter.update(skills)
        return [SkillDemand(skill=s, enrollments=n) for s, n in counter.most_common()]

    def sessions_fill(self, upcoming_only: bool) -> list[SessionFill]:
        stmt = select(TrainingSession).order_by(TrainingSession.start_date)
        if upcoming_only:
            stmt = stmt.where(TrainingSession.start_date >= date.today())
        return [
            SessionFill(
                session_id=s.id,
                course_title=s.course.title,
                start_date=s.start_date,
                capacity=s.capacity,
                reserved_seats=s.reserved_seats,
                fill_rate=_rate(s.reserved_seats, s.capacity),
            )
            for s in self.db.scalars(stmt)
        ]

    def _count(self, stmt: Executable) -> int:
        return int(self.db.scalar(stmt) or 0)


def _rate(part: int, total: int) -> float:
    return round(100 * part / total, 2) if total else 0.0
