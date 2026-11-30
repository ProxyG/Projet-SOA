"""Dépendances FastAPI partagées par les routers."""

from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy.orm import Session

from app.clients.profile_client import ProfileClient, get_profile_client
from app.database import get_db
from app.schemas import ErrorResponse

DbSession = Annotated[Session, Depends(get_db)]
Profiles = Annotated[ProfileClient, Depends(get_profile_client)]


def error_responses(*codes: int) -> dict[int | str, dict[str, Any]]:
    """Documente dans Swagger le format d'erreur commun pour les codes donnés."""
    return {code: {"model": ErrorResponse} for code in codes}
