import { it, expect } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mountOperations, run } from "../operations/testFixtures";
import { SourcesPage } from "./SourcesPage";
it("renders authenticated operational evidence and drill-down", async () => {
  const fetcher = mountOperations(<SourcesPage />, "/sources");
  expect(await screen.findByText("idle")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "run1" }));
  expect(
    await within(await screen.findByRole("dialog")).findByText(
      "Expected interval",
    ),
  ).toBeVisible();
});

it("requires refresh after a mutable page changes and retains its cohort", async () => {
  const fetcher = mountOperations(
    <SourcesPage />,
    "/sources?cursor=old&source=alpha",
    (url) =>
      url.includes("/me")
        ? undefined
        : new Response(
            JSON.stringify({
              request_id: "changed",
              as_of: new Date().toISOString(),
              observed_at: new Date().toISOString(),
              coverage: { status: "unknown" },
              warnings: ["dataset_changed"],
              refresh_required: true,
              watermark: "new",
              items: [run],
              next_cursor: "next",
            }),
          ),
  );
  expect(
    await screen.findByText("Observations changed while paging"),
  ).toBeVisible();
  expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
  await userEvent.click(
    screen.getByRole("button", { name: "Pause live updates" }),
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Refresh results" }),
  );
  const url = String(
    fetcher.mock.calls
      .filter(([url]) => !String(url).endsWith("/me"))
      .at(-1)?.[0],
  );
  expect(url).not.toContain("cursor=");
  expect(url).toContain("sources%5B%5D=alpha");
  expect(screen.getByText(/Paused/)).toBeVisible();
});
