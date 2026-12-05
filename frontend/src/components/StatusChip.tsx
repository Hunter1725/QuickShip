import { Chip } from "@mui/material";
import type { OrderStatus, PaymentStatus } from "../api/types";

type Status = OrderStatus | PaymentStatus | string;

const statusColors: Record<string, "default" | "primary" | "success" | "warning" | "error"> = {
  DRAFT: "default",
  PENDING_PAYMENT: "warning",
  PENDING: "warning",
  PAYMENT_AUTHORIZED: "primary",
  AUTHORIZED: "primary",
  INVENTORY_RESERVED: "primary",
  CONFIRMED: "success",
  REFUNDED: "warning",
  REJECTED: "error",
  CANCELLED: "error",
};

export function statusLabel(status: string): string {
  return status.replaceAll("_", " ").toLowerCase().replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function StatusChip({ status }: { status: Status }) {
  return (
    <Chip
      aria-label={`Status: ${statusLabel(status)}`}
      className={`status-chip status-${status.toLowerCase()}`}
      color={statusColors[status] || "default"}
      label={statusLabel(status)}
      size="small"
      variant={status === "DRAFT" ? "outlined" : "filled"}
    />
  );
}
