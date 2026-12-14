from contextlib import asynccontextmanager
from uuid import UUID

import redis.asyncio as aioredis
from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import Base, engine, get_db_session
from app.models import ServiceAccount, WorkflowJob
from app.queue_client import check_queue_connectivity, enqueue_workflow_task
from app.schemas import (
    BatchJobSubmitRequest,
    BatchJobSubmitResponse,
    HealthResponse,
    JobStatusResponse,
    JobSubmitRequest,
    JobSubmitResponse,
)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(
    title="FastAPI High-Throughput Async Workflow API",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/healthz", response_model=HealthResponse, tags=["Health"])
async def healthz() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="fastapi-async-service",
        environment=settings.environment,
    )


@app.get("/readyz", tags=["Health"])
async def readyz(db: AsyncSession = Depends(get_db_session)) -> dict:
    try:
        result = await db.execute(text("SELECT 1"))
        if result.scalar() != 1:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database readiness check failed",
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database unreachable: {exc}",
        )

    if settings.celery_broker_backend.lower() == "redis":
        try:
            client = aioredis.from_url(settings.redis_url, socket_connect_timeout=3)
            pong = await client.ping()
            await client.aclose()
            if not pong:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Redis ping failed",
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Redis unreachable: {exc}",
            )

    queue_status = check_queue_connectivity()
    if not queue_status.get("reachable"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Queue backend unavailable: {queue_status}",
        )

    return {
        "status": "ready",
        "service": "fastapi-async-service",
        "queue": queue_status,
    }


@app.post(
    "/api/v1/jobs",
    response_model=JobSubmitResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Jobs"],
)
async def submit_job(
    request: JobSubmitRequest,
    db: AsyncSession = Depends(get_db_session),
) -> JobSubmitResponse:
    stmt = select(ServiceAccount).where(
        ServiceAccount.slug == request.account_slug,
        ServiceAccount.is_active.is_(True),
    )
    account = (await db.execute(stmt)).scalar_one_or_none()
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Active service account '{request.account_slug}' not found",
        )

    job = WorkflowJob(
        account_id=account.id,
        workflow_type=request.workflow_type,
        payload=request.payload,
        status="QUEUED",
    )
    db.add(job)
    await db.flush()

    task_id = enqueue_workflow_task(
        job_id=str(job.id),
        workflow_type=job.workflow_type,
        payload=job.payload,
        priority=request.priority,
    )
    job.celery_task_id = task_id
    await db.commit()
    await db.refresh(job)

    return JobSubmitResponse(
        job_id=job.id,
        account_slug=account.slug,
        workflow_type=job.workflow_type,
        status=job.status,
        celery_task_id=job.celery_task_id,
        broker_backend=settings.celery_broker_backend.lower(),
        created_at=job.created_at,
    )


@app.post(
    "/api/v1/jobs/batch",
    response_model=BatchJobSubmitResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Jobs"],
)
async def submit_jobs_batch(
    request: BatchJobSubmitRequest,
    db: AsyncSession = Depends(get_db_session),
) -> BatchJobSubmitResponse:
    created_responses: list[JobSubmitResponse] = []

    for item in request.jobs:
        stmt = select(ServiceAccount).where(
            ServiceAccount.slug == item.account_slug,
            ServiceAccount.is_active.is_(True),
        )
        account = (await db.execute(stmt)).scalar_one_or_none()
        if account is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Active service account '{item.account_slug}' not found",
            )

        job = WorkflowJob(
            account_id=account.id,
            workflow_type=item.workflow_type,
            payload=item.payload,
            status="QUEUED",
        )
        db.add(job)
        await db.flush()

        task_id = enqueue_workflow_task(
            job_id=str(job.id),
            workflow_type=job.workflow_type,
            payload=job.payload,
            priority=item.priority,
        )
        job.celery_task_id = task_id
        await db.commit()
        await db.refresh(job)

        created_responses.append(
            JobSubmitResponse(
                job_id=job.id,
                account_slug=account.slug,
                workflow_type=job.workflow_type,
                status=job.status,
                celery_task_id=job.celery_task_id,
                broker_backend=settings.celery_broker_backend.lower(),
                created_at=job.created_at,
            )
        )

    return BatchJobSubmitResponse(
        accepted_count=len(created_responses),
        jobs=created_responses,
    )


@app.get(
    "/api/v1/jobs/{job_id}",
    response_model=JobStatusResponse,
    tags=["Jobs"],
)
async def get_job_status(
    job_id: UUID,
    db: AsyncSession = Depends(get_db_session),
) -> JobStatusResponse:
    stmt = (
        select(WorkflowJob, ServiceAccount.slug)
        .join(ServiceAccount, WorkflowJob.account_id == ServiceAccount.id)
        .where(WorkflowJob.id == job_id)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow job not found")

    job, account_slug = row
    return JobStatusResponse(
        job_id=job.id,
        account_slug=account_slug,
        workflow_type=job.workflow_type,
        status=job.status,
        payload=job.payload,
        celery_task_id=job.celery_task_id,
        artifact_s3_key=job.artifact_s3_key,
        error_message=job.error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )