"""DTO (Data Transfer Objects) exposés par l'API REST.

Les entités SQLAlchemy ne sortent jamais du service : l'API ne manipule que ces objets,
ce qui découple le contrat d'interface du modèle de persistance.
"""

from datetime import date, datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import Domain, EnrollmentStatus, Level, Modality, SagaStepStatus


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorResponse(BaseModel):
    error: str
    message: str
    saga_id: str | None = None
    enrollment_id: int | None = None


# UC1 - Catalogue


class ModuleCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)


class ModuleRead(ORMModel):
    id: int
    title: str
    position: int


class CourseSummary(ORMModel):
    id: int
    code: str
    title: str
    domain: Domain
    level: Level
    duration_hours: int


class CourseCreate(BaseModel):
    code: str = Field(min_length=2, max_length=30, examples=["IA-GEN-101"])
    title: str = Field(min_length=3, max_length=200)
    description: str = ""
    domain: Domain
    level: Level
    modality: Modality
    duration_hours: int = Field(gt=0, le=1000)
    skills: list[str] = Field(default_factory=list)
    modules: list[ModuleCreate] = Field(default_factory=list)
    prerequisite_ids: list[int] = Field(default_factory=list)


class CourseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = None
    domain: Domain | None = None
    level: Level | None = None
    modality: Modality | None = None
    duration_hours: int | None = Field(default=None, gt=0, le=1000)
    skills: list[str] | None = None
    prerequisite_ids: list[int] | None = None


class CourseRead(ORMModel):
    id: int
    code: str
    title: str
    description: str
    domain: Domain
    level: Level
    modality: Modality
    duration_hours: int
    skills: list[str]
    modules: list[ModuleRead]
    prerequisites: list[CourseSummary]
    has_assessment: bool
    created_at: datetime


# UC2 - Parcours


class PathCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = ""
    target_role: str = Field(min_length=2, max_length=120, examples=["Ingénieur IA"])
    course_ids: list[int] = Field(min_length=1, description="Formations dans l'ordre du parcours")


class PathUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = None
    target_role: str | None = Field(default=None, min_length=2, max_length=120)
    course_ids: list[int] | None = Field(default=None, min_length=1)


class PathStepRead(ORMModel):
    position: int
    course: CourseSummary


class PathRead(ORMModel):
    id: int
    title: str
    description: str
    target_role: str
    total_hours: int
    steps: list[PathStepRead]


# UC3 - Sessions


class SessionCreate(BaseModel):
    course_id: int
    start_date: date
    end_date: date
    trainer: str = Field(min_length=2, max_length=120)
    location: str = Field(default="En ligne", max_length=120)
    capacity: int = Field(ge=1, le=500)

    @model_validator(mode="after")
    def check_dates(self) -> Self:
        if self.end_date < self.start_date:
            raise ValueError("end_date doit être postérieure ou égale à start_date")
        return self


class SessionUpdate(BaseModel):
    start_date: date | None = None
    end_date: date | None = None
    trainer: str | None = Field(default=None, min_length=2, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    capacity: int | None = Field(default=None, ge=1, le=500)


class SessionRead(ORMModel):
    id: int
    course: CourseSummary
    start_date: date
    end_date: date
    trainer: str
    location: str
    capacity: int
    reserved_seats: int
    available_seats: int


# UC4 - Inscriptions et saga


class EnrollmentCreate(BaseModel):
    engineer_id: str = Field(min_length=1, max_length=64, examples=["ING-001"])
    session_id: int


class EnrollmentRead(ORMModel):
    id: int
    engineer_id: str
    session_id: int
    course_id: int
    status: EnrollmentStatus
    saga_id: str
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime


class SagaLogRead(ORMModel):
    step: str
    status: SagaStepStatus
    detail: str
    created_at: datetime


class SagaTrace(BaseModel):
    saga_id: str
    enrollment_id: int | None
    steps: list[SagaLogRead]


# UC5 - Progression


class ProgressRead(BaseModel):
    enrollment_id: int
    engineer_id: str
    course_id: int
    course_title: str
    status: EnrollmentStatus
    total_modules: int
    completed_modules: int
    percent: float
    completed_module_ids: list[int]


class PathProgressStep(BaseModel):
    position: int
    course_id: int
    course_title: str
    completed: bool


class PathProgressRead(BaseModel):
    path_id: int
    title: str
    engineer_id: str
    total_courses: int
    completed_courses: int
    percent: float
    next_course: CourseSummary | None
    steps: list[PathProgressStep]


# UC6 - Évaluation et certification


class QuestionIn(BaseModel):
    question: str = Field(min_length=3)
    choices: list[str] = Field(min_length=2)
    answer: int = Field(ge=0, description="Index (à partir de 0) de la bonne réponse")

    @model_validator(mode="after")
    def check_answer(self) -> Self:
        if self.answer >= len(self.choices):
            raise ValueError("answer doit désigner un des choix proposés")
        return self


class AssessmentUpsert(BaseModel):
    passing_score: float = Field(default=70.0, ge=0, le=100)
    max_attempts: int = Field(default=3, ge=1, le=10)
    questions: list[QuestionIn] = Field(min_length=1)


class QuestionPublic(BaseModel):
    index: int
    question: str
    choices: list[str]


class AssessmentPublic(BaseModel):
    course_id: int
    passing_score: float
    max_attempts: int
    questions: list[QuestionPublic]


class AttemptSubmit(BaseModel):
    answers: list[int] = Field(description="Index de la réponse choisie pour chaque question")


class AttemptRead(ORMModel):
    id: int
    score: float
    passed: bool
    submitted_at: datetime


class CertificateRead(ORMModel):
    code: str
    engineer_id: str
    course_id: int
    course_title: str
    score: float
    issued_at: datetime


class AttemptResult(BaseModel):
    attempt_id: int
    score: float
    passed: bool
    attempts_used: int
    attempts_remaining: int
    certificate: CertificateRead | None


# UC8 - Statistiques


class OverviewStats(BaseModel):
    courses: int
    learning_paths: int
    sessions: int
    upcoming_sessions: int
    enrollments_by_status: dict[str, int]
    certificates_issued: int
    certification_rate: float


class CoursePopularity(BaseModel):
    course_id: int
    code: str
    title: str
    enrollments: int


class CoursePassRate(BaseModel):
    course_id: int
    code: str
    title: str
    candidates: int
    certified: int
    pass_rate: float
    average_score: float


class SkillDemand(BaseModel):
    skill: str
    enrollments: int


class SessionFill(BaseModel):
    session_id: int
    course_title: str
    start_date: date
    capacity: int
    reserved_seats: int
    fill_rate: float
