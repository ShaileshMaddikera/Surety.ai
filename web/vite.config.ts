import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// No dev-server proxy here on purpose: Vite's proxy buffers long-lived SSE
// responses (each round can take 15-45s against a real model), so the app
// talks to the API directly via CORS instead (see web/src/api.ts).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
  },
});
