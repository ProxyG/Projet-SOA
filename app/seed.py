"""Jeu de données de démonstration, chargé au démarrage si la base est vide (SEED_DEMO_DATA)."""

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.clients.profile_client import StubProfileClient
from app.config import settings
from app.models import Course, Domain, Level, Modality
from app.schemas import (
    AssessmentUpsert,
    AttemptSubmit,
    CourseCreate,
    EnrollmentCreate,
    ModuleCreate,
    PathCreate,
    QuestionIn,
    SessionCreate,
)
from app.services.assessment_service import AssessmentService
from app.services.catalog_service import CatalogService
from app.services.enrollment_service import EnrollmentService
from app.services.path_service import PathService
from app.services.progress_service import ProgressService
from app.services.session_service import SessionService


def _modules(*titles: str) -> list[ModuleCreate]:
    return [ModuleCreate(title=title) for title in titles]


COURSES: list[CourseCreate] = [
    CourseCreate(
        code="IA-FND-101",
        title="Fondamentaux de l'intelligence artificielle",
        description="Apprentissage supervisé, évaluation de modèles et éthique de l'IA.",
        domain=Domain.IA,
        level=Level.DEBUTANT,
        modality=Modality.DISTANCIEL,
        duration_hours=30,
        skills=["Python", "Machine Learning", "Éthique de l'IA"],
        modules=_modules("Introduction à l'IA", "Régression et classification", "Éthique et biais"),
    ),
    CourseCreate(
        code="IA-GEN-201",
        title="IA générative et grands modèles de langage",
        description="Prompting, RAG, agents et mise en production d'applications LLM.",
        domain=Domain.IA,
        level=Level.INTERMEDIAIRE,
        modality=Modality.HYBRIDE,
        duration_hours=35,
        skills=["LLM", "RAG", "Prompt engineering", "Python"],
        modules=_modules("Fonctionnement des LLM", "Prompt engineering", "RAG", "Agents"),
    ),
    CourseCreate(
        code="DATA-MLOPS-301",
        title="MLOps : industrialiser les modèles",
        description="Pipelines, suivi d'expériences, déploiement et supervision de modèles.",
        domain=Domain.DATA,
        level=Level.AVANCE,
        modality=Modality.DISTANCIEL,
        duration_hours=28,
        skills=["MLOps", "Docker", "CI/CD", "Supervision"],
        modules=_modules("Cycle de vie d'un modèle", "Pipelines", "Déploiement", "Supervision"),
    ),
    CourseCreate(
        code="CLOUD-K8S-201",
        title="Cloud native et Kubernetes",
        description="Conteneurs, orchestration, microservices et observabilité.",
        domain=Domain.CLOUD,
        level=Level.INTERMEDIAIRE,
        modality=Modality.PRESENTIEL,
        duration_hours=32,
        skills=["Docker", "Kubernetes", "Microservices"],
        modules=_modules("Conteneurs", "Kubernetes", "Observabilité"),
    ),
    CourseCreate(
        code="CYBER-DEV-201",
        title="Sécurité applicative et DevSecOps",
        description="OWASP, sécurité des API et intégration de la sécurité dans la CI/CD.",
        domain=Domain.CYBERSECURITE,
        level=Level.INTERMEDIAIRE,
        modality=Modality.DISTANCIEL,
        duration_hours=24,
        skills=["OWASP", "Sécurité des API", "DevSecOps", "CI/CD"],
        modules=_modules("Top 10 OWASP", "Sécuriser une API", "DevSecOps"),
    ),
    CourseCreate(
        code="GREEN-IT-101",
        title="Numérique responsable et éco-conception",
        description="Mesurer et réduire l'empreinte environnementale des services numériques.",
        domain=Domain.DEVELOPPEMENT_DURABLE,
        level=Level.DEBUTANT,
        modality=Modality.DISTANCIEL,
        duration_hours=12,
        skills=["Éco-conception", "Green IT"],
        modules=_modules("Impacts du numérique", "Éco-conception logicielle"),
    ),
    CourseCreate(
        code="SOFT-LEAD-101",
        title="Leadership et gestion de projet agile",
        description="Animer une équipe, conduire le changement et piloter en mode agile.",
        domain=Domain.SOFT_SKILLS,
        level=Level.DEBUTANT,
        modality=Modality.PRESENTIEL,
        duration_hours=16,
        skills=["Leadership", "Scrum", "Communication"],
        modules=_modules("Posture de leader", "Scrum en pratique"),
    ),
]

PREREQUISITES: dict[str, list[str]] = {
    "IA-GEN-201": ["IA-FND-101"],
    "DATA-MLOPS-301": ["IA-FND-101"],
}

PATHS: list[tuple[str, str, str, list[str]]] = [
    (
        "Ingénieur IA",
        "Des bases du machine learning jusqu'à la mise en production de LLM.",
        "Ingénieur IA",
        ["IA-FND-101", "IA-GEN-201", "DATA-MLOPS-301"],
    ),
    (
        "Ingénieur Cloud et DevSecOps",
        "Concevoir, déployer et sécuriser des architectures cloud native.",
        "Ingénieur Cloud",
        ["CLOUD-K8S-201", "CYBER-DEV-201", "GREEN-IT-101"],
    ),
]

SESSIONS: list[tuple[str, str, int]] = [
    ("IA-FND-101", "Dr. Amira Ben Salah", 25),
    ("IA-GEN-201", "Dr. Karim Trabelsi", 20),
    ("DATA-MLOPS-301", "Sami Gharbi", 15),
    ("CLOUD-K8S-201", "Leila Mansour", 18),
    ("CYBER-DEV-201", "Youssef Hamdi", 20),
    ("GREEN-IT-101", "Nadia Ferchichi", 30),
    ("SOFT-LEAD-101", "Mehdi Jaziri", 12),
]

QUIZ_IA = AssessmentUpsert(
    passing_score=70,
    max_attempts=3,
    questions=[
        QuestionIn(
            question="Quel type d'apprentissage utilise des données étiquetées ?",
            choices=["Supervisé", "Non supervisé", "Par renforcement"],
            answer=0,
        ),
        QuestionIn(
            question="Quel indicateur convient à une classification déséquilibrée ?",
            choices=["Accuracy seule", "F1-score", "Erreur quadratique moyenne"],
            answer=1,
        ),
        QuestionIn(
            question="Comment appelle-t-on un modèle qui apprend le bruit des données ?",
            choices=["Sous-apprentissage", "Surapprentissage", "Régularisation"],
            answer=1,
        ),
    ],
)

DEMO_ENROLLMENTS: list[tuple[str, str]] = [
    ("ING-001", "IA-FND-101"),
    ("ING-002", "IA-FND-101"),
    ("ING-003", "CLOUD-K8S-201"),
    ("ING-001", "CYBER-DEV-201"),
    ("ING-004", "CLOUD-K8S-201"),
]


def seed_demo_data(db: Session) -> None:
    """Charge le jeu de démonstration en passant par les services (donc par leurs contrôles)."""
    if (db.scalar(select(func.count(Course.id))) or 0) > 0:
        return

    catalog = CatalogService(db)
    course_ids: dict[str, int] = {}
    for course_data in COURSES:
        prerequisite_ids = [course_ids[c] for c in PREREQUISITES.get(course_data.code, [])]
        course = catalog.create_course(
            course_data.model_copy(update={"prerequisite_ids": prerequisite_ids})
        )
        course_ids[course.code] = course.id

    for title, description, target_role, codes in PATHS:
        PathService(db).create_path(
            PathCreate(
                title=title,
                description=description,
                target_role=target_role,
                course_ids=[course_ids[c] for c in codes],
            )
        )

    first_start = date.today() + timedelta(days=14)
    session_ids: dict[str, int] = {}
    for week, (code, trainer, capacity) in enumerate(SESSIONS):
        start = first_start + timedelta(weeks=week)
        session = SessionService(db).create_session(
            SessionCreate(
                course_id=course_ids[code],
                start_date=start,
                end_date=start + timedelta(days=4),
                trainer=trainer,
                capacity=capacity,
            )
        )
        session_ids[code] = session.id

    assessments = AssessmentService(db)
    assessments.upsert_assessment(course_ids["IA-FND-101"], QUIZ_IA)

    # Quelques inscriptions pour que les statistiques (UC8) ne soient pas vides.
    enrollments = EnrollmentService(db, StubProfileClient(settings.stub_engineer_id_set))
    for engineer_id, code in DEMO_ENROLLMENTS:
        enrollments.enroll(EnrollmentCreate(engineer_id=engineer_id, session_id=session_ids[code]))

    # ING-001 termine la formation IA et obtient son certificat.
    first = enrollments.list_enrollments(engineer_id="ING-001")[0]
    progress = ProgressService(db)
    for module in catalog.get_course(course_ids["IA-FND-101"]).modules:
        progress.complete_module(first.id, module.id)
    assessments.submit_attempt(first.id, AttemptSubmit(answers=[0, 1, 1]))
