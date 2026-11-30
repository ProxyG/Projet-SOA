"""Entités persistées du microservice Formation."""

import enum
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Column,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Domain(str, enum.Enum):
    IA = "IA"
    DATA = "DATA"
    CLOUD = "CLOUD"
    DEVOPS = "DEVOPS"
    CYBERSECURITE = "CYBERSECURITE"
    IOT = "IOT"
    LOGICIEL = "LOGICIEL"
    SOFT_SKILLS = "SOFT_SKILLS"
    DEVELOPPEMENT_DURABLE = "DEVELOPPEMENT_DURABLE"


class Level(str, enum.Enum):
    DEBUTANT = "DEBUTANT"
    INTERMEDIAIRE = "INTERMEDIAIRE"
    AVANCE = "AVANCE"


class Modality(str, enum.Enum):
    PRESENTIEL = "PRESENTIEL"
    DISTANCIEL = "DISTANCIEL"
    HYBRIDE = "HYBRIDE"


class EnrollmentStatus(str, enum.Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


ACTIVE_STATUSES = (
    EnrollmentStatus.PENDING,
    EnrollmentStatus.CONFIRMED,
    EnrollmentStatus.COMPLETED,
)


class SagaStepStatus(str, enum.Enum):
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    COMPENSATED = "COMPENSATED"
    COMPENSATION_FAILED = "COMPENSATION_FAILED"


course_prerequisites = Table(
    "course_prerequisites",
    Base.metadata,
    Column("course_id", ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
    Column("prerequisite_id", ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True),
)


class Course(Base):
    """Formation du catalogue (UC1)."""

    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    domain: Mapped[Domain] = mapped_column(Enum(Domain))
    level: Mapped[Level] = mapped_column(Enum(Level))
    modality: Mapped[Modality] = mapped_column(Enum(Modality))
    duration_hours: Mapped[int]
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    modules: Mapped[list["Module"]] = relationship(
        back_populates="course", cascade="all, delete-orphan", order_by="Module.position"
    )
    prerequisites: Mapped[list["Course"]] = relationship(
        secondary=course_prerequisites,
        primaryjoin="Course.id == course_prerequisites.c.course_id",
        secondaryjoin="Course.id == course_prerequisites.c.prerequisite_id",
    )
    sessions: Mapped[list["TrainingSession"]] = relationship(
        back_populates="course", cascade="all, delete-orphan"
    )
    assessment: Mapped["Assessment | None"] = relationship(
        back_populates="course", cascade="all, delete-orphan"
    )

    @property
    def has_assessment(self) -> bool:
        return self.assessment is not None


class Module(Base):
    """Chapitre d'une formation, unité de mesure de la progression (UC5)."""

    __tablename__ = "modules"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    position: Mapped[int]

    course: Mapped[Course] = relationship(back_populates="modules")


class LearningPath(Base):
    """Parcours d'apprentissage : suite ordonnée de formations vers un métier cible (UC2)."""

    __tablename__ = "learning_paths"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    target_role: Mapped[str] = mapped_column(String(120))

    steps: Mapped[list["PathStep"]] = relationship(
        back_populates="path", cascade="all, delete-orphan", order_by="PathStep.position"
    )

    @property
    def total_hours(self) -> int:
        return sum(step.course.duration_hours for step in self.steps)


class PathStep(Base):
    __tablename__ = "path_steps"

    id: Mapped[int] = mapped_column(primary_key=True)
    path_id: Mapped[int] = mapped_column(ForeignKey("learning_paths.id", ondelete="CASCADE"))
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    position: Mapped[int]

    path: Mapped[LearningPath] = relationship(back_populates="steps")
    course: Mapped[Course] = relationship()


class TrainingSession(Base):
    """Session planifiée d'une formation, avec une capacité limitée (UC3)."""

    __tablename__ = "training_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    trainer: Mapped[str] = mapped_column(String(120))
    location: Mapped[str] = mapped_column(String(120), default="En ligne")
    capacity: Mapped[int]
    reserved_seats: Mapped[int] = mapped_column(default=0)

    course: Mapped[Course] = relationship(back_populates="sessions")

    @property
    def available_seats(self) -> int:
        return self.capacity - self.reserved_seats


class Enrollment(Base):
    """Inscription d'un ingénieur à une session (UC4)."""

    __tablename__ = "enrollments"

    id: Mapped[int] = mapped_column(primary_key=True)
    engineer_id: Mapped[str] = mapped_column(String(64), index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("training_sessions.id", ondelete="CASCADE"))
    status: Mapped[EnrollmentStatus] = mapped_column(
        Enum(EnrollmentStatus), default=EnrollmentStatus.PENDING
    )
    saga_id: Mapped[str] = mapped_column(String(36), index=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    session: Mapped[TrainingSession] = relationship()
    completions: Mapped[list["ModuleCompletion"]] = relationship(
        back_populates="enrollment", cascade="all, delete-orphan"
    )
    attempts: Mapped[list["Attempt"]] = relationship(
        back_populates="enrollment", cascade="all, delete-orphan"
    )

    @property
    def course_id(self) -> int:
        return self.session.course_id


class ModuleCompletion(Base):
    __tablename__ = "module_completions"
    __table_args__ = (UniqueConstraint("enrollment_id", "module_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    enrollment_id: Mapped[int] = mapped_column(ForeignKey("enrollments.id", ondelete="CASCADE"))
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    enrollment: Mapped[Enrollment] = relationship(back_populates="completions")


class Assessment(Base):
    """Évaluation (QCM) de fin de formation (UC6).

    questions : liste de {"question": str, "choices": [str], "answer": int}.
    """

    __tablename__ = "assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), unique=True
    )
    passing_score: Mapped[float] = mapped_column(Float, default=70.0)
    max_attempts: Mapped[int] = mapped_column(default=3)
    questions: Mapped[list[dict[str, object]]] = mapped_column(JSON)

    course: Mapped[Course] = relationship(back_populates="assessment")


class Attempt(Base):
    __tablename__ = "attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    enrollment_id: Mapped[int] = mapped_column(ForeignKey("enrollments.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float)
    passed: Mapped[bool]
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    enrollment: Mapped[Enrollment] = relationship(back_populates="attempts")


class Certificate(Base):
    """Certificat délivré après réussite de l'évaluation, vérifiable par son code (UC6)."""

    __tablename__ = "certificates"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("enrollments.id", ondelete="CASCADE"), unique=True
    )
    engineer_id: Mapped[str] = mapped_column(String(64), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    course: Mapped[Course] = relationship()

    @property
    def course_title(self) -> str:
        return self.course.title


class SagaLog(Base):
    """Journal des étapes d'une saga : rend visible le déroulé de la transaction distribuée."""

    __tablename__ = "saga_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    saga_id: Mapped[str] = mapped_column(String(36), index=True)
    enrollment_id: Mapped[int | None] = mapped_column(default=None)
    step: Mapped[str] = mapped_column(String(60))
    status: Mapped[SagaStepStatus] = mapped_column(Enum(SagaStepStatus))
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
