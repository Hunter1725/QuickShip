import type {
  CreateOrderRequest,
  CreateOrderResponse,
  Order,
  OrderListResponse,
  Payment,
  ProblemDetails,
  SagaState,
} from "./types";

const orderingBase = import.meta.env.VITE_ORDERING_API_BASE_URL || "/api/v1";
const paymentBase = import.meta.env.VITE_PAYMENT_API_BASE_URL || "/payment-api/api/v1";
const workflowBase = import.meta.env.VITE_WORKFLOW_API_BASE_URL || "/workflow";
let accessTokenProvider: () => string | undefined = () => undefined;
const clientCorrelationId = createTraceId();

function createTraceId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join("");
}

function createSpanId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(8));
  return Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join("");
}

export function setAccessTokenProvider(provider: () => string | undefined) {
  accessTokenProvider = provider;
}

export class ApiError extends Error {
  readonly correlationId: string | undefined;
  readonly problem: ProblemDetails | undefined;
  readonly status: number;

  constructor(status: number, problem: ProblemDetails | undefined, correlationId?: string) {
    super(problem?.detail || problem?.title || `Request failed with HTTP ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.problem = problem;
    this.correlationId = problem?.correlation_id || correlationId;
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has("traceparent")) {
    headers.set("traceparent", `00-${createTraceId()}-${createSpanId()}-01`);
  }
  if (!headers.has("X-Correlation-ID")) headers.set("X-Correlation-ID", clientCorrelationId);
  const accessToken = accessTokenProvider();
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(url, { ...init, headers });
  const text = await response.text();
  let payload: unknown;
  if (text) {
    try {
      payload = JSON.parse(text) as unknown;
    } catch {
      payload = undefined;
    }
  }

  if (!response.ok) {
    const problem = isProblemDetails(payload) ? payload : undefined;
    throw new ApiError(response.status, problem, response.headers.get("X-Correlation-ID") || undefined);
  }
  return payload as T;
}

function isProblemDetails(value: unknown): value is ProblemDetails {
  return (
    typeof value === "object" &&
    value !== null &&
    "status" in value &&
    "detail" in value &&
    "correlation_id" in value
  );
}

const jsonBody = (method: string, body: unknown): RequestInit => ({
  method,
  body: JSON.stringify(body),
});

export const orderingApi = {
  listOrders: (limit = 50) =>
    requestJson<OrderListResponse>(`${orderingBase}/orders?limit=${limit}`),
  getOrder: (orderId: string) =>
    requestJson<Order>(`${orderingBase}/orders/${encodeURIComponent(orderId)}`),
  createOrder: (body: CreateOrderRequest) =>
    requestJson<CreateOrderResponse>(`${orderingBase}/orders`, jsonBody("POST", body)),
  addOrderItem: (orderId: string, productId: string, quantity: number) =>
    requestJson<Order>(
      `${orderingBase}/orders/${encodeURIComponent(orderId)}/items`,
      jsonBody("POST", { product_id: productId, quantity }),
    ),
  removeOrderItem: (orderId: string, itemId: string) =>
    requestJson<Order>(
      `${orderingBase}/orders/${encodeURIComponent(orderId)}/items/${encodeURIComponent(itemId)}`,
      { method: "DELETE" },
    ),
  submitOrder: (orderId: string) =>
    requestJson<Order>(
      `${orderingBase}/orders/${encodeURIComponent(orderId)}/submit`,
      jsonBody("POST", {}),
    ),
  cancelOrder: (orderId: string, reason: string) =>
    requestJson<Order>(
      `${orderingBase}/orders/${encodeURIComponent(orderId)}/cancel`,
      jsonBody("POST", { reason }),
    ),
};

export const paymentApi = {
  async getPaymentByOrder(orderId: string): Promise<Payment | null> {
    try {
      return await requestJson<Payment>(
        `${paymentBase}/payments/by-order/${encodeURIComponent(orderId)}`,
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }
  },
};

export const workflowApi = {
  async getSaga(orderId: string): Promise<SagaState | null> {
    try {
      return await requestJson<SagaState>(
        `${workflowBase}/sagas/${encodeURIComponent(orderId)}`,
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }
  },
  setScenario(orderId: string, stage: "payment" | "inventory" | "shipping", scenario: string) {
    return requestJson<{ order_id: string; [key: string]: string }>(
      `${workflowBase}/dev/${stage}/${encodeURIComponent(orderId)}`,
      jsonBody("POST", { scenario }),
    );
  },
};
