// Reducer and ApprovalCard over a contract-typed stream (synthetic, ADR 0005).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { AgentEvent, ApprovalRequest } from "@shipyard/contracts";
import { createElement as h } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { ApprovalCard, onApprove } from "./ApprovalCard.ts";
import { postDecision } from "./approvals.ts";
import { emptyRun, reduce } from "./runEvents.ts";

const RUN = "run_web";
const request: ApprovalRequest = {
  id: "apr_c2",
  risk_tier: "irreversible",
  tool_call: {
    id: "c2",
    tool_name: "send_notice",
    arguments: { recipients: ["ops@example.test"], subject: "s", body: "b" },
  },
};
const stream: AgentEvent[] = [
  {
    run_id: RUN,
    seq: 0,
    type: "tool_call_started",
    tool_call: {
      id: "c1",
      tool_name: "lookup_document",
      arguments: { doc_id: "doc-002" },
    },
  },
  {
    run_id: RUN,
    seq: 1,
    type: "tool_result",
    tool_call_id: "c1",
    output: { text: "…" },
    is_error: false,
  },
  {
    run_id: RUN,
    seq: 2,
    type: "tool_call_started",
    tool_call: request.tool_call,
  },
  { run_id: RUN, seq: 3, type: "approval_requested", request },
];
const decided: AgentEvent[] = [
  {
    run_id: RUN,
    seq: 4,
    type: "approval_decided",
    decision: {
      request_id: "apr_c2",
      approved: true,
      confirmation_token: null,
    },
    decided_by: "dev-approver",
    decided_at: "2026-12-10T09:00:00Z",
    confirmed_at: "2026-12-10T09:00:05Z",
  },
  {
    run_id: RUN,
    seq: 5,
    type: "tool_result",
    tool_call_id: "c2",
    output: { delivered: true },
    is_error: false,
  },
  { run_id: RUN, seq: 6, type: "run_finished", status: "succeeded" },
];

const fold = (events: AgentEvent[], start = emptyRun(RUN)) =>
  events.reduce(reduce, start);

test("approval_requested opens a card; approval_decided closes it", () => {
  const paused = fold(stream);
  assert.deepEqual(
    paused.openApprovals.map((r) => r.id),
    ["apr_c2"],
  );
  const done = fold(decided, paused);
  assert.deepEqual(done.openApprovals, []);
  assert.equal(done.decided.apr_c2, true);
  assert.equal(done.status, "succeeded");
  assert.deepEqual(
    done.toolCalls.map((t) => t.result?.isError),
    [false, false],
  );
});

test("a replay after reconnect is deduped by seq", () => {
  const once = fold(stream);
  const replayed = fold(stream, once);
  assert.equal(replayed, once);
  assert.equal(fold([...stream, ...stream]).events.length, stream.length);
});

test("events for another run are ignored", () => {
  const other = { ...stream[0], run_id: "run_other" } as AgentEvent;
  assert.equal(fold([other]).events.length, 0);
});

test("irreversible approval needs a second confirmation", () => {
  assert.equal(onApprove(request, "ask"), "confirm");
  assert.equal(onApprove(request, "confirm"), "send");
  assert.equal(onApprove({ ...request, risk_tier: "write" }, "ask"), "send");
});

test("ApprovalCard shows the call, its tier and the confirm step", () => {
  const ask = renderToStaticMarkup(
    h(ApprovalCard, { request, onDecide: () => {} }),
  );
  assert.match(ask, /Approve send_notice\?/);
  assert.match(ask, /irreversible: cannot be undone/);
  assert.match(ask, /ops@example\.test/);
  assert.match(ask, />Approve</);
  const confirm = renderToStaticMarkup(
    h(ApprovalCard, { request, onDecide: () => {}, initialStep: "confirm" }),
  );
  assert.match(confirm, /Confirm and send/);
  assert.match(confirm, /cannot be undone\. Press again/);
});

test("postDecision sends an ApprovalDecision", async () => {
  let sent: { url: string; body: unknown } | undefined;
  const fake = (async (url: string, init: RequestInit) => {
    sent = { url, body: JSON.parse(String(init.body)) };
    return new Response(null, { status: 202 });
  }) as typeof fetch;
  const status = await postDecision(
    RUN,
    { request_id: "apr_c2", approved: false },
    "",
    fake,
  );
  assert.equal(status, 202);
  assert.deepEqual(sent, {
    url: `/runs/${RUN}/approvals`,
    body: { request_id: "apr_c2", approved: false },
  });
});
