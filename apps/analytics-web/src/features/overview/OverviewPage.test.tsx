import { it, expect, vi } from "vitest";
import { screen, waitFor, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mountOperations } from "../operations/testFixtures";
import { OverviewPage } from "./OverviewPage";
it("renders authenticated operational evidence and drill-down", async () => {
  const fetcher = mountOperations(<OverviewPage />, "/overview");
  expect(
    await screen.findByText(/Incident capability is unavailable/),
  ).toBeVisible();
  expect(await screen.findByText("batch.failed")).toBeVisible();
});

it("retains failures, observation time and unknown metrics after polling disconnects", async () => {
  let disconnected = false;
  mountOperations(<OverviewPage />, "/overview", (url) =>
    url.includes("/operations/") && disconnected
      ? new Response(
          JSON.stringify({
            detail: "Metrics path unavailable",
            request_id: "outage-r",
          }),
          { status: 503 },
        )
      : undefined,
  );
  await screen.findByText("batch.failed");
  await userEvent.click(
    screen.getByRole("button", { name: "Pause live updates" }),
  );
  expect(screen.getByText(/Paused .* As of/)).toBeVisible();
  disconnected = true;
  await userEvent.click(
    screen.getByRole("button", { name: "Resume live updates" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent("outage-r");
  expect(screen.getByText("batch.failed")).toBeVisible();
  expect(screen.getAllByText("Unknown")).toHaveLength(2);
  expect(screen.getByText(/collector stale/)).toBeVisible();
});
it("cancels active requests when the document becomes hidden", async () => {
  const fetcher = mountOperations(<OverviewPage />);
  await screen.findByText("batch.failed");
  vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
  act(() => document.dispatchEvent(new Event("visibilitychange")));
  expect(screen.getByText(/Hidden .* polling suspended/)).toBeVisible();
  vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
  act(() => document.dispatchEvent(new Event("visibilitychange")));
  await waitFor(() =>
    expect(
      fetcher.mock.calls.filter(([url]) =>
        String(url).includes("/operations/overview"),
      ).length,
    ).toBeGreaterThan(1),
  );
});

it("aborts a pending poll when hidden while retaining the last evidence", async () => {
  let pending = false,
    signal: AbortSignal | undefined;
  mountOperations(<OverviewPage />, "/overview", (url, options) => {
    if (!pending || !url.includes("/operations/")) return;
    signal = options?.signal as AbortSignal;
    return new Promise<Response>((_resolve, reject) =>
      signal?.addEventListener("abort", () =>
        reject(new DOMException("Aborted", "AbortError")),
      ),
    );
  });
  await screen.findByText("batch.failed");
  await userEvent.click(
    screen.getByRole("button", { name: "Pause live updates" }),
  );
  pending = true;
  await userEvent.click(
    screen.getByRole("button", { name: "Resume live updates" }),
  );
  await waitFor(() => expect(signal).toBeDefined());
  vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
  act(() => document.dispatchEvent(new Event("visibilitychange")));
  await waitFor(() => expect(signal?.aborted).toBe(true));
  expect(screen.getByText("batch.failed")).toBeVisible();
});
