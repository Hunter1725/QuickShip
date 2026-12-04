"""Names and routing for the local EventBridge/SQS/SNS-compatible adapter."""

EVENT_BUS = "quickship-event-bus"
NOTIFICATION_TOPIC = "quickship-notifications"
QUEUES = {
    "payment-order-submitted": "payment-dlq",
    "inventory-command": "inventory-dlq",
    "shipping-command": "shipping-dlq",
    "workflow-saga": "workflow-saga-dlq",
    "notification-dispatch": "notification-dlq",
    "email-notifications": "email-notifications-dlq",
    "audit-notifications": "audit-notifications-dlq",
}
DLQ_SOURCES = {dlq: source for source, dlq in QUEUES.items()}

ROUTES: dict[str, tuple[str, ...]] = {
    "OrderSubmitted": ("payment-order-submitted", "workflow-saga"),
    "PaymentAuthorized": ("workflow-saga",),
    "PaymentRejected": ("workflow-saga",),
    "PaymentRefunded": ("workflow-saga",),
    "InventoryReservationRequested": ("inventory-command",),
    "InventoryReserved": ("workflow-saga",),
    "InventoryReservationFailed": ("workflow-saga",),
    "ReleaseInventoryRequested": ("inventory-command",),
    "InventoryReleased": ("workflow-saga",),
    "ShipmentCreationRequested": ("shipping-command",),
    "ShipmentCreated": ("workflow-saga",),
    "ShipmentCreationFailed": ("workflow-saga",),
    "RefundPayment": ("payment-order-submitted",),
    "OrderConfirmed": ("workflow-saga", "notification-dispatch"),
    "OrderCancelled": ("workflow-saga",),
    "EmailNotification": ("email-notifications",),
    "AuditNotification": ("audit-notifications",),
}

RESOURCE_DESCRIPTION = {
    "event_bus": EVENT_BUS,
    "queues": [*QUEUES, *DLQ_SOURCES],
    "sns_topic": NOTIFICATION_TOPIC,
    "topic_subscriptions": ["email-notifications", "audit-notifications"],
}
