import { createElement as h } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App.ts";

const runId = new URLSearchParams(location.search).get("run");
const root = document.getElementById("root");
if (root) {
  createRoot(root).render(
    runId
      ? h(App, { runId })
      : h("p", null, "Open this page with ?run=<run id>."),
  );
}
