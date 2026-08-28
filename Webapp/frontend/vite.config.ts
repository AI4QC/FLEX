import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Port is overridable because 8000 is a common default and may already be taken
// on a developer's machine.
const apiTarget = process.env.FLEX_API_TARGET ?? "http://127.0.0.1:8000";

// GitHub Pages serves a project site under /<repo>/, so the built asset URLs have
// to carry that prefix or every script and stylesheet 404s. Left at "/" for local
// builds and for a custom domain, where the site sits at the root.
const base = process.env.VITE_BASE_PATH ?? "/";

export default defineConfig({
  base,
  plugins: [react()],
  server: {
    port: 5173,
    // Proxy so the browser talks to one origin in development and the API's
    // CORS allowlist stays short.
    proxy: {
      "/api": {
        target: apiTarget,
        changeOrigin: true,
      },
    },
  },
});
