import { useMemo, useState } from "react";
import {
  Box,
  Button,
  Card,
  CardActionArea,
  CardContent,
  MenuItem,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { Link } from "react-router";
import { useOrders } from "../api/queries";
import type { OrderStatus } from "../api/types";
import { ApiProblemAlert } from "../components/ApiProblemAlert";
import { LoadingState } from "../components/LoadingState";
import { StatusChip } from "../components/StatusChip";

const statuses: { value: "ALL" | OrderStatus; label: string }[] = [
  { value: "ALL", label: "All statuses" },
  { value: "DRAFT", label: "Draft" },
  { value: "PENDING_PAYMENT", label: "Pending payment" },
  { value: "PAYMENT_AUTHORIZED", label: "Payment authorized" },
  { value: "INVENTORY_RESERVED", label: "Inventory reserved" },
  { value: "CONFIRMED", label: "Confirmed" },
  { value: "CANCELLED", label: "Cancelled" },
];

function formatAmount(amount: string, currency: string): string {
  const number = Number(amount);
  return Number.isFinite(number)
    ? new Intl.NumberFormat(undefined, { style: "currency", currency }).format(number)
    : `${amount} ${currency}`;
}

export function OrderListPage() {
  const { data, isPending, error, refetch, isFetching } = useOrders();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<"ALL" | OrderStatus>("ALL");
  const orders = useMemo(() => {
    const normalized = search.trim().toLowerCase();
    return (data?.orders || []).filter((order) => {
      const matchesText = !normalized ||
        `${order.order_number} ${order.order_id} ${order.customer_id}`.toLowerCase().includes(normalized);
      return matchesText && (status === "ALL" || order.status === status);
    });
  }, [data?.orders, search, status]);

  return (
    <Box>
      <Box className="page-heading order-list-heading">
        <Box>
          <Typography component="p" className="eyebrow">FULFILLMENT CONTROL</Typography>
          <Typography component="h1" variant="h1">Orders</Typography>
          <Typography color="text.secondary" className="page-subtitle">
            Monitor every order from draft through delivery confirmation.
          </Typography>
        </Box>
        <Button component={Link} to="/orders/new" variant="contained" color="primary">
          Create order
        </Button>
      </Box>

      <Card className="list-toolbar-card">
        <CardContent>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5}>
            <TextField
              label="Search orders"
              placeholder="Order number, order ID, or customer ID"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              inputProps={{ "aria-label": "Search orders" }}
            />
            <TextField
              select
              label="Status"
              value={status}
              onChange={(event) => setStatus(event.target.value as "ALL" | OrderStatus)}
              className="status-filter"
            >
              {statuses.map((item) => <MenuItem value={item.value} key={item.value}>{item.label}</MenuItem>)}
            </TextField>
            <Button variant="outlined" onClick={() => void refetch()} disabled={isFetching}>
              Refresh
            </Button>
          </Stack>
        </CardContent>
      </Card>

      {error && <ApiProblemAlert error={error} />}
      {isPending && <LoadingState label="Loading orders" />}
      {!isPending && !error && orders.length === 0 && (
        <Card className="empty-state">
          <CardContent>
            <span className="empty-illustration" aria-hidden="true">↗</span>
            <Typography component="h2" variant="h2">
              {data?.orders.length ? "No orders match those filters" : "Your order board is clear"}
            </Typography>
            <Typography color="text.secondary">
              {data?.orders.length
                ? "Try another search or status, or create a new order."
                : "Create a draft order to start tracking its fulfillment."}
            </Typography>
            <Button component={Link} to="/orders/new" variant="contained" sx={{ mt: 2 }}>
              Create your first order
            </Button>
          </CardContent>
        </Card>
      )}

      {!isPending && orders.length > 0 && (
        <Box className="order-grid" aria-label={`${orders.length} orders`}>
          {orders.map((order) => (
            <Card key={order.order_id} className="order-card">
              <CardActionArea component={Link} to={`/orders/${order.order_id}`}>
                <CardContent>
                  <Box className="order-card-topline">
                    <Typography variant="overline" className="order-number">{order.order_number}</Typography>
                    <StatusChip status={order.status} />
                  </Box>
                  <Typography component="h2" variant="h3" className="order-card-title">
                    {order.items.length === 1 ? order.items[0]?.product_name : `${order.items.length} line items`}
                  </Typography>
                  <Typography variant="body2" color="text.secondary">
                    {order.shipping_address.city}, {order.shipping_address.country_code} · {order.items.reduce((sum, item) => sum + item.quantity, 0)} units
                  </Typography>
                  <Box className="order-card-bottomline">
                    <Typography variant="body2" color="text.secondary">{order.order_id.slice(0, 8)}…</Typography>
                    <Typography fontWeight={700}>{formatAmount(order.subtotal.amount, order.currency)}</Typography>
                  </Box>
                </CardContent>
              </CardActionArea>
            </Card>
          ))}
        </Box>
      )}
    </Box>
  );
}
