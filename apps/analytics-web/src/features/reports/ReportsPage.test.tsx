import { screen, fireEvent, within } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { mountOperations } from "../operations/testFixtures";
import { ExportDialog } from "./ExportDialog";
import { ReportsPage } from "./ReportsPage";

describe("reports and exports", () => {
  it("labels selected page rows distinctly and submits only visible columns", async () => {
    const calls = mountOperations(
      <ExportDialog
        filters={{ grain: "receipt" }}
        columns={["title", "source"]}
        rowIds={["receipt:one"]}
      />,
      "/explore",
      (url, options) => {
        if (url.endsWith("/me"))
          return Response.json({
            user: { id: "u", role: "admin" },
            permissions: ["read", "analyze"],
            csrf_token: "c",
            timezone: "UTC",
          });
        if (url.endsWith("/exports"))
          return Response.json({ item: { id: "j", state: "queued" } });
        if (url.endsWith("/jobs/j"))
          return Response.json({
            item: { id: "j", state: "succeeded", artifact_id: "a" },
          });
        return undefined;
      },
    );
    fireEvent.click(await screen.findByRole("button", { name: "Export rows" }));
    expect(screen.getByText("1 selected row on this page")).toBeInTheDocument();
    fireEvent.click(
      screen.getByLabelText("I confirm this bounded asynchronous export"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Create export" }));
    await screen.findByText("queued");
    const call = calls.mock.calls.find(([url]) =>
      String(url).endsWith("/exports"),
    )!;
    expect(JSON.parse(call[1]!.body as string)).toMatchObject({
      columns: ["title", "source"],
      scope: "selected",
      row_ids: ["receipt:one"],
      filters: { grain: "receipt" },
    });
  });
  it("reports unavailable data with retry and no invented snapshots", async () => {
    mountOperations(<ReportsPage />, "/reports", (url) =>
      url.includes("/reports") || url.includes("/schedules")
        ? Response.json({ detail: "Reports unavailable" }, { status: 503 })
        : undefined,
    );
    expect(await screen.findAllByText("Reports unavailable")).toHaveLength(3);
    expect(
      screen.getByRole("button", { name: "Refresh report definitions" }),
    ).toBeEnabled();
    expect(screen.queryByText("View snapshot")).not.toBeInTheDocument();
  });
  it("shows empty reports with published revision creation and explicit timezone", async () => {
    mountOperations(<ReportsPage />, "/reports", (url) => {
      if (url.endsWith("/reports"))
        return Response.json({ items: [], has_more: false });
      if (url.endsWith("/reports/jobs")) return Response.json({ items: [] });
      if (url.endsWith("/schedules"))
        return Response.json({
          items: [],
          has_more: false,
          policy: "Skip gaps; first fold; coalesce downtime.",
        });
      if (url.includes("/dashboards"))
        return Response.json({ items: [], has_more: false });
    });
    expect(await screen.findByText("No reports yet.")).toBeInTheDocument();
    expect(screen.getByLabelText("Published dashboard")).toBeInTheDocument();
  });
});

it("labels a captured widget with no observations explicitly", async () => {
  const data = {
    spec: { metric: "count", timezone: "UTC", filters: { grain: "revision" } },
    coverage: { status: "unknown" },
    warnings: [],
    selected_model_versions: [],
    as_of: "2026-11-06T00:00:00Z",
    observed_at: null,
    periods: [
      {
        period: "current",
        state: "insufficient_data",
        sample_count: 0,
        eligible_count: 0,
        points: [],
      },
    ],
  };
  mountOperations(<ReportsPage />, "/reports", (url) => {
    if (url.endsWith("/reports")) return Response.json({ items: [] });
    if (url.endsWith("/reports/jobs"))
      return Response.json({
        items: [
          {
            id: "empty-job",
            kind: "report",
            state: "succeeded",
            artifact_id: "empty-artifact",
          },
        ],
        has_more: false,
      });
    if (url.includes("/reports/snapshots/"))
      return Response.json({
        item: {
          title: "Empty snapshot",
          as_of: data.as_of,
          definition_version: 1,
          dashboard_revision_id: null,
          widgets: [
            {
              widget: {
                id: "empty",
                title: "Captured empty table",
                config: { chart: "table" },
              },
              data,
              definition: { denominator: "All rows" },
            },
          ],
        },
      });
    if (url.endsWith("/schedules"))
      return Response.json({ items: [], has_more: false, policy: "Daily" });
    if (url.includes("/dashboards"))
      return Response.json({ items: [], has_more: false });
  });
  fireEvent.click(await screen.findByRole("button", { name: "View snapshot" }));
  expect(
    await screen.findByText("No observations in this window"),
  ).toBeInTheDocument();
});

it("restarts a stale job page without moving the dashboard picker", async () => {
  let firstJobs = 0;
  mountOperations(<ReportsPage />, "/reports", (url) => {
    const { pathname, searchParams } = new URL(url, "http://test.local");
    if (pathname.endsWith("/reports/jobs")) {
      const cursor = searchParams.get("cursor");
      if (!cursor) firstJobs++;
      return Response.json({
        items: [],
        next_cursor: cursor ? null : "signed.jobs",
        refresh_required: !!cursor,
      });
    }
    if (pathname.endsWith("/dashboards"))
      return Response.json({
        items: searchParams.has("cursor")
          ? [
              {
                id: "old",
                title: "Old dashboard",
                published_revision_id: "old-revision",
              },
            ]
          : [],
        next_cursor: searchParams.has("cursor") ? null : "signed.dashboards",
        refresh_required: false,
      });
    if (pathname.endsWith("/reports") || pathname.endsWith("/schedules"))
      return Response.json({
        items: [],
        jobs: [],
        next_cursor: null,
        refresh_required: false,
      });
  });
  fireEvent.click(
    await screen.findByRole("button", { name: "Next published dashboards" }),
  );
  expect(
    await screen.findByRole("option", { name: /Old dashboard/ }),
  ).toBeInTheDocument();
  fireEvent.click(await screen.findByRole("button", { name: "Next jobs" }));
  const jobs = screen.getByRole("navigation", { name: "jobs pages" });
  expect(await within(jobs).findByRole("status")).toHaveTextContent(
    "changed while paging",
  );
  fireEvent.click(within(jobs).getByRole("button", { name: "Refresh jobs" }));
  expect(await within(jobs).findByText("Page 1")).toBeInTheDocument();
  expect(firstJobs).toBe(2);
  expect(
    screen.getByRole("option", { name: /Old dashboard/ }),
  ).toBeInTheDocument();
});
