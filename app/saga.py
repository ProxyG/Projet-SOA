"""Orchestrateur de saga : alternative au 2PC du modèle DTP pour les microservices.

Dans le modèle X/Open DTP, un Transaction Manager coordonne les Resource Managers en deux
phases (prepare, commit). Entre microservices, chaque service possède sa base et
communique en HTTP : aucun coordinateur ne peut verrouiller les ressources des autres.

La saga découpe donc la transaction globale en transactions locales, chacune validée
immédiatement. Chaque étape déclare une action compensatoire. En cas d'échec d'une étape,
l'orchestrateur exécute les compensations des étapes déjà réussies, dans l'ordre inverse.
Toutes les étapes sont journalisées dans la table saga_logs.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import SagaLog, SagaStepStatus
from app.repositories import SagaLogRepository


@dataclass
class SagaStep:
    name: str
    action: Callable[[], None]
    compensation: Callable[[], None] | None = None


class SagaOrchestrator:
    def __init__(self, db: Session, saga_id: str) -> None:
        self.db = db
        self.saga_id = saga_id
        self.enrollment_id: int | None = None
        self.logs = SagaLogRepository(db)

    def run(self, steps: list[SagaStep]) -> None:
        """Exécute les étapes. En cas d'échec, compense puis relance l'exception d'origine."""
        done: list[SagaStep] = []
        for step in steps:
            try:
                step.action()
            except Exception as exc:
                self.db.rollback()
                self._log(step.name, SagaStepStatus.FAILED, str(getattr(exc, "message", exc)))
                self._compensate(done)
                raise
            self._log(step.name, SagaStepStatus.SUCCEEDED)
            done.append(step)

    def _compensate(self, done: list[SagaStep]) -> None:
        for step in reversed(done):
            if step.compensation is None:
                continue
            try:
                step.compensation()
                self._log(step.name, SagaStepStatus.COMPENSATED)
            except Exception as exc:  # une compensation ratée est tracée, pas masquée
                self.db.rollback()
                self._log(step.name, SagaStepStatus.COMPENSATION_FAILED, str(exc))

    def _log(self, step: str, status: SagaStepStatus, detail: str = "") -> None:
        self.logs.add(
            SagaLog(
                saga_id=self.saga_id,
                enrollment_id=self.enrollment_id,
                step=step,
                status=status,
                detail=detail,
            )
        )
        self.db.commit()
