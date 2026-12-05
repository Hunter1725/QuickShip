import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  Alert,
  Button,
  Card,
  CardContent,
  MenuItem,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { useQueryClient } from "@tanstack/react-query";
import { workflowApi } from "../api/client";
import { ApiProblemAlert } from "./ApiProblemAlert";

type Scenario = "normal" | "payment-reject" | "inventory-failure" | "shipping-failure";

const scenarioOptions: { value: Scenario; label: string }[] = [
  { value: "normal", label: "Normal fulfillment" },
  { value: "payment-reject", label: "Payment rejection" },
  { value: "inventory-failure", label: "Inventory reservation failure" },
  { value: "shipping-failure", label: "Shipment creation failure" },
];

export function ScenarioControls({ orderId }: { orderId: string }) {
  const queryClient = useQueryClient();
  const [scenario, setScenario] = useState<Scenario>("normal");
  const mutation = useMutation({
    mutationFn: async () => {
      if (scenario === "normal") return { message: "Normal fulfillment selected." };
      if (scenario === "payment-reject") {
        await workflowApi.setScenario(orderId, "payment", "reject");
      } else if (scenario === "inventory-failure") {
        await workflowApi.setScenario(orderId, "inventory", "fail");
      } else {
        await workflowApi.setScenario(orderId, "shipping", "fail");
      }
      return { message: `Scenario armed: ${scenarioOptions.find((option) => option.value === scenario)?.label}.` };
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["order-saga", orderId] });
    },
  });

  if (import.meta.env.VITE_SHOW_DEV_CONTROLS !== "true") return null;

  return (
    <Card className="scenario-card">
      <CardContent>
        <Typography component="p" className="eyebrow">LOCAL DEVELOPMENT</Typography>
        <Typography component="h2" variant="h3">Scenario controls</Typography>
        <Typography className="scenario-description" color="text.secondary">
          Choose a deterministic outcome before submitting this draft.
        </Typography>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} className="scenario-form">
          <TextField
            select
            label="Development scenario"
            value={scenario}
            onChange={(event) => setScenario(event.target.value as Scenario)}
            inputProps={{ "aria-label": "Development scenario" }}
          >
            {scenarioOptions.map((option) => (
              <MenuItem value={option.value} key={option.value}>{option.label}</MenuItem>
            ))}
          </TextField>
          <Button
            variant="outlined"
            onClick={() => mutation.mutate()}
            disabled={mutation.isPending}
          >
            {mutation.isPending ? "Applying…" : "Apply scenario"}
          </Button>
        </Stack>
        {mutation.data && <Alert severity="info" className="scenario-result">{mutation.data.message}</Alert>}
        {mutation.error && <ApiProblemAlert error={mutation.error} />}
      </CardContent>
    </Card>
  );
}
