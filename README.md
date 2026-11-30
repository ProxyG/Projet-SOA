# Formation Service : la formation de l'ingénieur de demain

Microservice Python (FastAPI) de la plateforme SOA de la classe. Il gère le catalogue de
formations, les parcours, les sessions, les inscriptions, la progression, la certification et
les statistiques de formation des ingénieurs.

## Use cases couverts

| # | Use case | Ressources REST |
|---|---|---|
| UC1 | Catalogue de formations | `/courses` |
| UC2 | Parcours d'apprentissage | `/paths` |
| UC3 | Sessions de formation | `/sessions` |
| UC4 | Inscription à une session (saga, modèle DTP) | `/enrollments` |
| UC5 | Suivi de progression | `/enrollments/{id}/progress`, `/engineers/{id}/progress`, `/paths/{id}/progress/{engineer}` |
| UC6 | Évaluation et certification | `/courses/{id}/assessment`, `/enrollments/{id}/attempts`, `/certificates/{code}` |
| UC8 | Statistiques | `/stats/*` |

## Démarrage rapide

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (source .venv/bin/activate sous Linux/macOS)
pip install -r requirements.txt
python -m app
```

* Interface web de démonstration : http://localhost:8000/ui/ (un onglet par use case)
* Documentation interactive (Swagger) : http://localhost:8000/docs
* Contrat OpenAPI à partager avec les autres groupes : http://localhost:8000/openapi.json
* Sonde de santé : http://localhost:8000/health

Au premier lancement, un jeu de démonstration est chargé : 7 formations, 2 parcours,
7 sessions, 5 inscriptions et 1 certificat. Pour démarrer avec une base vide, positionnez
`SEED_DEMO_DATA=false`.

### Avec Docker

```bash
docker build -t formation-service:1.0.0 .
docker run -p 8000:8000 -v formation-data:/service/data formation-service:1.0.0
```

### Tests

```bash
pip install -r requirements-dev.txt
pytest
```

Les tests utilisent une base SQLite en mémoire et un faux service profil. Ils couvrent les
cas nominaux, les règles métier et chaque scénario de compensation de la saga.

## Interface web

Une interface volontairement simple (HTML, CSS et JavaScript sans framework, dans
`app/static/`) est servie par le service sur `/ui/`. Chaque onglet appelle directement les
endpoints REST d'un use case :

| Onglet | Fonctions accessibles |
|---|---|
| UC1 Catalogue | Recherche et filtres, détail, création, modification, suppression, ajout de module |
| UC2 Parcours | Liste, création, suppression, progression d'un ingénieur dans un parcours |
| UC3 Sessions | Liste, planification, modification de la capacité, suppression |
| UC4 Inscriptions | Inscription, trace de la saga avec les compensations, filtres, annulation |
| UC5 Progression | Progression d'un ingénieur, validation des modules par case à cocher |
| UC6 Certification | QCM, résultat, tentatives, certificats, vérification, définition du QCM |
| UC8 Statistiques | Indicateurs clés, formations et compétences les plus demandées, réussite, remplissage |

Scénario de démonstration conseillé : inscrire `ING-005` à la session 1, puis `ING-999` pour
montrer la compensation, valider les modules de `ING-005` dans l'onglet Progression, passer le
QCM dans l'onglet Certification, puis vérifier le certificat obtenu.

## Architecture

```
app/
├── main.py              Application FastAPI, routes, /health
├── config.py            Configuration (variables d'environnement, .env)
├── database.py          Connexion SQLAlchemy (Resource Manager local)
├── models.py            Entités persistées
├── schemas.py           DTO Pydantic exposés par l'API
├── repositories.py      Accès aux données (seule couche qui écrit du SQL)
├── services/            Règles métier, une classe par use case
├── routers/             Contrôleurs REST
├── saga.py              Orchestrateur de saga (transactions distribuées)
├── clients/
│   └── profile_client.py  Client du service « profil ingénieur » (autre groupe)
├── seed.py              Jeu de démonstration
└── static/              Interface web (index.html, app.js, style.css)
```

Le découpage reprend celui du TP3 Spring Boot : **controller → service → repository**.
Les entités ne sortent jamais du service : l'API n'expose que des DTO, ce qui permet de faire
évoluer la base sans casser le contrat utilisé par les autres microservices.

## Modèle DTP et saga d'inscription (UC4)

Le modèle **X/Open DTP** (Distributed Transaction Processing) définit trois acteurs :
l'**AP** (programme applicatif), les **RM** (gestionnaires de ressources, typiquement des bases
de données) et le **TM** (gestionnaire de transactions). Le TM garantit l'atomicité grâce au
**commit à deux phases (2PC)** : il demande à chaque RM s'il est prêt (prepare), puis valide
partout (commit) ou annule partout (rollback).

Entre microservices, ce modèle atteint ses limites :

* chaque service possède sa propre base, qu'aucun coordinateur externe ne doit verrouiller ;
* les échanges passent par HTTP/REST, sans interface XA ;
* le 2PC est bloquant : si le coordinateur tombe entre les deux phases, les verrous restent.

Ce service applique donc le **pattern Saga orchestrée**. La transaction globale « inscrire un
ingénieur » est découpée en transactions locales, chacune validée immédiatement et associée à
une action compensatoire :

| Étape | Action (transaction locale) | Compensation |
|---|---|---|
| 1. `create_enrollment` | Inscription créée au statut `PENDING` | Passage au statut `FAILED` |
| 2. `reserve_seat` | Place réservée par un `UPDATE` atomique conditionnel | Libération de la place |
| 3. `verify_engineer` | Appel REST au service profil | Aucune (lecture seule) |
| 4. `confirm_enrollment` | Inscription passée au statut `CONFIRMED` | |

```mermaid
sequenceDiagram
    participant C as Client
    participant O as Orchestrateur (TM)
    participant DB as Base Formation (RM)
    participant P as Service Profil (autre groupe)
    C->>O: POST /enrollments
    O->>DB: 1. create_enrollment (PENDING)
    O->>DB: 2. reserve_seat
    O->>P: 3. GET /engineers/{id}
    P->>O: 404 ingénieur inconnu
    O->>DB: compensation 2 : release_seat
    O->>DB: compensation 1 : statut FAILED
    O->>C: 404 SagaFailedError (saga_id, enrollment_id)
```

Correspondance avec le modèle DTP :

| Modèle X/Open DTP | Ce microservice |
|---|---|
| AP (Application Program) | `EnrollmentService.enroll` |
| TM (Transaction Manager) | `SagaOrchestrator` (`app/saga.py`) |
| RM (Resource Manager) | Base du service Formation, base du service Profil |
| Phase prepare / commit | Remplacée par des commits locaux successifs |
| Rollback global | Remplacé par les compensations, exécutées en ordre inverse |

Chaque étape est journalisée dans la table `saga_logs`. La trace complète d'une inscription
est consultable via `GET /api/v1/enrollments/{id}/saga`, ce qui permet de démontrer
la compensation en direct, par exemple en inscrivant un identifiant inconnu comme `ING-999`.

## Intégration avec les autres microservices

L'API Gateway et le registre de services n'étant pas encore choisis par la classe, le service
est conçu pour s'y brancher sans modification de code :

* **Préfixe d'API** `/api/v1` configurable (`API_PREFIX`), pour un routage par la gateway.
* **Sonde `/health`** au format `{"status": "UP"}`, compatible avec les health checks d'une
  gateway, de Docker, de Kubernetes ou d'Eureka.
* **Port configurable** (`PORT`).
* **Service profil** : en mode `stub` (par défaut), les identifiants `ING-001` à `ING-005`
  sont considérés comme existants. Quand le groupe concerné aura livré son service, il suffira
  de positionner `PROFILE_SERVICE_MODE=http` et `PROFILE_SERVICE_URL`. Le contrat attendu est
  `GET {PROFILE_SERVICE_URL}/api/v1/engineers/{engineer_id}`, qui renvoie 200 si l'ingénieur
  existe et 404 sinon (chemin modifiable via `PROFILE_ENGINEER_PATH`).

Toutes les variables sont listées dans `.env.example`.

## Format des erreurs

Toutes les erreurs métier partagent le même format JSON :

```json
{ "error": "SagaFailedError", "message": "Ingénieur ING-999 inconnu du service profil",
  "saga_id": "5d8f25b1-...", "enrollment_id": 6 }
```

| Code | Signification |
|---|---|
| 404 | Ressource introuvable |
| 409 | Conflit (code en double, session complète, déjà inscrit, déjà certifié) |
| 422 | Règle métier non respectée (prérequis, dates, tentatives épuisées) |
| 503 | Service distant indisponible (service profil) |

## Exemple de scénario complet

```bash
# 1. Inscrire ING-002 à la session 1 (saga réussie)
curl -X POST localhost:8000/api/v1/enrollments -H "Content-Type: application/json" \
     -d '{"engineer_id": "ING-002", "session_id": 1}'

# 2. Voir les étapes de la saga
curl localhost:8000/api/v1/enrollments/6/saga

# 3. Valider un module, puis consulter la progression
curl -X POST localhost:8000/api/v1/enrollments/6/modules/1/complete
curl localhost:8000/api/v1/enrollments/6/progress

# 4. Passer l'évaluation une fois tous les modules terminés
curl -X POST localhost:8000/api/v1/enrollments/6/attempts -H "Content-Type: application/json" \
     -d '{"answers": [0, 1, 1]}'

# 5. Vérifier un certificat et consulter les statistiques
curl localhost:8000/api/v1/certificates/CERT-XXXXXXXXXXXXXXXX
curl localhost:8000/api/v1/stats/overview
```

Les identifiants (6, 1...) dépendent de l'état de votre base : reprenez ceux renvoyés par les
appels précédents.

## Pistes pour la suite

* UC7 (recommandation de formations) : non retenu pour cette version.
* Authentification JWT commune, dès que la classe aura choisi la gateway.
* PostgreSQL en production : ajouter `psycopg[binary]` aux dépendances et renseigner
  `DATABASE_URL`.
* Publication d'événements (inscription confirmée, certificat délivré) pour une saga
  chorégraphiée, si la classe adopte un broker de messages.
