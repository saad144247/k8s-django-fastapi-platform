import json
from django.db import connection
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from workflows.models import ServiceAccount, WorkflowJob
from workflows.tasks import dispatch_workflow_job


@require_GET
def healthz(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok", "service": "django-core-service"})


@require_GET
def readyz(request: HttpRequest) -> JsonResponse:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1;")
            row = cursor.fetchone()
        if not row or row[0] != 1:
            return JsonResponse({"status": "not_ready", "reason": "db_check_failed"}, status=503)
    except Exception as exc:
        return JsonResponse({"status": "not_ready", "reason": str(exc)}, status=503)
    return JsonResponse({"status": "ready", "service": "django-core-service"})


@require_GET
def list_accounts(request: HttpRequest) -> JsonResponse:
    accounts = [
        {
            "id": str(acc.id),
            "name": acc.name,
            "slug": acc.slug,
            "is_active": acc.is_active,
            "created_at": acc.created_at.isoformat(),
        }
        for acc in ServiceAccount.objects.all()
    ]
    return JsonResponse({"accounts": accounts})


@csrf_exempt
@require_POST
def create_account(request: HttpRequest) -> JsonResponse:
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body"}, status=400)

    name = (data.get("name") or "").strip()
    slug = (data.get("slug") or "").strip()
    if not name or not slug:
        return JsonResponse({"error": "Both 'name' and 'slug' are required"}, status=400)

    if ServiceAccount.objects.filter(slug=slug).exists():
        return JsonResponse({"error": "Account with this slug already exists"}, status=409)

    account = ServiceAccount.objects.create(
        name=name,
        slug=slug,
        is_active=bool(data.get("is_active", True)),
    )
    return JsonResponse(
        {
            "id": str(account.id),
            "name": account.name,
            "slug": account.slug,
            "is_active": account.is_active,
            "created_at": account.created_at.isoformat(),
        },
        status=201,
    )


@csrf_exempt
@require_POST
def trigger_workflow_job(request: HttpRequest) -> JsonResponse:
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body"}, status=400)

    account_slug = (data.get("account_slug") or "").strip()
    workflow_type = (data.get("workflow_type") or "").strip()
    payload = data.get("payload")

    if not account_slug or not workflow_type:
        return JsonResponse(
            {"error": "'account_slug' and 'workflow_type' are required"},
            status=400,
        )
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        return JsonResponse({"error": "'payload' must be a JSON object"}, status=400)

    account = get_object_or_404(ServiceAccount, slug=account_slug, is_active=True)

    job = WorkflowJob.objects.create(
        account=account,
        workflow_type=workflow_type,
        payload=payload,
        status=WorkflowJob.Status.QUEUED,
    )

    async_result = dispatch_workflow_job.apply_async(
        args=[str(job.id), workflow_type, payload],
        queue="platform_queue",
    )
    job.celery_task_id = async_result.id or ""
    job.save(update_fields=["celery_task_id", "updated_at"])

    return JsonResponse(
        {
            "job_id": str(job.id),
            "account_slug": account.slug,
            "workflow_type": job.workflow_type,
            "status": job.status,
            "celery_task_id": job.celery_task_id,
            "created_at": job.created_at.isoformat(),
        },
        status=202,
    )


@require_GET
def get_workflow_job(request: HttpRequest, job_id: str) -> JsonResponse:
    job = get_object_or_404(WorkflowJob, id=job_id)
    return JsonResponse(
        {
            "job_id": str(job.id),
            "account_slug": job.account.slug,
            "workflow_type": job.workflow_type,
            "status": job.status,
            "payload": job.payload,
            "celery_task_id": job.celery_task_id,
            "artifact_s3_key": job.artifact_s3_key,
            "error_message": job.error_message,
            "created_at": job.created_at.isoformat(),
            "updated_at": job.updated_at.isoformat(),
        }
    )