// Demo page: open /?run=<run id> after creating a run with POST /runs.
import { createElement as h, type ReactElement } from "react";
import { ApprovalCard } from "./ApprovalCard.ts";
import { postDecision } from "./approvals.ts";
import { EventTimeline } from "./EventTimeline.ts";
import { useRunEvents } from "./useRunEvents.ts";

export function App({ runId }: { runId: string }): ReactElement {
  const view = useRunEvents(runId);
  return h(
    "main",
    null,
    h("h1", null, `Run ${runId}`, view.status ? ` (${view.status})` : ""),
    ...view.openApprovals.map((request) =>
      h(ApprovalCard, {
        key: request.id,
        request,
        onDecide: (approved: boolean) => {
          void postDecision(runId, { request_id: request.id, approved });
        },
      }),
    ),
    h(EventTimeline, { events: view.events }),
  );
}
