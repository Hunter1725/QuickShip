import { Box, Typography } from "@mui/material";
import type { Order, SagaState } from "../api/types";

const lifecycle = [
  { key: "DRAFT", label: "Draft" },
  { key: "PENDING_PAYMENT", label: "Pending Payment" },
  { key: "PAYMENT_AUTHORIZED", label: "Payment Authorized" },
  { key: "INVENTORY_RESERVED", label: "Inventory Reserved" },
  { key: "SHIPMENT_CREATED", label: "Shipment Created" },
  { key: "CONFIRMED", label: "Confirmed" },
];

const failures = [
  { key: "PAYMENT_REJECTED", label: "Payment Rejected" },
  { key: "INVENTORY_FAILED", label: "Inventory Reservation Failed" },
  { key: "SHIPMENT_FAILED", label: "Shipment Creation Failed" },
  { key: "INVENTORY_RELEASED", label: "Inventory Released" },
  { key: "PAYMENT_REFUNDED", label: "Payment Refunded" },
];

function fallbackMilestones(order: Order): string[] {
  const throughStatus: Record<Order["status"], string[]> = {
    DRAFT: ["DRAFT"],
    PENDING_PAYMENT: ["DRAFT", "PENDING_PAYMENT"],
    PAYMENT_AUTHORIZED: ["DRAFT", "PENDING_PAYMENT", "PAYMENT_AUTHORIZED"],
    INVENTORY_RESERVED: [
      "DRAFT",
      "PENDING_PAYMENT",
      "PAYMENT_AUTHORIZED",
      "INVENTORY_RESERVED",
    ],
    CONFIRMED: lifecycle.map((step) => step.key),
    CANCELLED: ["DRAFT", "CANCELLED"],
  };
  return throughStatus[order.status];
}

export function OrderTimeline({ order, saga }: { order: Order; saga: SagaState | null }) {
  const milestones = new Set(saga?.state.milestones || fallbackMilestones(order));
  const active = order.status === "PENDING_PAYMENT"
    ? "PENDING_PAYMENT"
    : order.status === "PAYMENT_AUTHORIZED"
      ? "INVENTORY_RESERVED"
      : order.status === "INVENTORY_RESERVED"
        ? "SHIPMENT_CREATED"
        : order.status === "DRAFT"
          ? "DRAFT"
          : undefined;
  const visibleFailures = failures.filter((step) => milestones.has(step.key));

  return (
    <Box component="section" aria-labelledby="timeline-heading" className="timeline-section">
      <Box className="section-heading">
        <Box>
          <Typography component="p" className="eyebrow">FULFILLMENT</Typography>
          <Typography component="h2" variant="h2" id="timeline-heading">Order timeline</Typography>
        </Box>
        <Typography variant="body2" color="text.secondary">Live status updates</Typography>
      </Box>
      <Box component="ol" aria-label="Order processing timeline" className="timeline-list">
        {lifecycle.map((step) => {
          const completed = milestones.has(step.key);
          const current = active === step.key && !completed;
          return (
            <Box
              component="li"
              key={step.key}
              className={`timeline-step${completed ? " completed" : ""}${current ? " current" : ""}`}
              aria-current={current ? "step" : undefined}
            >
              <span className="timeline-marker" aria-hidden="true">{completed ? "✓" : ""}</span>
              <Box>
                <Typography component="span" className="timeline-label">{step.label}</Typography>
                {current && <Typography component="span" className="timeline-state">In progress</Typography>}
              </Box>
            </Box>
          );
        })}
        {visibleFailures.map((step) => (
          <Box component="li" key={step.key} className="timeline-step failed">
            <span className="timeline-marker" aria-hidden="true">!</span>
            <Typography component="span" className="timeline-label">{step.label}</Typography>
          </Box>
        ))}
        {order.status === "CANCELLED" && (
          <Box component="li" className="timeline-step cancelled" aria-current="step">
            <span className="timeline-marker" aria-hidden="true">×</span>
            <Typography component="span" className="timeline-label">Cancelled</Typography>
          </Box>
        )}
      </Box>
    </Box>
  );
}
