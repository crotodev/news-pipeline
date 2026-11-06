import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { AppProviders } from "../../app/providers";
import {
  ApiClient,
  type AnalyticsCatalog,
  type AnalyticsQuery,
} from "../../lib/api";
import { DashboardsPage } from "./DashboardsPage";
import { DashboardEditor } from "./DashboardEditor";
import { WidgetQueryEditor, validateWidget } from "./WidgetQueryEditor";
import {
  runDashboardQueries,
  canonicalQuery,
  resolveDashboardQueries,
} from "./WidgetGrid";
import { dashboardTemplate, widgetQuery } from "./WidgetPicker";
import type { DashboardItem } from "../workspace/workspaceApi";
vi.mock("../../components/charts/Chart", () => ({
  Chart: () => <p>Chart adapter</p>,
}));
const catalog = {
  metrics: [
    {
      id: "count",
      operator: "count",
      dimensions: ["none", "source", "category", "sentiment", "time"],
      fields: [],
      denominator: "All filtered rows",
      unit: "rows",
    },
    {
      id: "confidence_histogram",
      operator: "histogram",
      dimensions: ["none"],
      fields: ["sentiment_score", "category_score"],
      denominator: "Scored rows",
      unit: "rows",
    },
    {
      id: "field_completeness",
      operator: "proportion",
      dimensions: ["none", "source"],
      fields: ["title", "author"],
      denominator: "Filtered rows",
      unit: "proportion",
    },
    {
      id: "sentiment_proportion",
      operator: "proportion",
      dimensions: ["none", "source"],
      fields: [],
      requires_label: true,
      denominator: "Filtered rows",
      unit: "proportion",
    },
  ],
  limits: {
    max_top_n: 50,
    max_bins: 20,
    max_window_days: 366,
    max_cohort_predicates: 8,
  },
  lexical_policy: {},
} as unknown as AnalyticsCatalog;
function mount(item?: DashboardItem, mode = "ok", page = false) {
  let releaseMutation: (() => void) | undefined;
  let current = item;
  const calls: { path: string; options: RequestInit }[] = [];
  const fetcher = vi.fn(
    async (input: RequestInfo | URL, options: RequestInit = {}) => {
      const path = String(input);
      calls.push({ path, options });
      let body: unknown = {
        items: [],
        request_id: "r",
        next_cursor: null,
        refresh_required: false,
      };
      let status = 200;
      if (path.endsWith("/me"))
        body = {
          user: { id: "owner", role: "analyst" },
          permissions: ["read", "analyze"],
          csrf_token: "csrf",
          timezone: "UTC",
        };
      else if (path.endsWith("/analytics/catalog")) body = catalog;
      else if (path.includes("/dashboards?") && !options.method)
        body = {
          items: current ? [current] : [],
          request_id: "r",
          next_cursor: null,
          refresh_required: false,
        };
      else if (path.endsWith("/analytics/query")) {
        const spec = JSON.parse(String(options.body));
        body = {
          request_id: "r",
          as_of: "2026-11-05T00:00:00Z",
          observed_at: null,
          coverage: {
            status: "unknown",
            provenance: "partial",
            receipt_links: "unknown",
          },
          warnings: [],
          spec,
          selected_model_versions: [],
          periods: [],
        };
      } else if (path.includes("/revisions"))
        body = {
          items: current
            ? [
                {
                  id: "r1",
                  version: 1,
                  document: dashboardTemplate("content"),
                  is_current_published: true,
                },
                {
                  id: "r2",
                  version: 2,
                  document: current.document,
                  is_current_published: false,
                },
              ]
            : [],
          next_cursor: null,
          refresh_required: false,
        };
      else if (options.method === "POST" || options.method === "PUT") {
        if (mode === "deferred")
          await new Promise<void>((resolve) => (releaseMutation = resolve));
        if (mode === "conflict" && options.method === "PUT") {
          status = 409;
          body = { detail: "Resource changed", request_id: "conflict" };
        } else {
          const spec = options.body
            ? JSON.parse(String(options.body))
            : current;
          current = {
            ...spec,
            id: path.endsWith("/clone") ? "clone" : "saved",
            owner_id: "owner",
            version: (current?.version || 0) + 1,
            draft_revision_id: "r2",
            published_revision_id: path.endsWith("/publish") ? "r2" : null,
            document_state: "draft",
            created_at: "2026-11-01T00:00:00Z",
            updated_at: "2026-11-01T00:00:00Z",
          };
          body = { item: current, request_id: "r" };
        }
      } else body = { item: current, request_id: "r" };
      return new Response(JSON.stringify(body), { status });
    },
  );
  render(
    <MemoryRouter
      initialEntries={page ? ["/dashboards?dashboard=saved"] : undefined}
    >
      <AppProviders client={new ApiClient(fetcher)}>
        {page ? (
          <DashboardsPage />
        ) : (
          <DashboardEditor
            item={item ?? null}
            catalog={catalog}
            onSaved={() => {}}
          />
        )}
      </AppProviders>
    </MemoryRouter>,
  );
  return { calls, current: () => current, release: () => releaseMutation?.() };
}
const saved = (): DashboardItem => ({
  id: "saved",
  owner_id: "owner",
  version: 1,
  title: "Desk",
  visibility: "private",
  document: dashboardTemplate("content"),
  document_state: "draft",
  draft_revision_id: "r1",
  published_revision_id: null,
  created_at: "2026-11-01T00:00:00Z",
  updated_at: "2026-11-01T00:00:00Z",
});
describe("dashboard editor", () => {
  it("chooses a template, adds/removes widgets and performs keyboard layout changes", async () => {
    mount();
    await screen.findByRole("button", { name: "Use content template" });
    await userEvent.click(
      screen.getByRole("button", { name: "Use content template" }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Add widget" }));
    expect(screen.getByText("4 / 24 widgets")).toBeVisible();
    const widget = screen.getAllByRole("region", { name: /Widget:/ })[0];
    const right = within(widget).getByRole("button", { name: "Move right" });
    right.focus();
    await userEvent.keyboard("{Enter}");
    expect(widget).toHaveAttribute("data-x", "1");
    await userEvent.click(
      within(widget).getByRole("button", { name: "Narrower" }),
    );
    expect(widget).toHaveAttribute("data-width", "5");
    await userEvent.click(
      within(widget).getByRole("button", { name: "Move later" }),
    );
    expect(
      screen.getAllByRole("region", { name: /Widget:/ })[1],
    ).toHaveAttribute("data-x", "6");
    await userEvent.click(
      within(widget).getByRole("button", { name: "Remove widget" }),
    );
    expect(screen.getByText("3 / 24 widgets")).toBeVisible();
  });
  it("caps widgets at 24 and warns before discarding unsaved changes", async () => {
    const item = saved();
    item.document.widgets = Array.from({ length: 24 }, (_, i) => ({
      ...item.document.widgets![0],
      id: `w${i}`,
    }));
    mount(item);
    await screen.findByRole("button", { name: "Add widget" });
    expect(screen.getByRole("button", { name: "Add widget" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Dashboard title"), " changed");
    expect(
      screen.getByRole("status", { name: "Save status" }),
    ).toHaveTextContent("Unsaved changes");
    const event = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);
    await userEvent.click(
      screen.getByRole("button", { name: "Discard changes" }),
    );
    expect(
      screen.getByRole("dialog", { name: "Discard unsaved changes?" }),
    ).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Keep editing" }));
    expect(screen.getByLabelText("Dashboard title")).toHaveValue(
      "Desk changed",
    );
  });
  it("saves exact typed drafts with CAS then publishes and clones", async () => {
    const state = mount(saved());
    await screen.findByLabelText("Dashboard title");
    await userEvent.type(screen.getByLabelText("Dashboard title"), " amended");
    await userEvent.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(state.current()?.title).toBe("Desk amended"));
    const put = state.calls.find((c) => c.options.method === "PUT")!;
    expect((put.options.headers as Headers).get("If-Match")).toBe('"1"');
    expect(JSON.parse(String(put.options.body)).document.schema_version).toBe(
      1,
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Publish saved revision" }),
    );
    await waitFor(() =>
      expect(screen.getByText(/Published revision: r2/)).toBeVisible(),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Clone dashboard" }),
    );
    await waitFor(() =>
      expect(state.calls.some((c) => c.path.endsWith("/clone"))).toBe(true),
    );
  });
  it("offers explicit reload on stale draft conflict without silently replacing edits", async () => {
    mount(saved(), "conflict");
    await screen.findByLabelText("Dashboard title");
    await userEvent.type(screen.getByLabelText("Dashboard title"), " local");
    await userEvent.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Resource changed",
    );
    expect(screen.getByLabelText("Dashboard title")).toHaveValue("Desk local");
    await userEvent.click(
      screen.getByRole("button", { name: "Reload latest dashboard" }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Discard and continue" }),
    );
    await waitFor(() =>
      expect(screen.getByLabelText("Dashboard title")).toHaveValue("Desk"),
    );
  });
  it("compares immutable revisions and hides owner editing for published readers", async () => {
    const item = saved();
    item.owner_id = "someone-else";
    item.document_state = "published";
    item.published_revision_id = "r1";
    mount(item);
    await screen.findByRole("button", { name: "Compare revisions" });
    expect(
      screen.queryByRole("button", { name: "Save draft" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Add widget" }),
    ).not.toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Compare revisions" }),
    );
    expect(await screen.findByLabelText("Earlier revision")).toBeVisible();
    expect(
      screen.getByRole("region", { name: "Revision comparison" }),
    ).toHaveTextContent("Article volume");
  });
});
describe("allowlisted widget configuration", () => {
  it("rejects incompatible chart/dimension/metric and requires catalog field/label", () => {
    const widget = dashboardTemplate("content").widgets[0];
    expect(
      validateWidget(
        {
          ...widget,
          query: {
            ...widget.query,
            operator: null,
            metric: "confidence_histogram",
            dimension: "source",
          },
        },
        catalog,
      ),
    ).toMatch(/dimension/i);
    expect(
      validateWidget(
        {
          ...widget,
          query: {
            ...widget.query,
            operator: null,
            metric: "field_completeness",
            dimension: "none",
          },
        },
        catalog,
      ),
    ).toMatch(/field/i);
    expect(
      validateWidget(
        {
          ...widget,
          query: {
            ...widget.query,
            operator: null,
            metric: "sentiment_proportion",
            dimension: "none",
          },
        },
        catalog,
      ),
    ).toMatch(/label/i);
    expect(
      validateWidget(
        {
          ...widget,
          config: { ...widget.config!, chart: "line" },
          query: {
            ...widget.query,
            operator: null,
            metric: "count",
            dimension: "source",
          },
        },
        catalog,
      ),
    ).toMatch(/time/i);
    expect(
      validateWidget(
        {
          ...widget,
          query: {
            ...widget.query,
            operator: null,
            metric: "count",
            dimension: "source",
          },
          config: { ...widget.config!, chart: "metric" },
        },
        catalog,
      ),
    ).toMatch(/scalar/i);
  });
  it("edits via catalog choices and refuses invalid configuration", async () => {
    const apply = vi.fn();
    render(
      <WidgetQueryEditor
        widget={dashboardTemplate("content").widgets[0]}
        catalog={catalog}
        onApply={apply}
        onCancel={() => {}}
      />,
    );
    await userEvent.selectOptions(
      screen.getByLabelText("Metric"),
      "field_completeness",
    );
    expect(screen.getByRole("button", { name: "Apply widget" })).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText("Field"), "title");
    await userEvent.selectOptions(screen.getByLabelText("Dimension"), "none");
    await userEvent.selectOptions(
      screen.getByLabelText("Presentation"),
      "metric",
    );
    await userEvent.click(screen.getByRole("button", { name: "Apply widget" }));
    expect(apply).toHaveBeenCalledWith(
      expect.objectContaining({
        query: expect.objectContaining({
          metric: "field_completeness",
          field: "title",
          dimension: "none",
          operator: "proportion",
        }),
      }),
    );
  });
});
describe("bounded dashboard execution", () => {
  it("canonicalizes deduped requests, caps active requests and cancels queued work", async () => {
    const queries: AnalyticsQuery[] = Array.from({ length: 8 }, (_, i) =>
      widgetQuery({ metric: "count", dimension: "source", top_n: i + 1 }),
    );
    queries.push({ ...queries[0] });
    expect(
      canonicalQuery({ metric: "count", filters: { sources: ["b", "a"] } }),
    ).toBe(
      canonicalQuery({ filters: { sources: ["a", "b"] }, metric: "count" }),
    );
    const release: (() => void)[] = [];
    let active = 0,
      maximum = 0,
      started = 0;
    const abort = new AbortController();
    const done = runDashboardQueries(
      queries,
      async () => {
        started++;
        active++;
        maximum = Math.max(maximum, active);
        await new Promise<void>((resolve) => release.push(resolve));
        active--;
        return {} as never;
      },
      abort.signal,
      () => {},
    );
    expect(started).toBe(3);
    abort.abort();
    release.forEach((fn) => fn());
    await done;
    expect(maximum).toBe(3);
    expect(started).toBe(3);
  });
  it("resolves one exact refresh window and deduplicates identical definitions", async () => {
    const anchor = new Date("2026-11-05T12:00:00Z");
    const widgets = dashboardTemplate("content").widgets;
    const queries = resolveDashboardQueries(
      [...widgets, widgets[0]],
      {},
      anchor,
    );
    expect(new Set(queries.map((q) => q.filters?.to)).size).toBe(1);
    expect(queries[0].filters?.from).toBe("2026-10-29T12:00:00.000Z");
    let calls = 0;
    await runDashboardQueries(
      queries,
      async () => {
        calls++;
        return {} as never;
      },
      new AbortController().signal,
      () => {},
    );
    expect(calls).toBe(3);
  });
});
it("protects unapplied widget edits and keeps layout order visually meaningful", async () => {
  mount(saved());
  await screen.findByLabelText("Dashboard title");
  const original = screen.getAllByRole("region", { name: /Widget:/ })[0];
  await userEvent.click(
    within(original).getByRole("button", { name: "Edit widget" }),
  );
  await userEvent.type(screen.getByLabelText("Widget title"), " changed");
  expect(screen.getByRole("status", { name: "Save status" })).toHaveTextContent(
    "Unsaved changes",
  );
  expect(screen.getByRole("button", { name: "Save draft" })).toBeDisabled();
  await userEvent.click(
    screen.getByRole("button", { name: "Cancel widget edit" }),
  );
  expect(
    screen.getByRole("dialog", { name: "Discard unsaved changes?" }),
  ).toBeVisible();
  await userEvent.click(
    screen.getByRole("button", { name: "Discard and continue" }),
  );
  expect(
    screen.queryByRole("dialog", { name: "Edit widget query" }),
  ).not.toBeInTheDocument();
  await userEvent.click(
    within(original).getByRole("button", { name: "Move later" }),
  );
  expect(screen.getAllByRole("region", { name: /Widget:/ })[0]).toHaveAttribute(
    "data-x",
    "0",
  );
  expect(screen.getAllByRole("region", { name: /Widget:/ })[1]).toHaveAttribute(
    "data-x",
    "6",
  );
});
it("preserves explicit widget bounds while resolving relative dashboard refreshes coherently", () => {
  const widgets = dashboardTemplate("content").widgets;
  widgets[1].query.filters = {
    ...widgets[1].query.filters!,
    from: "2026-10-01T00:00:00Z",
    to: "2026-10-02T00:00:00Z",
    q: "local",
  };
  const queries = resolveDashboardQueries(
    widgets,
    { q: "global" },
    new Date("2026-11-05T12:00:00Z"),
    "24h",
  );
  expect(queries[0].filters?.from).toBe("2026-11-04T12:00:00.000Z");
  expect(queries[1].filters).toMatchObject({
    from: "2026-10-01T00:00:00Z",
    to: "2026-10-02T00:00:00Z",
    q: "global",
  });
});
it("never emits stale completions after an abort even when a transport ignores cancellation", async () => {
  const result = vi.fn(),
    abort = new AbortController();
  let finish!: () => void;
  const done = runDashboardQueries(
    [widgetQuery()],
    async () => {
      await new Promise<void>((r) => (finish = r));
      return {} as never;
    },
    abort.signal,
    result,
  );
  abort.abort();
  finish();
  await done;
  expect(result).not.toHaveBeenCalled();
});
it("chooses explicit or shared widget window without changing cohort identity", async () => {
  const widget = dashboardTemplate("sources").widgets[0];
  const cohort = [
    {
      kind: "labels" as const,
      field: "source" as const,
      operator: "not_in" as const,
      values: ["Other"],
      include_null: true,
    },
  ];
  widget.query.filters = { ...widget.query.filters!, cohort };
  const apply = vi.fn();
  render(
    <WidgetQueryEditor
      widget={widget}
      catalog={catalog}
      onApply={apply}
      onCancel={() => {}}
    />,
  );
  await userEvent.selectOptions(
    screen.getByLabelText("Window scope"),
    "explicit",
  );
  await userEvent.clear(screen.getByLabelText("Widget from (UTC ISO)"));
  await userEvent.type(
    screen.getByLabelText("Widget from (UTC ISO)"),
    "2026-10-01T00:00:00Z",
  );
  await userEvent.clear(screen.getByLabelText("Widget to (UTC ISO)"));
  await userEvent.type(
    screen.getByLabelText("Widget to (UTC ISO)"),
    "2026-10-02T00:00:00Z",
  );
  await userEvent.click(screen.getByRole("button", { name: "Apply widget" }));
  expect(apply).toHaveBeenLastCalledWith(
    expect.objectContaining({
      query: expect.objectContaining({
        filters: expect.objectContaining({
          cohort,
          from: "2026-10-01T00:00:00Z",
          to: "2026-10-02T00:00:00Z",
        }),
      }),
    }),
  );
  await userEvent.selectOptions(
    screen.getByLabelText("Window scope"),
    "shared",
  );
  await userEvent.click(screen.getByRole("button", { name: "Apply widget" }));
  expect(apply).toHaveBeenLastCalledWith(
    expect.objectContaining({
      query: expect.objectContaining({
        filters: expect.objectContaining({ cohort, from: null, to: null }),
      }),
    }),
  );
});

it("shows an unavailable widget explicitly without blocking valid catalog widgets", async () => {
  const item = saved();
  item.document.widgets![0].query.metric = "confidence_histogram";
  item.document.widgets![0].query.field = "sentiment_score";
  mount(item);
  expect(await screen.findByText("Capability unavailable")).toBeVisible();
  expect(screen.getByRole("button", { name: "Save draft" })).toBeDisabled();
});

it("guards browser history traversal before discarding a dirty draft", async () => {
  window.history.replaceState({ idx: 2 }, "");
  const go = vi.spyOn(window.history, "go").mockImplementation(() => {});
  mount(saved());
  await screen.findByLabelText("Dashboard title");
  await userEvent.type(screen.getByLabelText("Dashboard title"), " changed");
  window.dispatchEvent(new PopStateEvent("popstate", { state: { idx: 1 } }));
  expect(go).toHaveBeenCalledWith(1);
  expect(
    await screen.findByRole("dialog", { name: "Discard unsaved changes?" }),
  ).toBeVisible();
  window.dispatchEvent(new PopStateEvent("popstate", { state: { idx: 2 } }));
  await userEvent.click(
    screen.getByRole("button", { name: "Discard and continue" }),
  );
  expect(go).toHaveBeenLastCalledWith(-1);
  go.mockRestore();
  window.history.replaceState(null, "");
});

it("keeps unapplied query changes when switching to another widget until explicit discard", async () => {
  mount(saved());
  await screen.findByLabelText("Dashboard title");
  const widgets = screen.getAllByRole("region", { name: /Widget:/ });
  await userEvent.click(
    within(widgets[0]).getByRole("button", { name: "Edit widget" }),
  );
  await userEvent.type(screen.getByLabelText("Widget title"), " pending");
  await userEvent.click(
    within(widgets[1]).getByRole("button", { name: "Edit widget" }),
  );
  expect(
    screen.getByRole("dialog", { name: "Discard unsaved changes?" }),
  ).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Keep editing" }));
  expect(screen.getByLabelText("Widget title")).toHaveValue(
    "Article volume pending",
  );
  await userEvent.click(
    within(widgets[1]).getByRole("button", { name: "Edit widget" }),
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Discard and continue" }),
  );
  expect(screen.getByLabelText("Widget title")).toHaveValue("Categories");
});

describe("review regressions", () => {
  it.each(["Save draft", "Publish saved revision"])(
    "freezes every draft control until deferred %s completes",
    async (action) => {
      const state = mount(saved(), "deferred");
      await screen.findByLabelText("Dashboard title");
      if (action === "Save draft")
        await userEvent.type(
          screen.getByLabelText("Dashboard title"),
          " submitted",
        );
      const widget = screen.getAllByRole("region", { name: /Widget:/ })[0];
      await userEvent.click(
        within(widget).getByRole("button", { name: "Edit widget" }),
      );
      const submittedTitle = (
        screen.getByLabelText("Dashboard title") as HTMLInputElement
      ).value;
      await userEvent.click(screen.getByRole("button", { name: action }));
      for (const control of screen
        .getByRole("region", { name: "Dashboard composer" })
        .querySelectorAll("input,select,button"))
        expect(control).toBeDisabled();
      await userEvent.type(
        screen.getByLabelText("Dashboard title"),
        " too late",
      );
      await userEvent.click(
        within(widget).getByRole("button", { name: "Move right" }),
      );
      await userEvent.click(screen.getByRole("button", { name: "Add widget" }));
      expect(screen.getByLabelText("Dashboard title")).toHaveValue(
        submittedTitle,
      );
      expect(widget).toHaveAttribute("data-x", "0");
      expect(screen.getByText("3 / 24 widgets")).toBeVisible();
      state.release();
      await waitFor(() =>
        expect(
          screen.getByRole("region", { name: "Dashboard composer" }),
        ).toHaveAttribute("aria-busy", "false"),
      );
      expect(screen.getByLabelText("Dashboard title")).toHaveValue(
        submittedTitle,
      );
      await userEvent.type(
        screen.getByLabelText("Dashboard title"),
        " after completion",
      );
      expect(
        screen.getByRole("status", { name: "Save status" }),
      ).toHaveTextContent("Unsaved changes");
    },
  );
  it("merges query edits into the latest moved resized and reordered widget before saving", async () => {
    const state = mount(saved());
    await screen.findByLabelText("Dashboard title");
    let widgets = screen.getAllByRole("region", { name: /Widget:/ });
    const volume = widgets[0];
    await userEvent.click(
      within(volume).getByRole("button", { name: "Edit widget" }),
    );
    await userEvent.click(
      within(volume).getByRole("button", { name: "Move right" }),
    );
    await userEvent.click(
      within(volume).getByRole("button", { name: "Narrower" }),
    );
    await userEvent.click(
      within(volume).getByRole("button", { name: "Move later" }),
    );
    expect(screen.getByRole("button", { name: "Save draft" })).toBeEnabled();
    await userEvent.type(screen.getByLabelText("Widget title"), " revised");
    await userEvent.click(screen.getByRole("button", { name: "Apply widget" }));
    widgets = screen.getAllByRole("region", { name: /Widget:/ });
    expect(widgets[0]).toHaveAccessibleName("Widget: Categories");
    expect(widgets[0]).toHaveAttribute("data-x", "1");
    expect(widgets[0]).toHaveAttribute("data-width", "5");
    expect(widgets[1]).toHaveAccessibleName("Widget: Article volume revised");
    expect(widgets[1]).toHaveAttribute("data-x", "6");
    await userEvent.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(state.current()?.version).toBe(2));
    expect(
      state
        .current()
        ?.document.widgets?.map((w) => [w.title, w.layout?.x, w.layout?.width]),
    ).toEqual([
      ["Categories", 1, 5],
      ["Article volume revised", 6, 6],
      ["Sentiment labels", 0, 6],
    ]);
  });
  it.each(["same dashboard", "Saved dashboards tab"])(
    "really discards through %s and guards the next edited navigation",
    async (target) => {
      mount(saved(), "ok", true);
      await screen.findByLabelText("Dashboard title");
      await userEvent.type(
        screen.getByLabelText("Dashboard title"),
        " unsaved",
      );
      await userEvent.click(
        target === "same dashboard"
          ? screen.getByRole("button", { name: /Desk\s*private/ })
          : screen.getByRole("button", {
              name: "Saved dashboards",
            }),
      );
      await userEvent.click(
        screen.getByRole("button", { name: "Discard and continue" }),
      );
      await waitFor(() =>
        expect(screen.getByLabelText("Dashboard title")).toHaveValue("Desk"),
      );
      expect(
        screen.getByRole("status", { name: "Save status" }),
      ).toHaveTextContent("Saved");
      await userEvent.type(screen.getByLabelText("Dashboard title"), " newer");
      await userEvent.click(
        screen.getByRole("button", { name: "New dashboard" }),
      );
      expect(
        screen.getByRole("dialog", { name: "Discard unsaved changes?" }),
      ).toBeVisible();
      await userEvent.click(
        screen.getByRole("button", { name: "Keep editing" }),
      );
      expect(screen.getByLabelText("Dashboard title")).toHaveValue(
        "Desk newer",
      );
    },
  );
});

it("blocks library and tab changes during an in-flight dashboard save", async () => {
  const state = mount(saved(), "deferred", true);
  await screen.findByLabelText("Dashboard title");
  await userEvent.type(screen.getByLabelText("Dashboard title"), " pending");
  await userEvent.click(screen.getByRole("button", { name: "Save draft" }));
  for (const control of [
    screen.getByRole("button", { name: "New dashboard" }),
    screen.getByRole("button", { name: /Desk\s*private/ }),
    screen.getByRole("button", { name: "Saved dashboards" }),
    screen.getByRole("button", { name: "Built-in dashboards" }),
  ])
    expect(control).toBeDisabled();
  state.release();
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "New dashboard" })).toBeEnabled(),
  );
  expect(screen.getByLabelText("Dashboard title")).toHaveValue("Desk pending");
});
