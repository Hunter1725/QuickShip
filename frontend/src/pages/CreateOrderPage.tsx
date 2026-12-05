import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Box,
  Button,
  Card,
  CardContent,
  Grid,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { Link, useNavigate } from "react-router";
import { orderingApi } from "../api/client";
import type { CreateOrderRequest } from "../api/types";
import { ApiProblemAlert } from "../components/ApiProblemAlert";

const defaultCustomerId = "11111111-1111-4111-8111-111111111111";
const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function CreateOrderPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [customerId, setCustomerId] = useState(defaultCustomerId);
  const [currency, setCurrency] = useState("USD");
  const [address, setAddress] = useState({
    recipient_name: "Avery Chen",
    line1: "12 Harbor Street",
    line2: "",
    city: "Seattle",
    region: "WA",
    postal_code: "98101",
    country_code: "US",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const mutation = useMutation({
    mutationFn: (body: CreateOrderRequest) => orderingApi.createOrder(body),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ["orders"] });
      navigate(`/orders/${created.order_id}`);
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextErrors: Record<string, string> = {};
    if (!uuidPattern.test(customerId.trim())) nextErrors.customer_id = "Enter a valid customer UUID.";
    if (!/^[A-Za-z]{3}$/.test(currency.trim())) nextErrors.currency = "Use a three-letter currency code.";
    if (!address.recipient_name.trim()) nextErrors.recipient_name = "Enter a recipient name.";
    if (!address.line1.trim()) nextErrors.line1 = "Enter a street address.";
    if (!address.city.trim()) nextErrors.city = "Enter a city.";
    if (!address.postal_code.trim()) nextErrors.postal_code = "Enter a postal code.";
    if (!/^[A-Za-z]{2}$/.test(address.country_code.trim())) {
      nextErrors.country_code = "Use a two-letter country code.";
    }
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;
    mutation.mutate({
      customer_id: customerId.trim(),
      currency: currency.trim().toUpperCase(),
      shipping_address: {
        ...address,
        recipient_name: address.recipient_name.trim(),
        line1: address.line1.trim(),
        line2: address.line2.trim(),
        city: address.city.trim(),
        region: address.region.trim(),
        postal_code: address.postal_code.trim(),
        country_code: address.country_code.trim().toUpperCase(),
      },
    });
  }

  function setAddressField(field: keyof typeof address, value: string) {
    setAddress((current) => ({ ...current, [field]: value }));
    setErrors((current) => ({ ...current, [field]: "" }));
  }

  return (
    <Box className="form-page">
      <Link to="/" className="back-link">← Back to orders</Link>
      <Box className="page-heading">
        <Box>
          <Typography component="p" className="eyebrow">NEW FULFILLMENT</Typography>
          <Typography component="h1" variant="h1">Create an order</Typography>
          <Typography color="text.secondary" className="page-subtitle">
            Start with the customer and delivery address. You can add items next.
          </Typography>
        </Box>
        <span className="step-count">STEP 1 OF 2</span>
      </Box>

      {mutation.error && <ApiProblemAlert error={mutation.error} />}

      <Card className="form-card">
        <CardContent>
          <Box component="form" onSubmit={submit} noValidate>
            <Typography component="h2" variant="h2" className="form-section-heading">
              Customer and delivery
            </Typography>
            <Grid container spacing={2}>
              <Grid size={{ xs: 12, md: 8 }}>
                <TextField
                  label="Customer ID"
                  value={customerId}
                  onChange={(event) => setCustomerId(event.target.value)}
                  error={Boolean(errors.customer_id)}
                  helperText={errors.customer_id || "Use the customer’s UUID from your account system."}
                  required
                />
              </Grid>
              <Grid size={{ xs: 12, md: 4 }}>
                <TextField
                  label="Currency"
                  value={currency}
                  onChange={(event) => setCurrency(event.target.value)}
                  error={Boolean(errors.currency)}
                  helperText={errors.currency || "Three-letter ISO code"}
                  required
                  inputProps={{ maxLength: 3 }}
                />
              </Grid>
              <Grid size={{ xs: 12, md: 6 }}>
                <TextField
                  label="Recipient name"
                  value={address.recipient_name}
                  onChange={(event) => setAddressField("recipient_name", event.target.value)}
                  error={Boolean(errors.recipient_name)}
                  helperText={errors.recipient_name}
                  required
                />
              </Grid>
              <Grid size={{ xs: 12, md: 6 }}>
                <TextField
                  label="Street address"
                  value={address.line1}
                  onChange={(event) => setAddressField("line1", event.target.value)}
                  error={Boolean(errors.line1)}
                  helperText={errors.line1}
                  required
                />
              </Grid>
              <Grid size={{ xs: 12, md: 6 }}>
                <TextField label="Address line 2" value={address.line2} onChange={(event) => setAddressField("line2", event.target.value)} />
              </Grid>
              <Grid size={{ xs: 12, md: 6 }}>
                <TextField
                  label="City"
                  value={address.city}
                  onChange={(event) => setAddressField("city", event.target.value)}
                  error={Boolean(errors.city)}
                  helperText={errors.city}
                  required
                />
              </Grid>
              <Grid size={{ xs: 12, md: 4 }}>
                <TextField label="Region / state" value={address.region} onChange={(event) => setAddressField("region", event.target.value)} />
              </Grid>
              <Grid size={{ xs: 12, md: 4 }}>
                <TextField
                  label="Postal code"
                  value={address.postal_code}
                  onChange={(event) => setAddressField("postal_code", event.target.value)}
                  error={Boolean(errors.postal_code)}
                  helperText={errors.postal_code}
                  required
                />
              </Grid>
              <Grid size={{ xs: 12, md: 4 }}>
                <TextField
                  label="Country code"
                  value={address.country_code}
                  onChange={(event) => setAddressField("country_code", event.target.value)}
                  error={Boolean(errors.country_code)}
                  helperText={errors.country_code || "Two-letter code, for example US"}
                  required
                  inputProps={{ maxLength: 2 }}
                />
              </Grid>
            </Grid>
            <Stack direction="row" justifyContent="space-between" alignItems="center" className="form-actions">
              <Typography variant="body2" color="text.secondary">You can review the address before submitting.</Typography>
              <Button type="submit" variant="contained" disabled={mutation.isPending}>
                {mutation.isPending ? "Creating…" : "Create draft"}
              </Button>
            </Stack>
          </Box>
        </CardContent>
      </Card>
    </Box>
  );
}
