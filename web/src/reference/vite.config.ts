// pnpm --filter @shipyard/web dev:reference, with the agent on :8765.
import { defineConfig } from "vite";

export default defineConfig({
  root: import.meta.dirname,
  server: {
    proxy: { "/runs": "http://127.0.0.1:8765" },
  },
});
