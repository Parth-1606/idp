import { Box, Paper, Typography } from "@mui/material";
import UploadFileIcon from "@mui/icons-material/UploadFile";

/**
 * Upload page — stub in Stage 1.
 * Full drag-and-drop upload with per-file progress arrives in Stage 7.
 */
export default function UploadPage() {
  return (
    <Paper variant="outlined" sx={{ p: 6, textAlign: "center" }}>
      <UploadFileIcon color="primary" sx={{ fontSize: 48, mb: 1 }} />
      <Typography variant="h5" gutterBottom>
        Upload a document
      </Typography>
      <Typography color="text.secondary">
        Drag &amp; drop a PDF, PNG, JPG, JPEG or TIFF file — coming in Stage 7.
      </Typography>
      <Box sx={{ mt: 2 }}>
        <Typography variant="body2" color="text.secondary">
          Max size: configured via <code>MAX_UPLOAD_MB</code> (default 10 MB)
        </Typography>
      </Box>
    </Paper>
  );
}
