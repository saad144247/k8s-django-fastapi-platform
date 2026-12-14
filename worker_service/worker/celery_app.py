from celery import Celery
from kombu import Queue
from worker.config import get_worker_settings

settings = get_worker_settings()

app = Celery("platform_worker")

if settings.celery_broker_backend.lower() == "sqs" and settings.sqs_queue_url:
    app.conf.update(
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
        task_default_queue="platform_queue",
        task_queues=[
            Queue("platform_queue", routing_key="platform_queue"),
        ],
    )
else:
    app.conf.update(
        broker_url=settings.redis_url,
        task_default_queue="platform_queue",
        task_queues=[
            Queue("platform_queue", routing_key="platform_queue"),
        ],
    )

app.conf.update(
    result_backend=settings.redis_result_backend,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    timezone="UTC",
    enable_utc=True,
)

app.autodiscover_tasks(["worker"])