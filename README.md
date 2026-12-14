# Kubernetes-Hosted Django & FastAPI Service Platform

A multi-service backend and background-processing platform combining **Django** (core relational models, administrative console, and workflow endpoints) and **FastAPI** (asynchronous job submission, batch ingestion, and status APIs), paired with **Celery** workers (`worker_service`), **PostgreSQL** (`psycopg` and async SQLAlchemy), **Redis** or **AWS SQS** broker configurations, **AWS S3** artifact support, **Kubernetes** manifests, **Terraform** modules, and **GitHub Actions** workflows.

## Architecture Overview

```text
                       +-----------------------+
                       |   GitHub Actions CI/CD|
                       +-----------+-----------+
                                   |
        +--------------------------+--------------------------+
        | (Terraform IaC)                                     | (Containers & Kubernetes)
        v                                                     v
+-------+---------------------------------------+   +---------+-------------------------------------+
| Cloud & Infrastructure Modules (Terraform)    |   | Kubernetes Workloads (platform-prod)          |
|                                               |   |                                               |
| +-------------------------------------------+ |   | +-------------------------------------------+ |
| | Networking & Cluster Setup                | |   | | FastAPI Service (:8000)                   | |
| +-------------------------------------------+ |   | +---------------------+---------------------+ |
| | PostgreSQL Database & S3 Artifact Storage | |   |                       |                       |
| +-------------------------------------------+ |   |                       v                       |
| | Queue & IAM / Service Account Configs     | |   | +-------------------------------------------+ |
| +-------------------------------------------+ |   | | PgBouncer / PostgreSQL 16                 | |
|                                               |   | +---------------------+---------------------+ |
|                                               |   |                       |                       |
|                                               |   | +-------------------------------------------+ |
|                                               |   | | Django Service (:8001)                    | |
|                                               |   | +---------------------+---------------------+ |
|                                               |   |                       | (Enqueue Task)        |
|                                               |   |                       v                       |
|                                               |   | +-------------------------------------------+ |
|                                               |   | | Celery Queue (SQS / Redis / Memory)       | |
|                                               |   | +---------------------+---------------------+ |
|                                               |   |                       | (Consume Task)        |
|                                               |   |                       v                       |
|                                               |   | +-------------------------------------------+ |
|                                               |   | | Celery Worker (worker.tasks)              | |
|                                               |   | +---------------------+---------------------+ |
|                                               |   |                       | (Artifact Key / JSON) |
|                                               |   |                       v                       |
|                                               |   |              [S3 Artifacts]                   |
|                                               |   +-----------------------------------------------+
```

Services & Key Endpoints
Django Service (django_service)
Role: Manages relational models (ServiceAccount and WorkflowJob), Django admin/migrations, and workflow/account endpoints.

Key Endpoints:

GET /api/v1/workflows/healthz/ — Django service health check.

GET /api/v1/workflows/accounts/ — Lists service accounts.

FastAPI Service (fastapi_service)
Role: Async API layer for service readiness checks, single and batch job submission, and job status polling.

Key Endpoints:

GET /healthz — Service liveness check.

GET /readyz — Readiness and queue reachability check.

POST /api/v1/jobs — Submits a single workflow job for an active account_slug.

POST /api/v1/jobs/batch — Submits a batch of workflow jobs.

GET /api/v1/jobs/{job_id} — Retrieves job status, payload, task ID, artifact key, and timestamps.

GET /docs — Interactive OpenAPI documentation.

Celery Worker Service (worker_service)
Role: Runs worker.tasks.process_workflow_job via Celery app worker.celery_app:app, updates job status in workflow_jobs, and handles optional S3 artifact upload (jobs/<workflow_type>/<job_id>/result.json).

Local Setup Without Docker (Windows)
1. Environment & Virtual Environment
Create a .env file in the project root with your local PostgreSQL credentials and broker settings (for example, CELERY_BROKER_BACKEND=memory, REDIS_URL=memory://, and REDIS_RESULT_BACKEND=cache+memory://), then activate the virtual environment:

python -m venv .venv
.venv\Scripts\activate

2. PostgreSQL & Migrations
Create the platform_db database and role in PostgreSQL 16, then apply Django migrations:

psql -U postgres -h localhost -c "CREATE DATABASE platform_db;"
psql -U postgres -h localhost -c "CREATE USER platform_admin WITH SUPERUSER PASSWORD 'change_me_strong_password';"
cd django_service
python manage.py makemigrations workflows
python manage.py migrate
python manage.py migrate workflows

3. Run Django & FastAPI Services
Start Django on port 8001 in one terminal:

cd django_service
python manage.py runserver 127.0.0.1:8001

Start FastAPI on port 8000 in a second terminal:

cd fastapi_service
..\.venv\Scripts\activate
set CELERY_BROKER_BACKEND=memory
set REDIS_URL=memory://
set REDIS_RESULT_BACKEND=cache+memory://
set S3_ARTIFACTS_BUCKET=
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

4. Verify Endpoints & Job Flow
Check health and docs:

curl -s [http://127.0.0.1:8001/api/v1/workflows/healthz/](http://127.0.0.1:8001/api/v1/workflows/healthz/)
curl -s [http://127.0.0.1:8000/healthz](http://127.0.0.1:8000/healthz)
curl -s [http://127.0.0.1:8000/readyz](http://127.0.0.1:8000/readyz)

Create an active service account (demo-account), submit a job via POST /api/v1/jobs, run worker.tasks.process_workflow_job, and inspect GET /api/v1/jobs/{job_id} to confirm COMPLETED status.

Repository Structure

.
├── django_service/     # Django models, migrations, admin, and workflow endpoints
├── fastapi_service/    # FastAPI async API routes, schemas, and DB session layer
├── worker_service/     # Celery app configuration and background task definitions
├── k8s/                # Kubernetes manifests (if present in root)
├── terraform/          # Infrastructure-as-Code modules (if present in root)
└── .github/workflows/  # CI/CD pipelines

