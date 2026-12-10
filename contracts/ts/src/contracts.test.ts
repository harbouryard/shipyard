// Type-level checks for the ADR 0004 follow-ups. `tsc` (make verify, type
// check stage) fails if the generated types lose these properties; the
// runtime asserts only keep node --test honest. Data is synthetic (ADR 0005).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { AgentEvent, RunRecord, ToolCall } from "./index.ts";
import type { ApprovalDecision } from "./input.ts";

function describe(event: AgentEvent): string {
  switch (event.type) {
    case "assistant_message":
      return event.text;
    case "tool_call_started":
      return event.tool_call.tool_name;
    case "tool_result":
      return event.is_error ? "error" : "ok";
    case "approval_requested":
      return event.request.risk_tier;
    case "approval_decided":
      return String(event.decision.approved);
    case "run_finished":
      return event.status;
    default: {
      const unreachable: never = event;
      return unreachable;
    }
  }
}

test("AgentEvent narrows on type", () => {
  const call: ToolCall = {
    id: "call_1",
    tool_name: "lookup_order",
    arguments: { record_id: "REC-0001" },
  };
  const record: RunRecord = {
    id: "run_1",
    status: "succeeded",
    events: [
      { run_id: "run_1", seq: 0, type: "tool_call_started", tool_call: call },
      { run_id: "run_1", seq: 1, type: "run_finished", status: "succeeded" },
    ],
  };
  assert.deepEqual(record.events.map(describe), ["lookup_order", "succeeded"]);
});

test("required fields stay required", () => {
  // @ts-expect-error approved has no default, so it must be present
  const partial: ApprovalDecision = { request_id: "apr_1" };
  assert.equal(partial.request_id, "apr_1");
});
