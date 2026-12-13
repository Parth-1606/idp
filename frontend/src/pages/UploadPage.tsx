import { useCallback, useRef, useState } from "react";
import {
  Alert,
  Box,
  Button,
  Chip,
  LinearProgress,
  List,
  ListItem,
  ListItemIcon,
  ListItemText,
  Paper,
  Typography,
} from "@mui/material";
import UploadFileIcon from "@mui/icons-material/UploadFile";
import CheckCircleOutlineIcon from "@mui/icons-material/CheckCircleOutline";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutline";
import HourglassEmptyIcon from "@mui/icons-material/HourglassEmpty";
import OcrResult from "../components/OcrResult";
import { ApiError, UploadResponse, uploadFile } from "../api/client";

/** Must match the backend: ALLOWED_EXTENSIONS + MAX_UPLOAD_MB. */
const ALLOWED_EXTENSIONS = [".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"];
const MAX_UPLOAD_MB = 10;

type QueueStatus = "uploading" | "processing" | "done" | "error";

interface QueueItem {
  key: string;
  file: File;
  status: QueueStatus;
  /** Upload transfer progress 0-100 (stays at 100 while OCR runs). */
  progress: number;
  result?: UploadResponse;
  error?: string;
}

function validateFile(file: File): string | null {
  const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
  if (!ALLOWED_EXTENSIONS.includes(ext)) {
    return `Unsupported type "${ext || "?"}" — allowed: ${ALLOWED_EXTENSIONS.join(", ")}`;
  }
  if (file.size === 0) return "File is empty";
  if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
    return `Too large (${(file.size / 1024 / 1024).toFixed(1)} MB) — limit is ${MAX_UPLOAD_MB} MB`;
  }
  return null;
}

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${(bytes / 1024).toFixed(0)} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/**
 * Upload page: drag & drop (or file picker), client-side validation,
 * per-file upload progress / OCR status, and the OCR result viewer.
 */
export default function UploadPage() {
  const [items, setItems] = useState<QueueItem[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const counter = useRef(0);

  const patchItem = useCallback((key: string, patch: Partial<QueueItem>) => {
    setItems((prev) =>
      prev.map((item) => (item.key === key ? { ...item, ...patch } : item)),
    );
  }, []);

  const startUpload = useCallback(
    async (item: QueueItem) => {
      try {
        const result = await uploadFile(item.file, (percent) =>
          patchItem(item.key, {
            progress: percent,
            status: percent >= 100 ? "processing" : "uploading",
          }),
        );
        patchItem(item.key, { status: "done", progress: 100, result });
      } catch (err) {
        patchItem(item.key, {
          status: "error",
          error: err instanceof ApiError ? err.message : String(err),
        });
      }
    },
    [patchItem],
  );

  const addFiles = useCallback(
    (files: FileList | File[]) => {
      const accepted: QueueItem[] = [];
      for (const file of Array.from(files)) {
        const validationError = validateFile(file);
        counter.current += 1;
        accepted.push({
          key: `${Date.now()}-${counter.current}`,
          file,
          status: validationError ? "error" : "uploading",
          progress: 0,
          error: validationError ?? undefined,
        });
      }
      setItems((prev) => [...accepted, ...prev]);
      accepted.filter((i) => i.status === "uploading").forEach(startUpload);
    },
    [startUpload],
  );

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      setDragOver(false);
      if (event.dataTransfer.files.length > 0) addFiles(event.dataTransfer.files);
    },
    [addFiles],
  );

  const busy = items.some((i) => i.status === "uploading" || i.status === "processing");

  return (
    <Box>
      {/* Dropzone */}
      <Paper
        variant="outlined"
        sx={{
          p: 6,
          textAlign: "center",
          borderStyle: "dashed",
          borderWidth: 2,
          bgcolor: dragOver ? "action.hover" : "background.paper",
          cursor: "pointer",
        }}
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={onDrop}
      >
        <UploadFileIcon color="primary" sx={{ fontSize: 48, mb: 1 }} />
        <Typography variant="h5" gutterBottom>
          Upload a document
        </Typography>
        <Typography color="text.secondary">
          Drag &amp; drop or click to choose — PDF, PNG, JPG, JPEG, TIFF
        </Typography>
        <Box sx={{ mt: 2 }}>
          <Button variant="contained" component="span">
            Choose files
          </Button>
        </Box>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
          Max size: {MAX_UPLOAD_MB} MB · preprocess + OCR run automatically
        </Typography>
        <input
          ref={inputRef}
          type="file"
          multiple
          hidden
          accept={ALLOWED_EXTENSIONS.join(",")}
          onChange={(e) => {
            if (e.target.files?.length) addFiles(e.target.files);
            e.target.value = ""; // allow re-selecting the same file
          }}
        />
      </Paper>

      {/* Queue */}
      {items.length > 0 && (
        <Paper variant="outlined" sx={{ mt: 3 }}>
          <List disablePadding>
            {items.map((item, index) => (
              <ListItem
                key={item.key}
                divider={index < items.length - 1}
                sx={{ flexDirection: "column", alignItems: "stretch" }}
              >
                <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                  <ListItemIcon sx={{ minWidth: 36 }}>
                    {item.status === "done" && (
                      <CheckCircleOutlineIcon color="success" />
                    )}
                    {(item.status === "uploading" ||
                      item.status === "processing") && (
                      <HourglassEmptyIcon color="primary" />
                    )}
                    {item.status === "error" && <ErrorOutlineIcon color="error" />}
                  </ListItemIcon>
                  <ListItemText
                    primary={item.file.name}
                    secondary={`${formatSize(item.file.size)}${
                      item.error ? ` — ${item.error}` : ""
                    }`}
                    primaryTypographyProps={{ noWrap: true }}
                    secondaryTypographyProps={
                      item.error ? { color: "error.main" } : undefined
                    }
                  />
                  {item.status === "done" && item.result && (
                    <Chip
                      size="small"
                      color="primary"
                      label={`${item.result.ocr_engine} · ${item.result.page_count}p`}
                    />
                  )}
                  {item.status === "processing" && (
                    <Chip size="small" label="OCR running…" />
                  )}
                </Box>
                {(item.status === "uploading" || item.status === "processing") && (
                  <LinearProgress
                    sx={{ mt: 1, ml: 5 }}
                    variant={item.status === "processing" ? "indeterminate" : "determinate"}
                    value={item.progress}
                  />
                )}
              </ListItem>
            ))}
          </List>
        </Paper>
      )}

      {busy && (
        <Alert severity="info" sx={{ mt: 2 }}>
          Processing — the first document in a fresh backend can take up to ~75 s
          (one-time PaddleOCR model warm-up). Later uploads take ~1 s.
        </Alert>
      )}

      {/* Results (newest first) */}
      {items
        .filter((i) => i.status === "done" && i.result)
        .map((item) => (
          <OcrResult key={`${item.key}-result`} result={item.result!} />
        ))}
    </Box>
  );
}
