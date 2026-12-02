import { screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { OperationsPage } from "./OperationsPage";
import { mountOperations } from "./testFixtures";

it("shows read-only launch controls for a viewer and an empty private queue", async () => {
  mountOperations(<OperationsPage />, "/operations", (url) =>
    url.endsWith("/me")
      ? undefined
      : new Response(
          JSON.stringify({
            items: [],
            configured: false,
            spiders: [],
            available_spiders: [],
            next_cursor: null,
          }),
        ),
  );
  expect(
    await screen.findByRole("button", { name: "Launch crawl" }),
  ).toBeDisabled();
  expect(await screen.findByText("No jobs for this account.")).toBeVisible();
});

import userEvent from "@testing-library/user-event";
import { waitFor } from "@testing-library/react";
import { CrawlDialog } from "./CrawlDialog";
import { JobDetail } from "./JobDetail";
import { ReplayPreview } from "./ReplayPreview";

const operator = {
  csrf_token: "fixture",
  timezone: "UTC",
  user: { id: "op", role: "operator" },
  permissions: ["read", "analyze", "operate"],
};
function json(value: unknown) {
  return new Response(JSON.stringify(value));
}
it("submits only registered typed crawl fields after review", async () => {
  const user = userEvent.setup(),
    calls: unknown[] = [];
  mountOperations(
    <CrawlDialog
      capability={{
        configured: true,
        request_id: "r",
        available_spiders: ["cnn"],
        spiders: ["cnn"],
        max_requests: 10000,
        max_runtime_seconds: 3600,
        concurrency: 16,
        recovery_policy: "test",
      }}
      schedule={false}
      onClose={() => {}}
    />,
    "/operations",
    (url, options) => {
      if (url.endsWith("/me")) return json(operator);
      if (options?.method === "POST") {
        calls.push(JSON.parse(String(options.body)));
        return json({ item: {} });
      }
    },
  );
  await user.clear(screen.getByLabelText("Maximum requests"));
  await user.type(screen.getByLabelText("Maximum requests"), "17");
  await user.click(screen.getByRole("button", { name: "Review crawl" }));
  expect(calls).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "Confirm crawl" }));
  await waitFor(() =>
    expect(calls).toEqual([
      {
        spider: "cnn",
        max_runtime_seconds: 300,
        max_requests: 17,
        concurrency: 4,
        depth_limit: 3,
        download_timeout_seconds: 15,
      },
    ]),
  );
});

it("confirms exactly the frozen query, signed token and reason", async () => {
  const user = userEvent.setup(),
    calls: Record<string, unknown>[] = [];
  mountOperations(
    <ReplayPreview onClose={() => {}} />,
    "/operations",
    (url, options) => {
      if (url.endsWith("/me")) return json(operator);
      if (options?.method === "POST") {
        calls.push(JSON.parse(String(options.body)));
        return json(
          url.endsWith("preview")
            ? {
                preview_id: "fixed",
                preview_token: "fixture-only",
                count: 2,
                retained_count: 1,
                unavailable_count: 1,
                examples: [],
                expires_at: new Date(Date.now() + 60000).toISOString(),
                limits: { rate_per_second: 10 },
              }
            : { item: {} },
        );
      }
    },
  );
  await user.type(
    screen.getByLabelText("Receipt IDs", { exact: true }),
    "one two",
  );
  await user.click(screen.getByRole("button", { name: "Freeze preview" }));
  expect(
    await screen.findByRole("button", { name: "Confirm replay" }),
  ).toBeDisabled();
  await user.selectOptions(screen.getByLabelText("Replay reason"), "recovery");
  await user.click(screen.getByLabelText("Replay this frozen selection"));
  await user.click(screen.getByRole("button", { name: "Confirm replay" }));
  await waitFor(() =>
    expect(calls[1]).toEqual({
      preview_id: "fixed",
      preview_token: "fixture-only",
      query: calls[0].query,
      reason: "recovery",
      confirm: true,
    }),
  );
});
it.each([
  ["running", true, "Cancellation requested"],
  ["cancelled", true, "Cancellation confirmed"],
  ["interrupted", true, "Interrupted · effects uncertain"],
])(
  "presents %s distinctly with progress",
  async (state, cancel_requested, label) => {
    mountOperations(
      <JobDetail id="a" onClose={() => {}} />,
      "/operations",
      (url) =>
        url.endsWith("/me")
          ? json(operator)
          : json({
              item: {
                id: "a",
                kind: "crawl",
                state,
                cancel_requested,
                attempts: 1,
              },
              history: [],
              progress: { elapsed_seconds: 47 },
            }),
    );
    expect(
      await screen.findByText(String(label), { exact: true }),
    ).toBeVisible();
    expect(screen.getByText("47")).toBeVisible();
  },
);

it("requires a completed manifest with explicit clock coverage to show completion", async () => {
  const manifests = [
    { status: "pending", coverage: {} },
    { status: "failed", coverage: { partial: false } },
    { status: "completed", coverage: { partial: false } },
    {
      status: "completed",
      coverage: {
        partial: false,
        complete_through: "2026-10-17T12:00:00Z",
        complete_through_scope: "catalog_files_only",
      },
    },
  ].map((m, i) => ({
    ...m,
    id: String(i),
    path_id: "archive-" + i,
    row_cursor: 1,
  }));
  mountOperations(<OperationsPage />, "/operations", (url) => {
    if (url.endsWith("/me")) return undefined;
    return json({ items: url.endsWith("/imports/coverage") ? manifests : [] });
  });
  await screen.findByText("archive-3");
  expect(screen.getAllByText(/Catalog file complete/)).toHaveLength(1);
  expect(screen.getAllByText(/Partial coverage/)).toHaveLength(3);
});
