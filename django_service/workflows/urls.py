from django.urls import path
from workflows import views

urlpatterns = [
    path("healthz/", views.healthz, name="django-healthz"),
    path("readyz/", views.readyz, name="django-readyz"),
    path("accounts/", views.list_accounts, name="django-list-accounts"),
    path("accounts/create/", views.create_account, name="django-create-account"),
    path("jobs/trigger/", views.trigger_workflow_job, name="django-trigger-job"),
    path("jobs/<uuid:job_id>/", views.get_workflow_job, name="django-get-job"),
]