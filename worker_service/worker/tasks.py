import json
import logging
from datetime import datetime, timezone

import boto3
import psycopg
from botocore.exceptions import BotoCoreError, ClientError

from worker.celery_app import app
from worker.config import get_worker_settings

logger = logging.getLogger(__name__)
settings = get_worker_settings()


def _update_job_status(
    job_id: str,
    status: str,
    artifact_s3_key: str | None = None,
    error_message: str | None = None,
) -> None:
    with psycopg.connect(settings.psycopg_dsn, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE workflow_jobs
                SET status = %s,
                    artifact_s3_key = COALESCE(%s, artifact_s3_key),
                    error_message = COALESCE(%s, error_message),
                    updated_at = NOW()
                WHERE id = %s::uuid;
                """,
                (status, artifact_s3_key, error_message, job_id),
            )
        conn.commit()


def _upload_artifact_to_s3(job_id: str, workflow_type: str, result_doc: dict) -> str:
    s3_key = f"jobs/{workflow_type}/{job_id}/result.json"
    if not settings.s3_artifacts_bucket:
        return s3_key

    try:
        s3_client = boto3.client("s3", region_name=settings.aws_region)
        s3_client.put_object(
            Bucket=settings.s3_artifacts_bucket,
            Key=s3_key,
            Body=json.dumps(result_doc, indent=2).encode("utf-8"),
            ContentType="application/json",
        )
    except (BotoCoreError, ClientError) as exc:
        logger.warning("S3 upload skipped/failed in local or non-AWS environment: %s", exc)

    return s3_key


@app.task(
    name="worker.tasks.process_workflow_job",
    bind=True,
    autoretry_for=(psycopg.OperationalError, ConnectionError),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def process_workflow_job(self, job_id: str, workflow_type: str, payload: dict) -> dict:
    logger.info("Starting workflow job %s (type=%s)", job_id, workflow_type)
    _update_job_status(job_id=job_id, status="RUNNING")

    try:
        processed_items = payload.get("items", []) if isinstance(payload, dict) else []
        item_count = len(processed_items) if isinstance(processed_items, list) else 0

        result_document = {
            "job_id": job_id,
            "workflow_type": workflow_type,
            "processed_at": datetime.now(timezone.utc).isoformat(),
            "input_keys": sorted(list(payload.keys())) if isinstance(payload, dict) else [],
            "item_count": item_count,
            "status": "COMPLETED",
        }

        s3_key = _upload_artifact_to_s3(job_id, workflow_type, result_document)
        _update_job_status(job_id=job_id, status="COMPLETED", artifact_s3_key=s3_key)

        logger.info("Completed workflow job %s with artifact %s", job_id, s3_key)
        return result_document
    except Exception as exc:
        logger.exception("Workflow job %s failed: %s", job_id, exc)
        _update_job_status(job_id=job_id, status="FAILED", error_message=str(exc))
        raise