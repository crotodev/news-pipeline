import type { ReactNode } from "react";
import { formatInstant } from "../lib/filters";
export type ObservationState =
  | "loading"
  | "error"
  | "stale"
  | "empty"
  | "disconnected"
  | "insufficient-history"
  | "unavailable";
const messages: Record<ObservationState, [string, string]> = {
  loading: ["Loading observations", "Waiting for the live service."],
  error: [
    "Could not load observations",
    "The request failed. No replacement data is shown.",
  ],
  stale: [
    "Observations are stale",
    "The last known observations may no longer describe the current pipeline.",
  ],
  empty: [
    "No observations in this window",
    "Try a different time range or source.",
  ],
  disconnected: ["Service disconnected", "The live connection is unavailable."],
  "insufficient-history": [
    "More history is needed",
    "There are not enough observations for this comparison.",
  ],
  unavailable: [
    "Capability unavailable",
    "This view is not available in the current release.",
  ],
};
export function DataState({
  state,
  observedAt,
  timezone = "UTC",
  detail,
  children,
  onRetry,
}: {
  state: ObservationState;
  observedAt: string | null;
  timezone?: string;
  detail?: string;
  children?: ReactNode;
  onRetry?: () => void;
}) {
  const [title, description] = messages[state];
  const age = observedAt
    ? Math.max(0, Math.floor((Date.now() - Date.parse(observedAt)) / 60000))
    : null;
  return (
    <section
      className={"data-state state-" + state}
      data-testid="data-state"
      data-state={state}
      role={state === "error" ? "alert" : "status"}
      aria-busy={state === "loading"}
    >
      <span className="state-symbol" aria-hidden="true">
        {state === "loading" ? "◌" : state === "error" ? "!" : "—"}
      </span>
      <div>
        <h3>{title}</h3>
        <p>{detail || description}</p>
        <p className="observation">
          {observedAt ? (
            <>
              <time dateTime={observedAt}>
                {formatInstant(observedAt, timezone)}
              </time>{" "}
              · {age} min old · {timezone}
            </>
          ) : (
            "Observation time unknown"
          )}
        </p>
        {onRetry && <button onClick={onRetry}>Try again</button>}
        {children}
      </div>
    </section>
  );
}
