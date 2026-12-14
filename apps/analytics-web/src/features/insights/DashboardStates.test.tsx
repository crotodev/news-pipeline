import { vi, it, expect } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { AppProviders } from "../../app/providers";
import { ApiClient } from "../../lib/api";
import { ContentDashboard } from "./ContentDashboard";
vi.mock("../../components/charts/Chart", () => ({
  Chart: ({ title }: { title: string }) => <p>{title} adapter</p>,
}));
const coverage = {
  status: "unknown",
  provenance: "partial",
  receipt_links: "unknown",
  partitions: [],
  truncated: false,
};
function Location() {
  return <output data-testid="location">{useLocation().search}</output>;
}
function mount(
  search = "?range=24h&source=alpha&q=Climate&timezone=UTC&compare=previous",
) {
  let mode: "ok" | "failed" | "pending" = "ok";
  let active: AbortSignal | undefined;
  const fetcher = vi.fn(
    async (input: RequestInfo | URL, options?: RequestInit) => {
      const path = String(input);
      if (path.endsWith("/me"))
        return new Response(
          JSON.stringify({
            request_id: "r",
            csrf_token: "private-csrf",
            user: { id: "u", email: "reader@example.test", role: "viewer" },
            permissions: ["read"],
            timezone: "UTC",
          }),
        );
      if (path.endsWith("/catalog"))
        return new Response(
          JSON.stringify({
            request_id: "r",
            metrics: ["count", "lexical_terms", "field_completeness"].map(
              (id) => ({
                id,
                operator: id === "count" ? "count" : "frequency",
                dimensions:
                  id === "count"
                    ? ["source", "time", "category", "sentiment"]
                    : id === "field_completeness"
                      ? ["source"]
                      : ["none"],
                unit: "rows",
                denominator: "All filtered rows",
              }),
            ),
            lexical_policy: { max_title_characters: 512 },
            limits: { max_window_days: 366, lexical_max_rows: 10000 },
          }),
        );
      if (mode === "failed")
        return new Response(
          JSON.stringify({ detail: "Query timed out", request_id: "failure" }),
          { status: 503 },
        );
      if (mode === "pending") {
        active = options?.signal ?? undefined;
        return new Promise<Response>((_resolve, reject) =>
          active?.addEventListener("abort", () =>
            reject(new DOMException("Aborted", "AbortError")),
          ),
        );
      }
      const spec = JSON.parse(String(options?.body));
      return new Response(
        JSON.stringify({
          request_id: "r",
          as_of: "2026-10-01T12:00:00Z",
          observed_at: null,
          coverage,
          warnings: [],
          spec,
          selected_model_versions: [],
          periods: [
            {
              period: "current",
              from: spec.filters.from,
              to: spec.filters.to,
              state: "ok",
              sample_count: 2,
              eligible_count: 2,
              coverage,
              points: [],
            },
            {
              period: "prior",
              from: spec.filters.from,
              to: spec.filters.to,
              state: "insufficient_history",
              sample_count: 0,
              eligible_count: 0,
              coverage,
              points: [],
            },
          ],
        }),
      );
    },
  );
  render(
    <MemoryRouter initialEntries={["/dashboards" + search]}>
      <AppProviders client={new ApiClient(fetcher)}>
        <ContentDashboard />
        <Location />
      </AppProviders>
    </MemoryRouter>,
  );
  return {
    fetcher,
    mode: (next: typeof mode) => {
      mode = next;
    },
    signal: () => active,
  };
}
it("clears and undoes exact filters, sends canonical analytics CSRF and preserves comparison", async () => {
  const state = mount();
  await screen.findByText("Article volume adapter");
  const call = state.fetcher.mock.calls.find(([path]) =>
    String(path).endsWith("/query"),
  )!;
  const body = JSON.parse(String(call[1]?.body));
  expect(body.filters).toMatchObject({
    sources: ["alpha"],
    q: "Climate",
    time_basis: "scraped",
  });
  expect(body.comparison).toBe("previous_period");
  expect((call[1]?.headers as Headers).get("X-CSRF-Token")).toBe(
    "private-csrf",
  );
  const original = screen.getByTestId("location").textContent;
  await userEvent.click(
    screen.getByRole("button", { name: "Clear chart filters" }),
  );
  expect(screen.getByTestId("location")).not.toHaveTextContent("Climate");
  expect(screen.getByTestId("location")).toHaveTextContent("timezone=UTC");
  await userEvent.click(
    screen.getByRole("button", { name: "Undo clear filters" }),
  );
  expect(screen.getByTestId("location").textContent).toBe(original);
  expect(screen.getAllByText("More history is needed")).toHaveLength(4);
});
it("cancels in-flight refresh on pause while retaining visible as-of and observations", async () => {
  const state = mount();
  await screen.findByText("Article volume adapter");
  state.mode("pending");
  await userEvent.click(
    screen.getByRole("button", { name: "Refresh Article volume" }),
  );
  await waitFor(() => expect(state.signal()).toBeDefined());
  await userEvent.click(
    screen.getByRole("button", { name: "Pause live updates" }),
  );
  await waitFor(() => expect(state.signal()?.aborted).toBe(true));
  expect(screen.getByText("Article volume adapter")).toBeVisible();
  expect(
    screen.getAllByText(/2 observed · 2 eligible · coverage unknown/),
  ).toHaveLength(4);
});
it("retains last evidence after failed refresh and surfaces the typed request problem", async () => {
  const state = mount();
  await screen.findByText("Article volume adapter");
  state.mode("failed");
  await userEvent.click(
    screen.getByRole("button", { name: "Refresh Article volume" }),
  );
  expect(
    (await screen.findAllByText("Observations are stale"))[0],
  ).toBeVisible();
  expect(
    screen.getAllByText(/Query timed out.*request failure/)[0],
  ).toBeVisible();
  expect(screen.getByText("Article volume adapter")).toBeVisible();
});

it("names the selected completeness field in its definition tooltip", async () => {
  mount("?range=24h&view=sources");
  await screen.findByText("Source completeness adapter");
  expect(
    screen.getByText("All filtered rows Field: sentiment_label."),
  ).toBeInTheDocument();
});

it("refreshes all panels with one exact window across an hourly boundary", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  try {
    vi.setSystemTime(new Date("2026-10-17T12:59:59Z"));
    const state = mount();
    await screen.findByText("Article volume adapter");
    const requests = () =>
      state.fetcher.mock.calls
        .filter(([p]) => String(p).endsWith("/query"))
        .map(([, o]) => JSON.parse(String(o?.body)));
    expect(new Set(requests().map((r) => r.filters.to))).toEqual(
      new Set(["2026-10-17T12:59:59.000Z"]),
    );
    state.fetcher.mockClear();
    vi.setSystemTime(new Date("2026-10-17T13:00:01Z"));
    await userEvent.click(
      screen.getByRole("button", { name: "Refresh Article volume" }),
    );
    await waitFor(() => expect(requests()).toHaveLength(4));
    expect(new Set(requests().map((r) => r.filters.to))).toEqual(
      new Set(["2026-10-17T13:00:01.000Z"]),
    );
  } finally {
    vi.useRealTimers();
  }
});
