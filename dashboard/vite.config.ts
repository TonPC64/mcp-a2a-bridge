import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import { writeFileSync } from "node:fs";

export default defineConfig({
  // GitHub Pages serves the demo from /<repo>/; set VITE_BASE for that build.
  base: process.env.VITE_BASE ?? "/",
  plugins: [
    react(),
    {
      // The build empties dist/; keep the tracked placeholder (hatch needs the folder).
      name: "keep-dist-gitkeep",
      closeBundle: () => writeFileSync("dist/.gitkeep", ""),
    },
  ],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:9100",
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/setupTests.ts",
  },
});
