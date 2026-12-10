// Demo page: open /?run=<run id> after creating a run with POST /runs.
import { createElement as h, type ReactElement, useRef } from "react";
import { ApprovalCard } from "./ApprovalCard.ts";
import { postApproval, postDecision } from "./approvals.ts";
import { EventTimeline } from "./EventTimeline.ts";
import { useRunEvents } from "./useRunEvents.ts";

export function App({ runId }: { runId: string }): ReactElement {
  const view = useRunEvents(runId);
  // Confirmation tokens the server issued, by request id. The server checks
  // them; holding one here grants nothing by itself.
  const tokens = useRef(new Map<string, string>());
  return h(
    "main",
    null,
    h("h1", null, `Run ${runId}`, view.status ? ` (${view.status})` : ""),
    ...view.openApprovals.map((request) =>
      h(ApprovalCard, {
        key: request.id,
        request,
        onRequestConfirmation: async () => {
          const { accepted } = await postApproval(runId, {
            request_id: request.id,
            approved: true,
          });
          const token = accepted?.confirmation_token;
          if (token) tokens.current.set(request.id, token);
          return Boolean(token);
        },
        onDecide: (approved: boolean) => {
          const token = approved ? tokens.current.get(request.id) : undefined;
          void postDecision(runId, {
            request_id: request.id,
            approved,
            ...(token ? { confirmation_token: token } : {}),
          });
        },
      }),
    ),
    h(EventTimeline, { events: view.events }),
  );
}
