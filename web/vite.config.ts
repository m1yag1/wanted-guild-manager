/// <reference types="vitest/config" />
import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The app serves the built page at /builder; in dev, /api goes to `litestar run`.
export default defineConfig({
  base: "/builder/",
  // Into the Python package, so the wheel carries the page (see pyproject.toml).
  build: { outDir: "../src/wgm/web", emptyOutDir: true },
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "./src") } },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    coverage: {
      provider: "v8",
      include: [
        "src/board/logic.ts",
        "src/api/fakeApi.ts",
        "src/api/httpApi.ts",
        "src/api/start.ts",
      ],
      thresholds: { lines: 100, statements: 100, functions: 100, branches: 100 },
    },
  },
});
