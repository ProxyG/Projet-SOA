"""UC1 - Catalogue de formations."""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models import Course, Domain, Level, Modality, Module
from app.repositories import CourseRepository, EnrollmentRepository
from app.schemas import CourseCreate, CourseUpdate, ModuleCreate


class CatalogService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.courses = CourseRepository(db)
        self.enrollments = EnrollmentRepository(db)

    def get_course(self, course_id: int) -> Course:
        course = self.courses.get(course_id)
        if course is None:
            raise NotFoundError(f"Formation {course_id} introuvable")
        return course

    def list_courses(
        self,
        domain: Domain | None = None,
        level: Level | None = None,
        modality: Modality | None = None,
        skill: str | None = None,
        q: str | None = None,
    ) -> list[Course]:
        result = self.courses.list(domain, level, modality)
        if skill:
            needle = skill.lower()
            result = [c for c in result if any(needle in s.lower() for s in c.skills)]
        if q:
            needle = q.lower()
            result = [
                c for c in result if needle in c.title.lower() or needle in c.description.lower()
            ]
        return result

    def load_courses(self, course_ids: Sequence[int]) -> list[Course]:
        """Charge des formations en conservant l'ordre demandé ; échoue si l'une manque."""
        found = {c.id: c for c in self.courses.get_many(list(set(course_ids)))}
        missing = [cid for cid in course_ids if cid not in found]
        if missing:
            raise NotFoundError(f"Formation(s) introuvable(s) : {missing}")
        return [found[cid] for cid in course_ids]

    def create_course(self, data: CourseCreate) -> Course:
        if self.courses.get_by_code(data.code) is not None:
            raise ConflictError(f"Une formation avec le code {data.code} existe déjà")
        course = Course(
            code=data.code,
            title=data.title,
            description=data.description,
            domain=data.domain,
            level=data.level,
            modality=data.modality,
            duration_hours=data.duration_hours,
            skills=data.skills,
            modules=[Module(title=m.title, position=i + 1) for i, m in enumerate(data.modules)],
            prerequisites=self.load_courses(data.prerequisite_ids),
        )
        self.courses.add(course)
        self.db.commit()
        return course

    def update_course(self, course_id: int, data: CourseUpdate) -> Course:
        course = self.get_course(course_id)
        fields = data.model_dump(exclude_unset=True)
        prerequisite_ids: list[int] | None = fields.pop("prerequisite_ids", None)
        for name, value in fields.items():
            if value is not None:
                setattr(course, name, value)
        if prerequisite_ids is not None:
            if course.id in prerequisite_ids:
                raise BusinessRuleError("Une formation ne peut pas être son propre prérequis")
            prerequisites = self.load_courses(prerequisite_ids)
            if self._creates_cycle(course.id, prerequisites):
                raise BusinessRuleError("Ces prérequis créeraient une dépendance circulaire")
            course.prerequisites = prerequisites
        self.db.commit()
        return course

    def delete_course(self, course_id: int) -> None:
        course = self.get_course(course_id)
        if self.enrollments.count_active_for_course(course_id) > 0:
            raise ConflictError("Impossible de supprimer une formation avec des inscrits actifs")
        self.courses.delete(course)
        self.db.commit()

    def add_module(self, course_id: int, data: ModuleCreate) -> Course:
        course = self.get_course(course_id)
        course.modules.append(Module(title=data.title, position=len(course.modules) + 1))
        self.db.commit()
        return course

    @staticmethod
    def _creates_cycle(course_id: int, prerequisites: list[Course]) -> bool:
        stack = list(prerequisites)
        seen: set[int] = set()
        while stack:
            current = stack.pop()
            if current.id == course_id:
                return True
            if current.id in seen:
                continue
            seen.add(current.id)
            stack.extend(current.prerequisites)
        return False
