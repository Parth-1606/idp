import { Paper, Typography } from "@mui/material";

/**
 * Review page (side-by-side OCR overlay + editable fields) — stub in Stage 1.
 * The full review experience arrives in Stage 8.
 */
export default function ReviewPage() {
  return (
    <Paper variant="outlined" sx={{ p: 6, textAlign: "center" }}>
      <Typography variant="h5" gutterBottom>
        Review document
      </Typography>
      <Typography color="text.secondary">
        Side-by-side bounding-box viewer and field verification — coming in Stage 8.
      </Typography>
    </Paper>
  );
}
