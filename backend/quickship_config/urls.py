"""Root URL routes for the backend foundation."""

from django.contrib import admin
from django.urls import include, path

from shared.web.health import live, ready

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/live", live, name="health-live"),
    path("health/ready", ready, name="health-ready"),
    path("api/v1/", include("quickship.ordering.presentation.rest.urls")),
]
