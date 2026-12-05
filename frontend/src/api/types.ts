/**
 * Transport types aligned with docs/api/openapi.yaml and the Payment response
 * model exposed by /api/v1/openapi.json.
 */

export type OrderStatus =
  | "DRAFT"
  | "PENDING_PAYMENT"
  | "PAYMENT_AUTHORIZED"
  | "INVENTORY_RESERVED"
  | "CONFIRMED"
  | "CANCELLED";

export type PaymentStatus = "PENDING" | "AUTHORIZED" | "REJECTED" | "REFUNDED";

export interface Money {
  amount: string;
  currency: string;
}

export interface Address {
  recipient_name: string;
  line1: string;
  line2: string;
  city: string;
  region: string;
  postal_code: string;
  country_code: string;
}

export interface OrderItem {
  item_id: string;
  product_id: string;
  product_name: string;
  unit_price: Money;
  quantity: number;
  subtotal: Money;
}

export interface Order {
  order_id: string;
  order_number: string;
  customer_id: string;
  shipping_address: Address;
  currency: string;
  status: OrderStatus;
  items: OrderItem[];
  subtotal: Money;
}

export interface CreateOrderRequest {
  customer_id: string;
  currency: string;
  shipping_address: Omit<Address, "line2" | "region"> & {
    line2?: string;
    region?: string;
  };
}

export interface CreateOrderResponse {
  order_id: string;
  status: OrderStatus;
}

export interface OrderListResponse {
  count: number;
  orders: Order[];
}

export interface Payment {
  payment_id: string;
  order_id: string;
  order_number: string;
  amount: Money;
  status: PaymentStatus;
  provider_reference: string | null;
  refund_reference: string | null;
  created_at: string;
  updated_at: string;
}

export interface SagaState {
  status: string;
  state: {
    correlation_id?: string;
    traceparent?: string;
    order_number?: string;
    milestones?: string[];
    last_error?: string;
  };
}

export interface ProblemDetails {
  type: string;
  title: string;
  status: number;
  detail: string;
  instance: string;
  correlation_id: string;
  errors?: Record<string, unknown>;
}
