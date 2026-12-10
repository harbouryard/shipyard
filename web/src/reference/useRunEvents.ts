// Subscribes to a run's AgentEvent stream (SSE). EventSource reconnects on its
// own and sends Last-Event-ID, which the server resumes from; reduce() drops
// anything already seen.
import type { AgentEvent } from "@shipyard/contracts";
import { useEffect, useState } from "react";
import { emptyRun, type RunView, reduce } from "./runEvents.ts";

export function useRunEvents(runId: string, base = ""): RunView {
  const [view, setView] = useState(() => emptyRun(runId));
  useEffect(() => {
    setView(emptyRun(runId));
    const source = new EventSource(`${base}/runs/${runId}/events`);
    source.onmessage = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as AgentEvent;
      setView((v) => reduce(v, event));
      if (event.type === "run_finished") source.close();
    };
    return () => source.close();
  }, [runId, base]);
  return view;
}
