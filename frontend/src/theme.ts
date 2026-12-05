import { createTheme } from "@mui/material/styles";

export const theme = createTheme({
  palette: {
    mode: "light",
    primary: { main: "#176b87", dark: "#0d445b", light: "#d9f0f4" },
    secondary: { main: "#ef9b4a" },
    background: { default: "#f2f6f7", paper: "#ffffff" },
    success: { main: "#2b806a" },
    warning: { main: "#a35f12" },
    error: { main: "#b44941" },
    text: { primary: "#132c3b", secondary: "#59717e" },
  },
  shape: { borderRadius: 12 },
  typography: {
    fontFamily: '"Inter", "Segoe UI", sans-serif',
    h1: { fontSize: "2.25rem", fontWeight: 750, letterSpacing: "-0.035em" },
    h2: { fontSize: "1.5rem", fontWeight: 700, letterSpacing: "-0.025em" },
    h3: { fontSize: "1.125rem", fontWeight: 700 },
    button: { fontWeight: 700, textTransform: "none" },
  },
  components: {
    MuiButton: { styleOverrides: { root: { borderRadius: 10, minHeight: 42 } } },
    MuiCard: { styleOverrides: { root: { border: "1px solid #dce6e9", boxShadow: "none" } } },
    MuiTextField: { defaultProps: { fullWidth: true, size: "small" } },
  },
});
