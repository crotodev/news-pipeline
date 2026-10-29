import { it, expect } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mountOperations } from "../operations/testFixtures";
import { EventsPage } from "./EventsPage";
it("renders authenticated operational evidence and drill-down", async () => {
  const fetcher = mountOperations(<EventsPage />, "/events");
  expect(await screen.findByText("batch.failed")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Next page" }));
  expect(
    fetcher.mock.calls.some(([url]) => String(url).includes("cursor=next")),
  ).toBe(true);
});

it("clears correlation before searching the full event ledger", async () => {
  const fetcher = mountOperations(
    <EventsPage />,
    "/events?run_id=run1&checkpoint_generation=gen1&batch_id=7",
  );
  await screen.findByText("batch.failed");
  await userEvent.click(
    screen.getByRole("button", { name: "Clear correlation" }),
  );
  expect(
    fetcher.mock.calls
      .filter(([url]) => String(url).includes("/operations/events"))
      .at(-1)?.[0],
  ).not.toContain("run_id=");
});
