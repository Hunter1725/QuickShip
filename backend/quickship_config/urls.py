"""Root URL routes for the backend foundation."""

from django.contrib import admin
from django.urls import include, path

from quickship.ordering.presentation.rest.metrics import metrics
from quickship.ordering.presentation.rest.workflow_views import WorkflowOrderTransitionView
from shared.web.health import live, ready

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/live", live, name="health-live"),
    path("health/ready", ready, name="health-ready"),
    path("metrics", metrics, name="prometheus-metrics"),
    path(
        "internal/workflow/orders/<uuid:order_id>/<str:action>",
        WorkflowOrderTransitionView.as_view(),
        name="ordering-workflow-transition",
    ),
    path("api/v1/", include("quickship.ordering.presentation.rest.urls")),
]
