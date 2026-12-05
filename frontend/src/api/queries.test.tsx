import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { orderingApi } from "./client";
import { orderRefetchInterval, useOrder } from "./queries";
import type { Order } from "./types";

const orderId = "71ab03b6-09a4-45e4-93e4-6bd1ff83f5c4";

function makeOrder(status: Order["status"]): Order {
  return {
    order_id: orderId,
    order_number: "QS-TEST",
    customer_id: "11111111-1111-4111-8111-111111111111",
    shipping_address: {
      recipient_name: "Test Customer",
      line1: "1 Main Street",
      line2: "",
      city: "Seattle",
      region: "WA",
      postal_code: "98101",
      country_code: "US",
    },
    currency: "USD",
    status,
    items: [],
    subtotal: { amount: "0", currency: "USD" },
  };
}

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}

afterEach(() => vi.restoreAllMocks());

describe("order status polling", () => {
  it("polls an active order and stops after it becomes confirmed", async () => {
    const getOrder = vi
      .spyOn(orderingApi, "getOrder")
      .mockResolvedValueOnce(makeOrder("PENDING_PAYMENT"))
      .mockResolvedValueOnce(makeOrder("CONFIRMED"));
    const { result } = renderHook(() => useOrder(orderId), { wrapper: createWrapper() });

    await waitFor(() => expect(result.current.data?.status).toBe("PENDING_PAYMENT"));
    await waitFor(() => expect(result.current.data?.status).toBe("CONFIRMED"), { timeout: 3_000 });
    await act(async () => new Promise((resolve) => setTimeout(resolve, 1_700)));

    expect(getOrder).toHaveBeenCalledTimes(2);
  });

  it.each(["CONFIRMED", "CANCELLED"] as const)(
    "does not schedule more polling for the terminal state %s",
    (status) => {
      expect(orderRefetchInterval(status)).toBe(false);
    },
  );
});
