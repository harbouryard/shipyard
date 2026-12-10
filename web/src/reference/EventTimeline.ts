import type { AgentEvent } from "@shipyard/contracts";
import { createElement as h, type ReactElement } from "react";

export function describe(event: AgentEvent): string {
  switch (event.type) {
    case "assistant_message":
      return event.text;
    case "tool_call_started":
      return `call ${event.tool_call.tool_name}`;
    case "tool_result":
      return event.is_error ? "tool error" : "tool result";
    case "approval_requested":
      return `approval requested (${event.request.risk_tier})`;
    case "approval_decided":
      return `${event.decision.approved ? "approved" : "rejected"}${
        event.decided_by ? ` by ${event.decided_by}` : ""
      }`;
    case "run_finished":
      return `run ${event.status}`;
    default: {
      const unreachable: never = event;
      return unreachable;
    }
  }
}

export function EventTimeline({
  events,
}: {
  events: AgentEvent[];
}): ReactElement {
  return h(
    "ol",
    { className: "timeline" },
    ...events.map((e) =>
      h("li", { key: e.seq, "data-type": e.type }, describe(e)),
    ),
  );
}
