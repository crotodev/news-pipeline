import { it, expect } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mountOperations } from "../operations/testFixtures";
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
