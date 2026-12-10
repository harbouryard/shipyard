// Shows one paused tool call and takes the decision. An irreversible call
// needs a second, explicit confirmation. The server enforces it: the first
// Approve asks the server for a confirmation token (onRequestConfirmation) and
// runs nothing; "Confirm and send" sends the token back. The card's own step
// only guards against misclicks.
import type { ApprovalRequest } from "@shipyard/contracts";
import { createElement as h, type ReactElement, useState } from "react";

export type CardStep = "ask" | "confirm";

/** What pressing Approve does at this step: send it, or ask again first. */
export function onApprove(
  request: ApprovalRequest,
  step: CardStep,
): "send" | "confirm" {
  return request.risk_tier === "irreversible" && step === "ask"
    ? "confirm"
    : "send";
}

export interface ApprovalCardProps {
  request: ApprovalRequest;
  onDecide: (approved: boolean) => void;
  /** Asks the server to hold an irreversible approval for confirmation;
   * resolves true once it has issued a token. */
  onRequestConfirmation?: () => Promise<boolean>;
  initialStep?: CardStep;
}

export function ApprovalCard({
  request,
  onDecide,
  onRequestConfirmation,
  initialStep = "ask",
}: ApprovalCardProps): ReactElement {
  const [step, setStep] = useState<CardStep>(initialStep);
  const call = request.tool_call;
  const approve = () => {
    if (onApprove(request, step) === "send") return onDecide(true);
    if (!onRequestConfirmation) return setStep("confirm");
    void onRequestConfirmation().then((ok) => ok && setStep("confirm"));
  };
  return h(
    "section",
    {
      className: `approval-card tier-${request.risk_tier}`,
      "aria-label": `Approval needed: ${call.tool_name}`,
    },
    h("h3", null, `Approve ${call.tool_name}?`),
    h(
      "span",
      { className: "tier-badge" },
      request.risk_tier === "irreversible"
        ? "irreversible: cannot be undone"
        : request.risk_tier,
    ),
    h(
      "pre",
      { className: "arguments" },
      JSON.stringify(call.arguments, null, 2),
    ),
    step === "confirm"
      ? h(
          "p",
          { role: "alert" },
          "This cannot be undone. Press again to confirm.",
        )
      : null,
    h(
      "button",
      { type: "button", onClick: approve },
      step === "confirm" ? "Confirm and send" : "Approve",
    ),
    h("button", { type: "button", onClick: () => onDecide(false) }, "Reject"),
  );
}
