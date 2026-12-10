// Sends a human's decision. The type comes from the validation-mode contract,
// because this is what the API accepts (ADR 0007).
import type { ApprovalDecision } from "@shipyard/contracts/input";

export async function postDecision(
  runId: string,
  decision: ApprovalDecision,
  base = "",
  fetchImpl: typeof fetch = fetch,
): Promise<number> {
  const response = await fetchImpl(`${base}/runs/${runId}/approvals`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(decision),
  });
  return response.status;
}
