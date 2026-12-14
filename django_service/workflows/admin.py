from django.contrib import admin
from workflows.models import ServiceAccount, WorkflowJob


@admin.register(ServiceAccount)
class ServiceAccountAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active", "created_at", "updated_at")
    list_filter = ("is_active", "created_at")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(WorkflowJob)
class WorkflowJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "account",
        "workflow_type",
        "status",
        "celery_task_id",
        "created_at",
    )
    list_filter = ("status", "workflow_type", "created_at")
    search_fields = ("id", "workflow_type", "celery_task_id", "account__name")
    readonly_fields = ("id", "created_at", "updated_at")