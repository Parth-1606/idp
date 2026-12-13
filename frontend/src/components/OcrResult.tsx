import { useMemo, useState } from "react";
import {
  Box,
  Chip,
  Divider,
  Paper,
  Tab,
  Tabs,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";
import ImageIcon from "@mui/icons-material/Image";
import TextSnippetOutlinedIcon from "@mui/icons-material/TextSnippetOutlined";
import { OcrPage, UploadResponse, mediaUrl } from "../api/client";

/** Box outline color by word confidence. */
function confidenceColor(confidence: number): string {
  if (confidence >= 0.9) return "#2e7d32"; // green
  if (confidence >= 0.6) return "#ed6c02"; // amber
  return "#d32f2f"; // red
}

interface Props {
  result: UploadResponse;
}

/**
 * Result panel for one processed document: metadata chips, page images with
 * confidence-coloured OCR bounding boxes, and the extracted text.
 */
export default function OcrResult({ result }: Props) {
  const [pageIndex, setPageIndex] = useState(0);
  const [view, setView] = useState<"overlay" | "text">("overlay");
  const [boxesOn, setBoxesOn] = useState(true);
  // Natural pixel size of each rendered page image (for % box placement).
  const [sizes, setSizes] = useState<Record<number, { w: number; h: number }>>({});

  const page: OcrPage | undefined = result.ocr[pageIndex];
  const imagePath: string | undefined = result.pages[pageIndex];

  const stats = useMemo(() => {
    const words = result.ocr.flatMap((p) => p.words);
    const avg =
      words.length === 0
        ? 0
        : words.reduce((sum, w) => sum + w.confidence, 0) / words.length;
    return { wordCount: words.length, avg };
  }, [result]);

  if (!page) {
    return (
      <Paper variant="outlined" sx={{ p: 3 }}>
        <Typography color="text.secondary">No OCR output for this document.</Typography>
      </Paper>
    );
  }

  const size = sizes[page.page];

  return (
    <Paper variant="outlined" sx={{ mt: 3, overflow: "hidden" }}>
      {/* Metadata header */}
      <Box sx={{ p: 2, display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
        <Typography variant="subtitle1" sx={{ fontWeight: 600, mr: 1 }}>
          {result.filename}
        </Typography>
        <Chip size="small" color="primary" label={`engine: ${result.ocr_engine}`} />
        <Chip size="small" variant="outlined" label={`${result.page_count} page(s)`} />
        <Chip size="small" variant="outlined" label={`${stats.wordCount} segments`} />
        <Chip
          size="small"
          variant="outlined"
          label={`avg confidence ${(stats.avg * 100).toFixed(1)}%`}
        />
        <Chip size="small" color="success" label={result.status} />
        <Box sx={{ flexGrow: 1 }} />
        <Typography variant="caption" color="text.secondary">
          {result.id}
        </Typography>
      </Box>
      <Divider />

      <Box sx={{ display: "flex", flexDirection: { xs: "column", md: "row" } }}>
        {/* Left: page viewer / text */}
        <Box sx={{ flex: 1, minWidth: 0, p: 2 }}>
          <Box sx={{ display: "flex", justifyContent: "space-between", mb: 1 }}>
            <ToggleButtonGroup
              size="small"
              exclusive
              value={view}
              onChange={(_, v) => v && setView(v)}
            >
              <ToggleButton value="overlay">
                <ImageIcon fontSize="small" sx={{ mr: 0.5 }} /> Boxes
              </ToggleButton>
              <ToggleButton value="text">
                <TextSnippetOutlinedIcon fontSize="small" sx={{ mr: 0.5 }} /> Text
              </ToggleButton>
            </ToggleButtonGroup>
            {view === "overlay" && (
              <ToggleButtonGroup
                size="small"
                exclusive
                value={boxesOn ? "on" : "off"}
                onChange={(_, v) => v && setBoxesOn(v === "on")}
              >
                <ToggleButton value="on">Show boxes</ToggleButton>
                <ToggleButton value="off">Hide</ToggleButton>
              </ToggleButtonGroup>
            )}
          </Box>

          {view === "overlay" ? (
            <Box
              sx={{
                position: "relative",
                display: "inline-block",
                maxWidth: "100%",
                border: "1px solid",
                borderColor: "divider",
              }}
            >
              {imagePath && (
                <img
                  src={mediaUrl(imagePath)}
                  alt={`Page ${page.page}`}
                  style={{ maxWidth: "100%", height: "auto", display: "block" }}
                  onLoad={(e) =>
                    setSizes((prev) => ({
                      ...prev,
                      [page.page]: {
                        w: e.currentTarget.naturalWidth,
                        h: e.currentTarget.naturalHeight,
                      },
                    }))
                  }
                />
              )}
              {boxesOn &&
                size &&
                page.words.map((word, i) => {
                  const [x1, y1, x2, y2] = word.bbox;
                  return (
                    <Box
                      key={i}
                      title={`${word.text} · ${(word.confidence * 100).toFixed(1)}%`}
                      sx={{
                        position: "absolute",
                        left: `${(x1 / size.w) * 100}%`,
                        top: `${(y1 / size.h) * 100}%`,
                        width: `${((x2 - x1) / size.w) * 100}%`,
                        height: `${((y2 - y1) / size.h) * 100}%`,
                        border: "1.5px solid",
                        borderColor: confidenceColor(word.confidence),
                        backgroundColor: `${confidenceColor(word.confidence)}1a`,
                        borderRadius: "2px",
                      }}
                    />
                  );
                })}
            </Box>
          ) : (
            <Box
              component="pre"
              sx={{
                m: 0,
                p: 2,
                maxHeight: 480,
                overflow: "auto",
                bgcolor: "grey.50",
                border: "1px solid",
                borderColor: "divider",
                borderRadius: 1,
                fontSize: 13,
                whiteSpace: "pre-wrap",
                wordBreak: "break-word",
              }}
            >
              {page.text || "(no text recognized)"}
            </Box>
          )}

          {result.page_count > 1 && (
            <Tabs
              value={pageIndex}
              onChange={(_, v) => setPageIndex(v)}
              variant="scrollable"
              sx={{ mt: 1 }}
            >
              {result.ocr.map((p) => (
                <Tab key={p.page} label={`Page ${p.page}`} />
              ))}
            </Tabs>
          )}
        </Box>

        {/* Right: word/segment list for the current page */}
        <Divider orientation="vertical" flexItem sx={{ display: { xs: "none", md: "block" } }} />
        <Box
          sx={{
            width: { md: 280 },
            p: 2,
            maxHeight: 560,
            overflow: "auto",
            display: { xs: "none", md: "block" },
          }}
        >
          <Typography variant="subtitle2" gutterBottom>
            Segments (hover a box to highlight)
          </Typography>
          {page.words.length === 0 && (
            <Typography variant="body2" color="text.secondary">
              No text found on this page.
            </Typography>
          )}
          {page.words.map((word, i) => (
            <Box
              key={i}
              sx={{
                display: "flex",
                gap: 1,
                alignItems: "baseline",
                py: 0.5,
                borderBottom: "1px dashed",
                borderColor: "divider",
              }}
            >
              <Box
                sx={{
                  width: 10,
                  height: 10,
                  borderRadius: "50%",
                  bgcolor: confidenceColor(word.confidence),
                  flexShrink: 0,
                }}
              />
              <Typography variant="body2" sx={{ flex: 1, wordBreak: "break-word" }}>
                {word.text}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                {(word.confidence * 100).toFixed(0)}%
              </Typography>
            </Box>
          ))}
        </Box>
      </Box>

      <Divider />
      <Box sx={{ p: 1.5, display: "flex", gap: 1, alignItems: "center" }}>
        <Typography variant="caption" color="text.secondary">
          Box colours:
        </Typography>
        <Chip size="small" label="≥90%" sx={{ bgcolor: "#2e7d32", color: "white" }} />
        <Chip size="small" label="≥60%" sx={{ bgcolor: "#ed6c02", color: "white" }} />
        <Chip size="small" label="<60%" sx={{ bgcolor: "#d32f2f", color: "white" }} />
      </Box>
    </Paper>
  );
}
