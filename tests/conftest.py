from collections.abc import Callable, Generator
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.clients.profile_client import get_profile_client
from app.database import Base, get_db
from app.exceptions import ExternalServiceError
from app.main import app

API = "/api/v1"


class FakeProfileClient:
    """Double du service profil : simule un ingénieur connu, inconnu ou un service en panne."""

    def __init__(self) -> None:
        self.known_ids = {"ING-001", "ING-002", "ING-003"}
        self.available = True

    def engineer_exists(self, engineer_id: str) -> bool:
        if not self.available:
            raise ExternalServiceError("Service profil injoignable")
        return engineer_id in self.known_ids


@pytest.fixture()
def profiles() -> FakeProfileClient:
    return FakeProfileClient()


@pytest.fixture()
def client(profiles: FakeProfileClient) -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db() -> Generator[Session, None, None]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_profile_client] = lambda: profiles
    yield TestClient(app)
    app.dependency_overrides.clear()
    engine.dispose()


def course_payload(code: str = "IA-101", **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": code,
        "title": f"Formation {code}",
        "description": "Description de test",
        "domain": "IA",
        "level": "DEBUTANT",
        "modality": "DISTANCIEL",
        "duration_hours": 20,
        "skills": ["Python", "Machine Learning"],
        "modules": [{"title": "Module 1"}, {"title": "Module 2"}],
    }
    payload.update(overrides)
    return payload


@pytest.fixture()
def create_course(client: TestClient) -> Callable[..., dict[str, Any]]:
    def _create(code: str = "IA-101", **overrides: Any) -> dict[str, Any]:
        response = client.post(f"{API}/courses", json=course_payload(code, **overrides))
        assert response.status_code == 201, response.text
        return response.json()

    return _create


@pytest.fixture()
def create_session(client: TestClient) -> Callable[..., dict[str, Any]]:
    def _create(course_id: int, capacity: int = 10, days_ahead: int = 7) -> dict[str, Any]:
        start = date.today() + timedelta(days=days_ahead)
        response = client.post(
            f"{API}/sessions",
            json={
                "course_id": course_id,
                "start_date": start.isoformat(),
                "end_date": (start + timedelta(days=2)).isoformat(),
                "trainer": "Formateur Test",
                "capacity": capacity,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()

    return _create


@pytest.fixture()
def enroll(client: TestClient) -> Callable[[str, int], Any]:
    def _enroll(engineer_id: str, session_id: int) -> Any:
        return client.post(
            f"{API}/enrollments", json={"engineer_id": engineer_id, "session_id": session_id}
        )

    return _enroll
