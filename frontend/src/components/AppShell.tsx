import { AppBar, Box, Button, Container, Toolbar, Typography } from "@mui/material";
import { Link, Outlet, useLocation } from "react-router";
import { useAuth } from "../auth/AuthProvider";

export function AppShell() {
  const location = useLocation();
  const auth = useAuth();

  return (
    <Box className="app-frame">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <AppBar position="sticky" elevation={0} className="app-bar">
        <Toolbar className="topbar">
          <Link aria-label="QuickShip home" className="brand-link" to="/">
            <span className="brand-mark" aria-hidden="true">Q</span>
            <span>
              <Typography component="span" className="brand-name">QuickShip</Typography>
              <Typography component="span" className="brand-caption">ORDER OPERATIONS</Typography>
            </span>
          </Link>
          <Box component="nav" aria-label="Main navigation" className="topbar-nav">
            <Button
              component={Link}
              to="/"
              color="inherit"
              className={location.pathname === "/" ? "nav-link active" : "nav-link"}
            >
              Orders
            </Button>
            <Button
              component={Link}
              to="/orders/new"
              variant="contained"
              color="secondary"
              className="create-nav-button"
            >
              Create order
            </Button>
            <Button color="inherit" onClick={() => void auth.signOut()} aria-label="Sign out">
              Sign out
            </Button>
          </Box>
        </Toolbar>
      </AppBar>
      <Container component="main" id="main-content" maxWidth="lg" className="page-container">
        <Outlet />
      </Container>
      <Box component="footer" className="site-footer">
        <Container maxWidth="lg">
          <Typography variant="caption">QuickShip local operations · Order fulfillment workspace</Typography>
        </Container>
      </Box>
    </Box>
  );
}
