import { Button, Card, CardContent, Typography } from "@mui/material";
import { Link } from "react-router";

export function NotFoundPage() {
  return (
    <Card className="empty-state">
      <CardContent>
        <Typography component="h1" variant="h1">Page not found</Typography>
        <Typography color="text.secondary">That QuickShip page does not exist.</Typography>
        <Button component={Link} to="/" variant="contained" sx={{ mt: 2 }}>Return to orders</Button>
      </CardContent>
    </Card>
  );
}
