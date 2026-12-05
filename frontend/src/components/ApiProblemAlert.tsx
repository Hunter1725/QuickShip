import { Alert, Box, Typography } from "@mui/material";
import { ApiError } from "../api/client";

export function ApiProblemAlert({ error }: { error: unknown }) {
  if (!(error instanceof ApiError)) {
    if (error instanceof Error) {
      return <Alert severity="error" role="alert">{error.message}</Alert>;
    }
    return <Alert severity="error" role="alert">Something went wrong. Try again.</Alert>;
  }

  return (
    <Alert severity="error" role="alert" className="problem-alert">
      <Typography component="div" fontWeight={700}>
        {error.problem?.title || "Request failed"}
      </Typography>
      <Typography component="div">{error.problem?.detail || error.message}</Typography>
      {error.correlationId && (
        <Box component="details" className="correlation-details">
          <summary>Request details</summary>
          <Typography component="p" variant="body2">
            Correlation ID: <code>{error.correlationId}</code>
          </Typography>
        </Box>
      )}
      {error.problem?.errors && (
        <Box component="ul" className="problem-field-errors">
          {Object.entries(error.problem.errors).map(([field, value]) => (
            <li key={field}>
              <strong>{field}:</strong> {Array.isArray(value) ? value.join(", ") : String(value)}
            </li>
          ))}
        </Box>
      )}
    </Alert>
  );
}
