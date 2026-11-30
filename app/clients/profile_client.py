"""Client du service « profil ingénieur » (microservice d'un autre groupe).

Tant que la classe n'a pas livré ce service, le mode "stub" simule ses réponses à partir d'une
liste d'identifiants configurée. Le passage en mode "http" ne demande aucun changement de code :
il suffit de renseigner PROFILE_SERVICE_MODE=http et PROFILE_SERVICE_URL.
"""

from typing import Protocol

import httpx

from app.config import settings
from app.exceptions import ExternalServiceError


class ProfileClient(Protocol):
    def engineer_exists(self, engineer_id: str) -> bool:
        """Retourne True si l'ingénieur existe, False sinon.

        Lève ExternalServiceError si le service distant ne peut pas répondre.
        """
        ...


class StubProfileClient:
    def __init__(self, known_ids: set[str]) -> None:
        self.known_ids = known_ids

    def engineer_exists(self, engineer_id: str) -> bool:
        return engineer_id in self.known_ids


class HttpProfileClient:
    def __init__(self, base_url: str, path_template: str, timeout_seconds: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.path_template = path_template
        self.timeout_seconds = timeout_seconds

    def engineer_exists(self, engineer_id: str) -> bool:
        url = self.base_url + self.path_template.format(engineer_id=engineer_id)
        try:
            response = httpx.get(url, timeout=self.timeout_seconds)
        except httpx.RequestError as exc:
            raise ExternalServiceError(f"Service profil injoignable : {exc}") from exc
        if response.status_code == 200:
            return True
        if response.status_code == 404:
            return False
        raise ExternalServiceError(
            f"Réponse inattendue du service profil (HTTP {response.status_code})"
        )


def get_profile_client() -> ProfileClient:
    """Dépendance FastAPI : remplaçable dans les tests via app.dependency_overrides."""
    if settings.profile_service_mode == "http":
        return HttpProfileClient(
            settings.profile_service_url,
            settings.profile_engineer_path,
            settings.profile_timeout_seconds,
        )
    return StubProfileClient(settings.stub_engineer_id_set)
