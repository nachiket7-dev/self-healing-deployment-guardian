/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

export default defineConfig(({ mode }) => ({
  // GitHub Pages serves the site under the name of the repository.
  base: mode === "pages" ? "/self-healing-deployment-guardian/" : "/",
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: {
    port: 5173,
    fs: { allow: [".", "../apps"] }, // the answer sheet of the sample app, see src/lib/truth.ts
    // The FastAPI backend runs on :8000. Requests to /api go there during development.
    // /guardian goes to the online guardian on this computer: scripts/local_online.py.
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/guardian": { target: "http://127.0.0.1:8100", rewrite: (path) => path.replace(/^\/guardian/, "") },
    },
  },
  test: {
    include: ["src/**/*.test.{ts,tsx}"], // e2e/ belongs to Playwright
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
}));
