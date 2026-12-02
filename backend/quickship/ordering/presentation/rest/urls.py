"""Versioned route table for the Ordering REST API and schema UI."""

from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from .errors import api_not_found
from .views import (
    CancelOrderView,
    OrderCollectionView,
    OrderDetailView,
    OrderItemDetailView,
    OrderItemsView,
    SubmitOrderView,
)

urlpatterns = [
    path("orders", OrderCollectionView.as_view(), name="ordering-order-collection"),
    path("orders/<uuid:order_id>", OrderDetailView.as_view(), name="ordering-order-detail"),
    path("orders/<uuid:order_id>/items", OrderItemsView.as_view(), name="ordering-order-items"),
    path(
        "orders/<uuid:order_id>/items/<uuid:item_id>",
        OrderItemDetailView.as_view(),
        name="ordering-order-item-detail",
    ),
    path("orders/<uuid:order_id>/submit", SubmitOrderView.as_view(), name="ordering-order-submit"),
    path("orders/<uuid:order_id>/cancel", CancelOrderView.as_view(), name="ordering-order-cancel"),
    path("schema", SpectacularAPIView.as_view(), name="ordering-schema"),
    path(
        "docs",
        SpectacularSwaggerView.as_view(url_name="ordering-schema"),
        name="ordering-swagger-ui",
    ),
    path("", api_not_found),
    path("<path:unmatched>", api_not_found),
]
