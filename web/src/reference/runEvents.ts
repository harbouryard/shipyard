// The pure core of useRunEvents: fold AgentEvents into what the UI shows.
// Orders and dedupes by seq, so replays and reconnects are harmless, and
// closes an approval card in every tab once any tab's decision lands.
import type {
  AgentEvent,
  ApprovalRequest,
  RunStatus,
  ToolCall,
} from "@shipyard/contracts";

export interface ToolCallView {
  call: ToolCall;
  result?: { output: unknown; isError: boolean };
}

export interface RunView {
  runId: string;
  lastSeq: number;
  events: AgentEvent[];
  toolCalls: ToolCallView[];
  openApprovals: ApprovalRequest[];
  decided: Record<string, boolean>;
  status?: RunStatus;
}

export function emptyRun(runId: string): RunView {
  return {
    runId,
    lastSeq: -1,
    events: [],
    toolCalls: [],
    openApprovals: [],
    decided: {},
  };
}

export function reduce(view: RunView, event: AgentEvent): RunView {
  if (event.run_id !== view.runId || event.seq <= view.lastSeq) return view;
  const next: RunView = {
    ...view,
    lastSeq: event.seq,
    events: [...view.events, event],
  };
  switch (event.type) {
    case "tool_call_started":
      next.toolCalls = [...view.toolCalls, { call: event.tool_call }];
      break;
    case "tool_result":
      next.toolCalls = view.toolCalls.map((t) =>
        t.call.id === event.tool_call_id
          ? { ...t, result: { output: event.output, isError: event.is_error } }
          : t,
      );
      break;
    case "approval_requested":
      next.openApprovals = [...view.openApprovals, event.request];
      break;
    case "approval_decided":
      next.openApprovals = view.openApprovals.filter(
        (r) => r.id !== event.decision.request_id,
      );
      next.decided = {
        ...view.decided,
        [event.decision.request_id]: event.decision.approved,
      };
      break;
    case "run_finished":
      next.status = event.status;
      break;
    case "assistant_message":
      break;
    default: {
      const unreachable: never = event;
      return unreachable;
    }
  }
  return next;
}
