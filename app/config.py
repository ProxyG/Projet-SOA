"""Configuration du microservice, lue depuis les variables d'environnement ou le fichier .env."""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Paramètres du service. Chaque champ peut être surchargé par une variable d'environnement."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    service_name: str = "formation-service"
    service_version: str = "1.0.0"
    api_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8000

    database_url: str = "sqlite:///./formation.db"
    seed_demo_data: bool = True
    cors_origins: str = "*"

    # Intégration avec le service « profil ingénieur » d'un autre groupe.
    # "stub" : liste locale d'identifiants, en attendant que le service existe.
    # "http" : appel REST réel vers profile_service_url.
    profile_service_mode: Literal["stub", "http"] = "stub"
    profile_service_url: str = "http://localhost:8001"
    profile_engineer_path: str = "/api/v1/engineers/{engineer_id}"
    profile_timeout_seconds: float = 3.0
    stub_engineer_ids: str = "ING-001,ING-002,ING-003,ING-004,ING-005"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def stub_engineer_id_set(self) -> set[str]:
        return {item.strip() for item in self.stub_engineer_ids.split(",") if item.strip()}


settings = Settings()
