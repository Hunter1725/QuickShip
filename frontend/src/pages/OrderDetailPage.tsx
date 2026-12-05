import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  Grid,
  Skeleton,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { Link, useParams } from "react-router";
import { ApiProblemAlert } from "../components/ApiProblemAlert";
import { LoadingState } from "../components/LoadingState";
import { OrderTimeline } from "../components/OrderTimeline";
import { ScenarioControls } from "../components/ScenarioControls";
import { StatusChip } from "../components/StatusChip";
import { orderingApi } from "../api/client";
import { useOrder, useOrderSaga, usePaymentByOrder } from "../api/queries";

const defaultProductId = "00000000-0000-0000-0000-000000000001";
const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function formatMoney(amount: string, currency: string): string {
  const number = Number(amount);
  return Number.isFinite(number)
    ? new Intl.NumberFormat(undefined, { style: "currency", currency }).format(number)
    : `${amount} ${currency}`;
}

export function OrderDetailPage() {
  const { orderId } = useParams<{ orderId: string }>();
  const queryClient = useQueryClient();
  const orderQuery = useOrder(orderId);
  const order = orderQuery.data;
  const sagaQuery = useOrderSaga(orderId, order?.status);
  const paymentQuery = usePaymentByOrder(orderId, order?.status);
  const [productId, setProductId] = useState(defaultProductId);
  const [quantity, setQuantity] = useState("1");
  const [itemValidation, setItemValidation] = useState("");
  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("");
  const [cancelValidation, setCancelValidation] = useState("");

  useEffect(() => {
    if (order?.status === "CONFIRMED" || order?.status === "CANCELLED") {
      void paymentQuery.refetch();
      void sagaQuery.refetch();
    }
  }, [order?.status, paymentQuery.refetch, sagaQuery.refetch]);

  const updateOrder = async (updated: typeof order) => {
    if (!updated || !orderId) return;
    queryClient.setQueryData(["orders", orderId], updated);
    await queryClient.invalidateQueries({ queryKey: ["orders"] });
  };

  const addItem = useMutation({
    mutationFn: ({ id, amount }: { id: string; amount: number }) =>
      orderingApi.addOrderItem(orderId!, id, amount),
    onSuccess: updateOrder,
  });
  const removeItem = useMutation({
    mutationFn: (itemId: string) => orderingApi.removeOrderItem(orderId!, itemId),
    onSuccess: updateOrder,
  });
  const submitOrder = useMutation({
    mutationFn: () => orderingApi.submitOrder(orderId!),
    onSuccess: updateOrder,
  });
  const cancelOrder = useMutation({
    mutationFn: (reason: string) => orderingApi.cancelOrder(orderId!, reason),
    onSuccess: async (updated) => {
      await updateOrder(updated);
      setCancelOpen(false);
      setCancelReason("");
    },
  });

  if (orderQuery.isPending) return <LoadingState label="Loading order" />;
  if (orderQuery.error) return <ApiProblemAlert error={orderQuery.error} />;
  if (!order) return <ApiProblemAlert error={new Error("Order could not be loaded.")} />;

  function addItemToOrder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const amount = Number(quantity);
    if (!uuidPattern.test(productId.trim())) {
      setItemValidation("Enter a valid product UUID.");
      return;
    }
    if (!Number.isInteger(amount) || amount < 1) {
      setItemValidation("Quantity must be a whole number greater than zero.");
      return;
    }
    setItemValidation("");
    addItem.mutate({ id: productId.trim(), amount });
  }

  function confirmCancel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!cancelReason.trim()) {
      setCancelValidation("Enter a reason so the cancellation is clear in the order history.");
      return;
    }
    cancelOrder.mutate(cancelReason.trim());
  }

  const canEdit = order.status === "DRAFT";
  const failureExplanation = sagaQuery.data?.state.last_error;
  const payment = paymentQuery.data;

  return (
    <Box className="detail-page">
      <Link to="/" className="back-link">← Back to orders</Link>
      <Box className="detail-heading">
        <Box>
          <Typography component="p" className="eyebrow">ORDER DETAIL</Typography>
          <Typography component="h1" variant="h1">{order.order_number}</Typography>
          <Typography color="text.secondary" className="order-id">{order.order_id}</Typography>
        </Box>
        <Stack alignItems={{ xs: "flex-start", sm: "flex-end" }} spacing={1}>
          <StatusChip status={order.status} />
          <Typography variant="body2" color="text.secondary">Customer {order.customer_id.slice(0, 8)}…</Typography>
        </Stack>
      </Box>

      {(orderQuery.error || addItem.error || removeItem.error || submitOrder.error || cancelOrder.error) && (
        <ApiProblemAlert
          error={orderQuery.error || addItem.error || removeItem.error || submitOrder.error || cancelOrder.error}
        />
      )}

      {order.status === "CANCELLED" && (
        <Alert severity={failureExplanation ? "error" : "warning"} className="outcome-alert">
          <Typography fontWeight={700}>This order was cancelled.</Typography>
          <Typography>{failureExplanation || "The order was cancelled before fulfillment completed."}</Typography>
        </Alert>
      )}

      {order.status === "CONFIRMED" && (
        <Alert severity="success" className="outcome-alert">
          <Typography fontWeight={700}>Fulfillment confirmed</Typography>
          <Typography>The shipment was created and both local notification queues received the confirmation.</Typography>
        </Alert>
      )}

      <Grid container spacing={2.5} className="detail-grid">
        <Grid size={{ xs: 12, lg: 8 }}>
          <Card className="detail-card item-card">
            <CardContent>
              <Box className="section-heading">
                <Box>
                  <Typography component="p" className="eyebrow">ORDER CONTENTS</Typography>
                  <Typography component="h2" variant="h2">Items</Typography>
                </Box>
                <Typography variant="body2" color="text.secondary">{order.items.length} lines · {order.items.reduce((sum, item) => sum + item.quantity, 0)} units</Typography>
              </Box>
              {order.items.length === 0 ? (
                <Box className="item-empty-state">
                  <Typography fontWeight={700}>No items added yet</Typography>
                  <Typography variant="body2" color="text.secondary">Add an item before submitting this order.</Typography>
                </Box>
              ) : (
                <Box className="item-list">
                  {order.items.map((item) => (
                    <Box className="item-row" key={item.item_id}>
                      <span className="item-icon" aria-hidden="true">{item.product_name.slice(0, 1).toUpperCase()}</span>
                      <Box className="item-main">
                        <Typography fontWeight={700}>{item.product_name}</Typography>
                        <Typography variant="caption" color="text.secondary">{item.product_id}</Typography>
                      </Box>
                      <Typography variant="body2" color="text.secondary">× {item.quantity}</Typography>
                      <Typography fontWeight={700} className="item-price">{formatMoney(item.subtotal.amount, item.subtotal.currency)}</Typography>
                      {canEdit && (
                        <Button
                          aria-label={`Remove ${item.product_name}`}
                          color="error"
                          size="small"
                          onClick={() => removeItem.mutate(item.item_id)}
                          disabled={removeItem.isPending}
                        >
                          Remove
                        </Button>
                      )}
                    </Box>
                  ))}
                </Box>
              )}
              <Divider className="item-divider" />
              <Box className="subtotal-row">
                <Typography>Subtotal</Typography>
                <Typography variant="h3">{formatMoney(order.subtotal.amount, order.subtotal.currency)}</Typography>
              </Box>

              {canEdit && (
                <Box component="form" onSubmit={addItemToOrder} className="add-item-form" noValidate>
                  <Typography component="h3" variant="h3">Add an item</Typography>
                  <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5}>
                    <TextField
                      label="Product ID"
                      value={productId}
                      onChange={(event) => setProductId(event.target.value)}
                      error={Boolean(itemValidation.includes("product"))}
                      className="product-id-input"
                    />
                    <TextField
                      label="Quantity"
                      type="number"
                      value={quantity}
                      onChange={(event) => setQuantity(event.target.value)}
                      inputProps={{ min: 1, step: 1, "aria-label": "Quantity" }}
                      className="quantity-input"
                    />
                    <Button type="submit" variant="outlined" disabled={addItem.isPending}>
                      {addItem.isPending ? "Adding…" : "Add item"}
                    </Button>
                  </Stack>
                  {itemValidation && <Typography role="alert" color="error.main" variant="body2">{itemValidation}</Typography>}
                  <Typography variant="caption" color="text.secondary">
                    The local catalog sample product is prefilled for development.
                  </Typography>
                </Box>
              )}
            </CardContent>
          </Card>

          <Card className="detail-card timeline-card">
            <CardContent>
              <OrderTimeline order={order} saga={sagaQuery.data || null} />
            </CardContent>
          </Card>

          {canEdit && <ScenarioControls orderId={order.order_id} />}
        </Grid>

        <Grid size={{ xs: 12, lg: 4 }}>
          <Stack spacing={2.5}>
            <Card className="detail-card summary-card">
              <CardContent>
                <Typography component="p" className="eyebrow">DELIVERY</Typography>
                <Typography component="h2" variant="h3" className="side-card-title">Shipping address</Typography>
                <Typography fontWeight={700}>{order.shipping_address.recipient_name}</Typography>
                <Typography>{order.shipping_address.line1}</Typography>
                {order.shipping_address.line2 && <Typography>{order.shipping_address.line2}</Typography>}
                <Typography>{order.shipping_address.city}{order.shipping_address.region ? `, ${order.shipping_address.region}` : ""}</Typography>
                <Typography>{order.shipping_address.postal_code} · {order.shipping_address.country_code}</Typography>
              </CardContent>
            </Card>

            <Card className="detail-card summary-card payment-card">
              <CardContent>
                <Typography component="p" className="eyebrow">PAYMENT</Typography>
                <Typography component="h2" variant="h3" className="side-card-title">Payment status</Typography>
                {paymentQuery.isPending ? (
                  <Skeleton width="70%" />
                ) : payment ? (
                  <>
                    <StatusChip status={payment.status} />
                    <Typography className="payment-amount">{formatMoney(payment.amount.amount, payment.amount.currency)}</Typography>
                    <Typography variant="body2" color="text.secondary">
                      {payment.status === "AUTHORIZED" && "Payment is authorized for this order."}
                      {payment.status === "REJECTED" && "The provider declined this payment."}
                      {payment.status === "REFUNDED" && "The authorization was refunded during compensation."}
                      {payment.status === "PENDING" && "Authorization is still being processed."}
                    </Typography>
                    {payment.provider_reference && (
                      <Typography variant="caption" className="reference-value">Provider reference: {payment.provider_reference}</Typography>
                    )}
                  </>
                ) : (
                  <Typography variant="body2" color="text.secondary">
                    Payment is created after the order is submitted.
                  </Typography>
                )}
                {paymentQuery.error && <ApiProblemAlert error={paymentQuery.error} />}
              </CardContent>
            </Card>

            <Card className="detail-card action-card">
              <CardContent>
                <Typography component="p" className="eyebrow">NEXT ACTION</Typography>
                {canEdit ? (
                  <>
                    <Typography component="h2" variant="h3" className="side-card-title">Ready to submit?</Typography>
                    <Typography variant="body2" color="text.secondary">
                      {order.items.length ? "The fulfillment workflow starts as soon as you submit." : "Add at least one item before submitting."}
                    </Typography>
                    <Button
                      fullWidth
                      variant="contained"
                      onClick={() => submitOrder.mutate()}
                      disabled={order.items.length === 0 || submitOrder.isPending}
                      className="primary-action"
                    >
                      {submitOrder.isPending ? "Submitting…" : "Submit order"}
                    </Button>
                    <Button
                      fullWidth
                      color="error"
                      variant="text"
                      onClick={() => setCancelOpen(true)}
                      className="cancel-action"
                    >
                      Cancel draft
                    </Button>
                  </>
                ) : (
                  <>
                    <Typography component="h2" variant="h3" className="side-card-title">
                      {order.status === "CONFIRMED" ? "All set" : order.status === "CANCELLED" ? "Order closed" : "Workflow in progress"}
                    </Typography>
                    <Typography variant="body2" color="text.secondary">
                      {order.status === "CONFIRMED"
                        ? "No further action is needed."
                        : order.status === "CANCELLED"
                          ? "This order is no longer in fulfillment."
                          : "This page refreshes automatically while fulfillment is processing."}
                    </Typography>
                  </>
                )}
                {submitOrder.error && <ApiProblemAlert error={submitOrder.error} />}
              </CardContent>
            </Card>
          </Stack>
        </Grid>
      </Grid>

      <Dialog open={cancelOpen} onClose={() => setCancelOpen(false)} fullWidth maxWidth="sm">
        <Box component="form" onSubmit={confirmCancel} noValidate>
          <DialogTitle>Cancel this draft order?</DialogTitle>
          <DialogContent>
            <Typography color="text.secondary" className="dialog-copy">
              The order will be marked cancelled and cannot be submitted.
            </Typography>
            <TextField
              label="Cancellation reason"
              value={cancelReason}
              onChange={(event) => {
                setCancelReason(event.target.value);
                setCancelValidation("");
              }}
              error={Boolean(cancelValidation)}
              helperText={cancelValidation}
              multiline
              minRows={2}
              required
            />
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setCancelOpen(false)}>Keep order</Button>
            <Button type="submit" color="error" variant="contained" disabled={cancelOrder.isPending}>
              {cancelOrder.isPending ? "Cancelling…" : "Confirm cancellation"}
            </Button>
          </DialogActions>
        </Box>
      </Dialog>
    </Box>
  );
}
