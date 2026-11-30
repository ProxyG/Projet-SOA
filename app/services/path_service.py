"""UC2 - Parcours d'apprentissage."""

from sqlalchemy.orm import Session

from app.exceptions import BusinessRuleError, NotFoundError
from app.models import LearningPath, PathStep
from app.repositories import PathRepository
from app.schemas import PathCreate, PathUpdate
from app.services.catalog_service import CatalogService


class PathService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.paths = PathRepository(db)
        self.catalog = CatalogService(db)

    def get_path(self, path_id: int) -> LearningPath:
        path = self.paths.get(path_id)
        if path is None:
            raise NotFoundError(f"Parcours {path_id} introuvable")
        return path

    def list_paths(self, target_role: str | None = None) -> list[LearningPath]:
        return self.paths.list(target_role)

    def create_path(self, data: PathCreate) -> LearningPath:
        path = LearningPath(
            title=data.title, description=data.description, target_role=data.target_role
        )
        path.steps = self._build_steps(data.course_ids)
        self.paths.add(path)
        self.db.commit()
        return path

    def update_path(self, path_id: int, data: PathUpdate) -> LearningPath:
        path = self.get_path(path_id)
        fields = data.model_dump(exclude_unset=True)
        course_ids: list[int] | None = fields.pop("course_ids", None)
        for name, value in fields.items():
            if value is not None:
                setattr(path, name, value)
        if course_ids is not None:
            path.steps.clear()
            self.db.flush()
            path.steps.extend(self._build_steps(course_ids))
        self.db.commit()
        return path

    def delete_path(self, path_id: int) -> None:
        self.paths.delete(self.get_path(path_id))
        self.db.commit()

    def _build_steps(self, course_ids: list[int]) -> list[PathStep]:
        if len(set(course_ids)) != len(course_ids):
            raise BusinessRuleError("Une formation ne peut apparaître qu'une fois dans un parcours")
        courses = self.catalog.load_courses(course_ids)
        return [PathStep(course=course, position=i + 1) for i, course in enumerate(courses)]
