import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server on 5173; backend runs on 8000 (see README).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
  },
});
