"""UC8 - Statistiques et pilotage."""

from fastapi import APIRouter, Query

from app.dependencies import DbSession
from app.schemas import CoursePassRate, CoursePopularity, OverviewStats, SessionFill, SkillDemand
from app.services.stats_service import StatsService

router = APIRouter(prefix="/stats", tags=["Statistiques (UC8)"])


@router.get("/overview", response_model=OverviewStats)
def overview(db: DbSession) -> OverviewStats:
    return StatsService(db).overview()


@router.get("/top-courses", response_model=list[CoursePopularity])
def top_courses(
    db: DbSession, limit: int = Query(default=5, ge=1, le=50)
) -> list[CoursePopularity]:
    """Formations les plus suivies (inscriptions actives)."""
    return StatsService(db).top_courses(limit)


@router.get("/pass-rates", response_model=list[CoursePassRate])
def pass_rates(db: DbSession) -> list[CoursePassRate]:
    """Taux de certification et score moyen par formation évaluée."""
    return StatsService(db).pass_rates()


@router.get("/skills", response_model=list[SkillDemand])
def skills_demand(db: DbSession) -> list[SkillDemand]:
    """Compétences les plus recherchées, pondérées par le nombre d'inscrits."""
    return StatsService(db).skills_demand()


@router.get("/sessions-fill", response_model=list[SessionFill])
def sessions_fill(db: DbSession, upcoming: bool = True) -> list[SessionFill]:
    """Taux de remplissage des sessions."""
    return StatsService(db).sessions_fill(upcoming)
