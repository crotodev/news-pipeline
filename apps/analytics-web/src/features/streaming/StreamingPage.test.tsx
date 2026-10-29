import { it, expect } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mountOperations } from "../operations/testFixtures";
import { StreamingPage } from "./StreamingPage";
it("renders authenticated operational evidence and drill-down", async () => {
  const fetcher = mountOperations(<StreamingPage />, "/streaming");
  await userEvent.click(await screen.findByRole("button", { name: "Batch 7" }));
  expect(await screen.findByText("parquet")).toBeVisible();
  expect(screen.getByText("progress_input_rows")).toBeVisible();
});
