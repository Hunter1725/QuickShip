import { useQuery } from "@tanstack/react-query";
import { orderingApi, paymentApi, workflowApi } from "./client";
import type { OrderStatus } from "./types";

const processingStatuses = new Set<OrderStatus>([
  "PENDING_PAYMENT",
  "PAYMENT_AUTHORIZED",
  "INVENTORY_RESERVED",
]);

export function isOrderProcessing(status: OrderStatus | undefined): boolean {
  return status !== undefined && processingStatuses.has(status);
}

export function orderRefetchInterval(status: OrderStatus | undefined): number | false {
  return isOrderProcessing(status) ? 1_500 : false;
}

export function useOrders() {
  return useQuery({
    queryKey: ["orders"],
    queryFn: () => orderingApi.listOrders(),
    staleTime: 5_000,
  });
}

export function useOrder(orderId: string | undefined) {
  return useQuery({
    queryKey: ["orders", orderId],
    queryFn: () => orderingApi.getOrder(orderId!),
    enabled: Boolean(orderId),
    refetchInterval: (query) => orderRefetchInterval(query.state.data?.status),
  });
}

export function usePaymentByOrder(orderId: string | undefined, status: OrderStatus | undefined) {
  return useQuery({
    queryKey: ["payment-by-order", orderId],
    queryFn: () => paymentApi.getPaymentByOrder(orderId!),
    enabled: Boolean(orderId),
    refetchInterval: () => (isOrderProcessing(status) ? 1_500 : false),
    retry: false,
  });
}

export function useOrderSaga(orderId: string | undefined, status: OrderStatus | undefined) {
  return useQuery({
    queryKey: ["order-saga", orderId],
    queryFn: () => workflowApi.getSaga(orderId!),
    enabled: Boolean(orderId),
    refetchInterval: (query) => {
      if (isOrderProcessing(status)) return 1_500;
      if ((status === "CONFIRMED" || status === "CANCELLED") && query.state.data === null) {
        return 1_500;
      }
      return false;
    },
    retry: false,
  });
}
