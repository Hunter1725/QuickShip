"""REST endpoints that delegate state changes and queries to application handlers."""

from uuid import UUID

from django.urls import reverse
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from quickship.ordering.application.commands.add_order_item import AddOrderItemCommand
from quickship.ordering.application.commands.cancel_order import CancelOrderCommand
from quickship.ordering.application.commands.create_order import CreateOrderCommand
from quickship.ordering.application.commands.remove_order_item import RemoveOrderItemCommand
from quickship.ordering.application.commands.submit_order import SubmitOrderCommand
from quickship.ordering.application.dto.address_input import AddressInput
from quickship.ordering.application.dto.order_read_dto import OrderReadDTO
from quickship.ordering.application.handlers.add_order_item import AddOrderItemHandler
from quickship.ordering.application.handlers.cancel_order import CancelOrderHandler
from quickship.ordering.application.handlers.create_order import CreateOrderHandler
from quickship.ordering.application.handlers.get_order import GetOrderHandler
from quickship.ordering.application.handlers.list_orders import ListOrdersHandler
from quickship.ordering.application.handlers.remove_order_item import RemoveOrderItemHandler
from quickship.ordering.application.handlers.submit_order import SubmitOrderHandler
from quickship.ordering.application.queries.get_order import GetOrderQuery
from quickship.ordering.application.queries.list_orders import ListOrdersQuery
from quickship.ordering.infrastructure.adapters.order_read_cache import DjangoOrderReadCache
from quickship.ordering.infrastructure.adapters.order_read_repository import (
    DjangoOrderReadRepository,
)
from quickship.ordering.infrastructure.adapters.security_audit_recorder import (
    DjangoSecurityAuditRecorder,
)
from quickship.ordering.infrastructure.adapters.unit_of_work import PostgresUnitOfWork
from shared.web.oidc_authentication import HasRequiredScope

from .catalog import DevelopmentCatalogReader
from .serializers import (
    AddOrderItemRequestSerializer,
    CancelOrderRequestSerializer,
    CreateOrderRequestSerializer,
    CreateOrderResponseSerializer,
    OrderListQuerySerializer,
    OrderListResponseSerializer,
    OrderResponseSerializer,
    ProblemDetailsSerializer,
)

_ERROR_RESPONSES = {
    400: ProblemDetailsSerializer,
    401: ProblemDetailsSerializer,
    403: ProblemDetailsSerializer,
    404: ProblemDetailsSerializer,
    409: ProblemDetailsSerializer,
    500: ProblemDetailsSerializer,
}


def _read_order(order_id: UUID, *, use_cache: bool = True) -> OrderReadDTO:
    return GetOrderHandler(
        DjangoOrderReadRepository(),
        DjangoOrderReadCache() if use_cache else None,
    ).handle(GetOrderQuery(order_id))


def _order_location(request: Request, order_id: UUID) -> str:
    path = reverse("ordering-order-detail", kwargs={"order_id": order_id})
    return request.build_absolute_uri(path)


def _record_actor_audit(
    request: Request,
    *,
    action: str,
    order_id: UUID,
    reason: str = "",
) -> None:
    actor_id = getattr(request.user, "actor_id", "")
    if not actor_id:
        raise RuntimeError("Authenticated actor is missing from the request")
    DjangoSecurityAuditRecorder().record(
        actor_id=actor_id,
        action=action,
        resource_id=order_id,
        correlation_id=str(getattr(request, "correlation_id", "")),
        reason=reason,
    )


class ScopedAPIView(APIView):
    """Require a signed principal and the method-specific OAuth scope."""

    permission_classes = [IsAuthenticated, HasRequiredScope]

    def get_required_scope(self, request: Request) -> str:
        return getattr(self, "required_scope", "")


class OrderCollectionView(ScopedAPIView):
    """Create a draft order from customer and address snapshots."""

    def get_required_scope(self, request: Request) -> str:
        return "orders:read" if request.method == "GET" else "orders:write"

    @extend_schema(
        parameters=[OrderListQuerySerializer],
        responses={200: OrderListResponseSerializer, **_ERROR_RESPONSES},
        tags=["orders"],
    )
    def get(self, request: Request) -> Response:
        """Return a bounded list of recent orders for the operations screen."""
        serializer = OrderListQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        orders = ListOrdersHandler(DjangoOrderReadRepository()).handle(
            ListOrdersQuery(limit=serializer.validated_data["limit"])
        )
        serialized = OrderResponseSerializer(orders, many=True).data
        return Response({"count": len(serialized), "orders": serialized})

    @extend_schema(
        request=CreateOrderRequestSerializer,
        responses={201: CreateOrderResponseSerializer, **_ERROR_RESPONSES},
        tags=["orders"],
    )
    def post(self, request: Request) -> Response:
        serializer = CreateOrderRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        address = AddressInput(**data["shipping_address"])
        order_id = CreateOrderHandler(PostgresUnitOfWork()).handle(
            CreateOrderCommand(
                customer_id=data["customer_id"],
                shipping_address=address,
                currency=data["currency"],
            )
        )
        _record_actor_audit(request, action="orders.create", order_id=order_id)
        location = _order_location(request, order_id)
        return Response(
            {"order_id": order_id, "status": "DRAFT"},
            status=201,
            headers={"Location": location},
        )


class OrderItemsView(ScopedAPIView):
    """Add a product from the configured Catalog snapshot reader."""

    required_scope = "orders:write"

    @extend_schema(
        request=AddOrderItemRequestSerializer,
        responses={200: OrderResponseSerializer, **_ERROR_RESPONSES},
        tags=["orders"],
    )
    def post(self, request: Request, order_id: UUID) -> Response:
        serializer = AddOrderItemRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        AddOrderItemHandler(
            PostgresUnitOfWork(),
            DevelopmentCatalogReader.from_settings(),
        ).handle(
            AddOrderItemCommand(
                order_id=order_id,
                product_id=data["product_id"],
                quantity=data["quantity"],
            )
        )
        _record_actor_audit(request, action="orders.add_item", order_id=order_id)
        return Response(
            OrderResponseSerializer(_read_order(order_id, use_cache=False)).data,
            status=200,
        )


class OrderItemDetailView(ScopedAPIView):
    """Remove an order line selected by its stable item UUID."""

    required_scope = "orders:write"

    @extend_schema(
        responses={200: OrderResponseSerializer, **_ERROR_RESPONSES},
        tags=["orders"],
    )
    def delete(self, request: Request, order_id: UUID, item_id: UUID) -> Response:
        order = _read_order(order_id)
        item = next((entry for entry in order.items if entry.item_id == item_id), None)
        if item is None:
            raise NotFound("The order item was not found.")
        RemoveOrderItemHandler(PostgresUnitOfWork()).handle(
            RemoveOrderItemCommand(order_id=order_id, product_id=item.product_id)
        )
        _record_actor_audit(request, action="orders.remove_item", order_id=order_id)
        return Response(
            OrderResponseSerializer(_read_order(order_id, use_cache=False)).data,
            status=200,
        )


class SubmitOrderView(ScopedAPIView):
    """Submit an order and return 202 with the resource Location."""

    required_scope = "orders:write"

    @extend_schema(
        request=None,
        responses={202: OrderResponseSerializer, **_ERROR_RESPONSES},
        tags=["orders"],
    )
    def post(self, request: Request, order_id: UUID) -> Response:
        SubmitOrderHandler(PostgresUnitOfWork()).handle(SubmitOrderCommand(order_id))
        _record_actor_audit(request, action="orders.submit", order_id=order_id)
        return Response(
            OrderResponseSerializer(_read_order(order_id, use_cache=False)).data,
            status=202,
            headers={"Location": _order_location(request, order_id)},
        )


class CancelOrderView(ScopedAPIView):
    """Cancel an order with a domain-validated reason."""

    required_scope = "orders:write"

    @extend_schema(
        request=CancelOrderRequestSerializer,
        responses={202: OrderResponseSerializer, **_ERROR_RESPONSES},
        tags=["orders"],
    )
    def post(self, request: Request, order_id: UUID) -> Response:
        serializer = CancelOrderRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        CancelOrderHandler(PostgresUnitOfWork()).handle(
            CancelOrderCommand(order_id, serializer.validated_data["reason"])
        )
        _record_actor_audit(
            request,
            action="orders.cancel",
            order_id=order_id,
            reason=serializer.validated_data["reason"],
        )
        return Response(
            OrderResponseSerializer(_read_order(order_id, use_cache=False)).data,
            status=202,
            headers={"Location": _order_location(request, order_id)},
        )


class OrderDetailView(ScopedAPIView):
    """Return an explicit read DTO without exposing persistence records."""

    required_scope = "orders:read"

    @extend_schema(
        responses={200: OrderResponseSerializer, **_ERROR_RESPONSES},
        tags=["orders"],
    )
    def get(self, request: Request, order_id: UUID) -> Response:
        return Response(OrderResponseSerializer(_read_order(order_id)).data)
