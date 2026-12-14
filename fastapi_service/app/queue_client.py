import boto3
from celery import Celery
from app.config import get_settings

settings = get_settings()

celery_client = Celery("fastapi_producer")

if settings.celery_broker_backend.lower() == "sqs" and settings.sqs_queue_url:
    celery_client.conf.update(
        broker_url="sqs://",
        broker_transport_options={
            "region": settings.aws_region,
            "predefined_queues": {
                "platform_queue": {
                    "url": settings.sqs_queue_url,
                }
            },
            "visibility_timeout": 180,
            "polling_interval": 1,
            "wait_time_seconds": 10,
        },
    )
else:
    celery_client.conf.update(broker_url=settings.redis_url)

celery_client.conf.update(
    result_backend=settings.redis_result_backend,
    task_default_queue="platform_queue",
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
)


def enqueue_workflow_task(job_id: str, workflow_type: str, payload: dict, priority: int = 5) -> str:
    # Celery priority maps 0 (highest) to 9 (lowest) on Redis/AMQP; invert 1..10 input
    celery_priority = max(0, min(9, 10 - priority))
    result = celery_client.send_task(
        "worker.tasks.process_workflow_job",
        args=[job_id, workflow_type, payload],
        queue="platform_queue",
        priority=celery_priority,
    )
    return str(result.id)


def check_queue_connectivity() -> dict[str, bool | str]:
    backend = settings.celery_broker_backend.lower()
    if backend == "sqs" and settings.sqs_queue_url:
        try:
            sqs = boto3.client("sqs", region_name=settings.aws_region)
            sqs.get_queue_attributes(
                QueueUrl=settings.sqs_queue_url,
                AttributeNames=["ApproximateNumberOfMessages"],
            )
            return {"reachable": True, "backend": "sqs"}
        except Exception as exc:
            return {"reachable": False, "backend": "sqs", "error": str(exc)}
    else:
        try:
            import redis.asyncio as aioredis

            return {"reachable": True, "backend": "redis"}
        except Exception as exc:
            return {"reachable": False, "backend": "redis", "error": str(exc)}