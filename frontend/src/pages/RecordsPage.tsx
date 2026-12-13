import { Paper, Typography } from "@mui/material";

/**
 * Records list — stub in Stage 1.
 * Search, filters, status chips, pagination and export arrive in Stage 7.
 */
export default function RecordsPage() {
  return (
    <Paper variant="outlined" sx={{ p: 6, textAlign: "center" }}>
      <Typography variant="h5" gutterBottom>
        Records
      </Typography>
      <Typography color="text.secondary">
        Search, filter and export processed documents — coming in Stage 7.
      </Typography>
    </Paper>
  );
}
