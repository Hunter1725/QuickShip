"""Transport input validation and explicit Ordering API response serializers."""

from quickship_security.logging import contains_payment_card_data
from rest_framework import serializers

from quickship.ordering.application.dto.order_read_dto import OrderReadDTO


class AddressInputSerializer(serializers.Serializer):
    recipient_name = serializers.CharField(max_length=200)
    line1 = serializers.CharField(max_length=250)
    line2 = serializers.CharField(max_length=250, required=False, allow_blank=True, default="")
    city = serializers.CharField(max_length=120)
    region = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    postal_code = serializers.CharField(max_length=32)
    country_code = serializers.RegexField(r"^[A-Za-z]{2}$")


class CreateOrderRequestSerializer(serializers.Serializer):
    customer_id = serializers.UUIDField()
    currency = serializers.RegexField(r"^[A-Za-z]{3}$")
    shipping_address = AddressInputSerializer()


class AddOrderItemRequestSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)


class CancelOrderRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(trim_whitespace=True, min_length=1, max_length=500)

    def validate_reason(self, value: str) -> str:
        if contains_payment_card_data(value):
            raise serializers.ValidationError("Do not include card numbers or security codes.")
        return value


class AddressResponseSerializer(serializers.Serializer):
    recipient_name = serializers.CharField()
    line1 = serializers.CharField()
    line2 = serializers.CharField()
    city = serializers.CharField()
    region = serializers.CharField()
    postal_code = serializers.CharField()
    country_code = serializers.CharField()


class MoneyResponseSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=38, decimal_places=12, coerce_to_string=True)
    currency = serializers.CharField()


class OrderItemResponseSerializer(serializers.Serializer):
    item_id = serializers.UUIDField()
    product_id = serializers.UUIDField()
    product_name = serializers.CharField()
    unit_price = MoneyResponseSerializer()
    quantity = serializers.IntegerField()
    subtotal = MoneyResponseSerializer()


class OrderResponseSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    order_number = serializers.CharField()
    customer_id = serializers.UUIDField()
    shipping_address = AddressResponseSerializer()
    currency = serializers.CharField()
    status = serializers.CharField()
    items = OrderItemResponseSerializer(many=True)
    subtotal = MoneyResponseSerializer()

    def to_representation(self, instance: OrderReadDTO) -> dict[str, object]:
        return super().to_representation(instance)


class CreateOrderResponseSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    status = serializers.CharField()


class OrderListQuerySerializer(serializers.Serializer):
    limit = serializers.IntegerField(required=False, min_value=1, max_value=100, default=50)


class OrderListResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    orders = OrderResponseSerializer(many=True)


class ProblemDetailsSerializer(serializers.Serializer):
    type = serializers.CharField()
    title = serializers.CharField()
    status = serializers.IntegerField()
    detail = serializers.CharField()
    instance = serializers.CharField()
    correlation_id = serializers.CharField()
    errors = serializers.JSONField(required=False)  # type: ignore[assignment]
