// pnpm --filter @shipyard/web dev:reference, with the agent on :8765.
//
// Development identity: every route but /healthz needs a bearer token (D-2),
// and EventSource cannot send headers, so the proxy adds the approver's token
// from SHIPYARD_DEV_TOKEN (one of the agent's SHIPYARD_REFERENCE_DEV_TOKENS).
// The browser never sees it. Unset, the agent answers 401.
import { defineConfig } from "vite";

const devToken = process.env.SHIPYARD_DEV_TOKEN;

export default defineConfig({
  root: import.meta.dirname,
  server: {
    proxy: {
      "/runs": {
        target: "http://127.0.0.1:8765",
        headers: devToken ? { Authorization: `Bearer ${devToken}` } : {},
      },
    },
  },
});
