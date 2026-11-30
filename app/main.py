"""Point d'entrée du microservice Formation."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import models  # noqa: F401  (enregistre les entités dans Base.metadata)
from app.config import settings
from app.database import Base, SessionLocal, engine
from app.exceptions import register_exception_handlers
from app.routers import courses, engineers, enrollments, paths, sessions, stats
from app.seed import seed_demo_data

DESCRIPTION = """
Microservice **Formation de l'ingénieur de demain** de la plateforme SOA.

* **UC1** Catalogue de formations
* **UC2** Parcours d'apprentissage
* **UC3** Sessions de formation
* **UC4** Inscription à une session (saga orchestrée, alternative au 2PC du modèle DTP)
* **UC5** Suivi de progression
* **UC6** Évaluation et certification
* **UC8** Statistiques
"""


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    if settings.seed_demo_data:
        with SessionLocal() as db:
            seed_demo_data(db)
    yield


app = FastAPI(
    title="Formation Service",
    version=settings.service_version,
    description=DESCRIPTION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_exception_handlers(app)

for module in (courses, paths, sessions, enrollments, engineers, stats):
    app.include_router(module.router, prefix=settings.api_prefix)


@app.get("/health", tags=["Supervision"])
def health() -> dict[str, str]:
    """Sonde de santé, utilisable plus tard par l'API Gateway ou le registre de services."""
    return {"status": "UP", "service": settings.service_name, "version": settings.service_version}


# Interface web de démonstration (une page par use case), servie sur /ui.


@app.get("/", include_in_schema=False)
@app.get("/ui", include_in_schema=False)
def ui_redirect() -> RedirectResponse:
    return RedirectResponse(url="/ui/")


@app.get("/ui/config", include_in_schema=False)
def ui_config() -> dict[str, str]:
    return {"api_prefix": settings.api_prefix}


app.mount("/ui", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="ui")
