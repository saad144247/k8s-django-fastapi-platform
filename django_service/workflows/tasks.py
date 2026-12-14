from celery import Celery
from django.conf import settings

celery_app = Celery("core_platform")
celery_app.config_from_object("django.conf:settings", namespace="CELERY")
celery_app.autodiscover_tasks(["workflows"])


@celery_app.task(
    name="worker.tasks.process_workflow_job",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def dispatch_workflow_job(self, job_id: str, workflow_type: str, payload: dict) -> dict:
    return {
        "job_id": job_id,
        "workflow_type": workflow_type,
        "payload": payload,
        "dispatched_by": "django_service",
    }