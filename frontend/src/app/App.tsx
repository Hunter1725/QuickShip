import { Alert, Button, CircularProgress, Container, Typography } from "@mui/material";
import { Route, Routes } from "react-router";
import { useAuth } from "../auth/AuthProvider";
import { AppShell } from "../components/AppShell";
import { CreateOrderPage } from "../pages/CreateOrderPage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { OrderDetailPage } from "../pages/OrderDetailPage";
import { OrderListPage } from "../pages/OrderListPage";

export function App() {
  const auth = useAuth();
  if (auth.isLoading || window.location.pathname === "/auth/callback") {
    return (
      <Container sx={{ py: 10, display: "grid", justifyItems: "center", gap: 2 }}>
        <CircularProgress aria-label="Checking sign-in" />
        <Typography>Checking your QuickShip sign-in…</Typography>
      </Container>
    );
  }
  if (!auth.user) {
    return (
      <Container maxWidth="sm" sx={{ py: 12 }}>
        <Typography variant="h3" gutterBottom>QuickShip</Typography>
        <Typography sx={{ mb: 3 }}>Sign in with the configured identity provider to manage orders.</Typography>
        {auth.error && <Alert severity="error" sx={{ mb: 2 }}>{auth.error}</Alert>}
        <Button variant="contained" onClick={() => void auth.signIn()}>Sign in</Button>
      </Container>
    );
  }
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<OrderListPage />} />
        <Route path="orders/new" element={<CreateOrderPage />} />
        <Route path="orders/:orderId" element={<OrderDetailPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
