import { Box, CircularProgress, Typography } from "@mui/material";

export function LoadingState({ label = "Loading" }: { label?: string }) {
  return (
    <Box className="loading-state" role="status" aria-live="polite">
      <CircularProgress size={24} aria-label={label} />
      <Typography>{label}</Typography>
    </Box>
  );
}
