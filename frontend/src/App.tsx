import { Link as RouterLink, NavLink, Route, Routes } from "react-router-dom";
import {
  AppBar,
  Box,
  Chip,
  Container,
  Link,
  Toolbar,
  Tooltip,
  Typography,
} from "@mui/material";
import DescriptionOutlinedIcon from "@mui/icons-material/DescriptionOutlined";
import UploadFileIcon from "@mui/icons-material/UploadFile";
import TableRowsIcon from "@mui/icons-material/TableRows";
import { useEffect, useState } from "react";
import { api, HealthResponse } from "./api/client";
import UploadPage from "./pages/UploadPage";
import RecordsPage from "./pages/RecordsPage";
import ReviewPage from "./pages/ReviewPage";

function HealthBadge() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let alive = true;
    api
      .get<HealthResponse>("/health")
      .then((h) => alive && (setHealth(h), setError(false)))
      .catch(() => alive && setError(true));
    return () => {
      alive = false;
    };
  }, []);

  if (error) return <Chip size="small" color="error" label="API offline" />;
  if (!health) return <Chip size="small" variant="outlined" label="Checking…" />;
  return (
    <Tooltip title={`Database: ${health.database} · v${health.version}`}>
      <Chip
        size="small"
        color={health.status === "ok" ? "success" : "warning"}
        label={health.status === "ok" ? "API healthy" : "API degraded"}
      />
    </Tooltip>
  );
}

export default function App() {
  return (
    <Box sx={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      <AppBar position="static" elevation={0}>
        <Toolbar sx={{ gap: 2 }}>
          <DescriptionOutlinedIcon />
          <Typography variant="h6" component="div" sx={{ flexGrow: 0 }}>
            <Link component={RouterLink} to="/" color="inherit" underline="none">
              IDP
            </Link>
          </Typography>
          <Typography variant="body2" sx={{ display: { xs: "none", sm: "block" }, opacity: 0.85 }}>
            Intelligent Document Processing
          </Typography>
          <Box sx={{ flexGrow: 1 }} />
          <Box sx={{ display: "flex", gap: 2, alignItems: "center" }}>
            <Link
              component={NavLink}
              to="/"
              color="inherit"
              underline="none"
              sx={{ display: "flex", gap: 0.5, alignItems: "center", opacity: 0.9 }}
            >
              <UploadFileIcon fontSize="small" /> Upload
            </Link>
            <Link
              component={NavLink}
              to="/records"
              color="inherit"
              underline="none"
              sx={{ display: "flex", gap: 0.5, alignItems: "center", opacity: 0.9 }}
            >
              <TableRowsIcon fontSize="small" /> Records
            </Link>
            <HealthBadge />
          </Box>
        </Toolbar>
      </AppBar>

      <Container maxWidth="lg" sx={{ py: 4, flexGrow: 1 }}>
        <Routes>
          <Route path="/" element={<UploadPage />} />
          <Route path="/records" element={<RecordsPage />} />
          <Route path="/records/:id" element={<ReviewPage />} />
        </Routes>
      </Container>

      <Box component="footer" sx={{ py: 2, textAlign: "center" }}>
        <Typography variant="caption" color="text.secondary">
          College project · Computer Engineering · English documents only
        </Typography>
      </Box>
    </Box>
  );
}
