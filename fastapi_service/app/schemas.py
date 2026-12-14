from datetime import datetime
from typing import Any
from uuid import UUID
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str


class JobSubmitRequest(BaseModel):
    account_slug: str = Field(..., min_length=1, max_length=120)
    workflow_type: str = Field(..., min_length=1, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(default=5, ge=1, le=10)


class JobSubmitResponse(BaseModel):
    job_id: UUID
    account_slug: str
    workflow_type: str
    status: str
    celery_task_id: str
    broker_backend: str
    created_at: datetime


class JobStatusResponse(BaseModel):
    job_id: UUID
    account_slug: str
    workflow_type: str
    status: str
    payload: dict[str, Any]
    celery_task_id: str
    artifact_s3_key: str
    error_message: str
    created_at: datetime
    updated_at: datetime


class BatchJobSubmitRequest(BaseModel):
    jobs: list[JobSubmitRequest] = Field(..., min_length=1, max_length=100)


class BatchJobSubmitResponse(BaseModel):
    accepted_count: int
    jobs: list[JobSubmitResponse]