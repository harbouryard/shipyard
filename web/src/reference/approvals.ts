// Sends a human's decision. The request type comes from the validation-mode
// contract, because this is what the API accepts; the answer's type from the
// serialization-mode contract, because the API sends it (ADR 0007).
//
// The browser holds no credentials: in development the Vite proxy adds the
// approver's Authorization header (vite.config.ts), and the server stamps who
// decided and when.
import type { ApprovalAccepted } from "@shipyard/contracts";
import type { ApprovalDecision } from "@shipyard/contracts/input";

export async function postDecision(
  runId: string,
  decision: ApprovalDecision,
  base = "",
  fetchImpl: typeof fetch = fetch,
): Promise<number> {
  return (await postApproval(runId, decision, base, fetchImpl)).status;
}

/** Like postDecision, but also returns the server's answer when it took the
 * decision. For an irreversible approval that answer carries the
 * confirmation token the approver sends back to confirm; nothing has run yet. */
export async function postApproval(
  runId: string,
  decision: ApprovalDecision,
  base = "",
  fetchImpl: typeof fetch = fetch,
): Promise<{ status: number; accepted: ApprovalAccepted | null }> {
  const response = await fetchImpl(`${base}/runs/${runId}/approvals`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(decision),
  });
  const accepted =
    response.status === 202 && response.body !== null
      ? ((await response.json()) as ApprovalAccepted)
      : null;
  return { status: response.status, accepted };
}
