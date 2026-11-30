import { it, expect } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mountExplorer, page } from "./testFixtures";
it("renders body as text, shows incomplete provenance, and returns focus after keyboard close", async () => {
  const user = userEvent.setup();
  mountExplorer();
  const row = await screen.findByRole("button", { name: "Climate policy" });
  row.focus();
  await user.keyboard("{Enter}");
  expect(
    await screen.findByRole("dialog", { name: "Article inspector" }),
  ).toBeVisible();
  expect(await screen.findByText("<script>alert(1)</script>")).toBeVisible();
  expect(document.querySelector("script")).toBeNull();
  await user.click(screen.getByRole("tab", { name: "Observed lineage" }));
  expect(screen.getByRole("dialog")).toHaveTextContent("Incomplete provenance");
  await user.keyboard("{Escape}");
  await waitFor(() => expect(row).toHaveFocus());
});

it("withholds unsafe source links and exposes unavailable duplicate classification", async () => {
  const user = userEvent.setup();
  mountExplorer(undefined, { detail: { url: "javascript:alert(1)" } });
  await user.click(
    await screen.findByRole("button", { name: "Climate policy" }),
  );
  expect(await screen.findByText("Source link unavailable")).toBeVisible();
  expect(screen.queryByRole("link", { name: /Open source/ })).toBeNull();
  await user.click(screen.getByRole("tab", { name: "Duplicates" }));
  expect(screen.getByRole("dialog")).toHaveTextContent(
    "Duplicate classification is unavailable",
  );
});
it("shows insufficient history without inventing a path", async () => {
  const user = userEvent.setup();
  mountExplorer(undefined, {
    history: { ...page, items: [], next_cursor: null },
  });
  await user.click(
    await screen.findByRole("button", { name: "Climate policy" }),
  );
  await user.click(
    await screen.findByRole("tab", { name: "Observed lineage" }),
  );
  expect(
    await screen.findByText(/No linked receipts were observed/),
  ).toBeVisible();
});

it("shows selected analysis in Model output and bounded original text in JSON by keyboard", async () => {
  const user = userEvent.setup();
  const raw = "raw-only marker <script>not executable</script>";
  mountExplorer(undefined, {
    detail: {
      result_id: "processing-id",
      llm_analysis: {
        status: "available",
        raw_analysis: raw,
        analysis: {
          summary: "Retained model summary",
          key_points: [],
          entities: [],
          sentiment: "Neutral",
          caveats: [],
        },
      },
    },
  });
  await user.click(
    await screen.findByRole("button", { name: "Climate policy" }),
  );
  const body = await screen.findByRole("tab", { name: "Body" });
  body.focus();
  await user.keyboard("{ArrowRight}");
  expect(
    screen.getByRole("tab", { name: "Model output", selected: true }),
  ).toHaveFocus();
  expect(screen.getByText("Retained model summary")).toBeVisible();
  expect(screen.getByRole("tabpanel")).not.toHaveTextContent(raw);
  await user.keyboard("{ArrowRight}");
  expect(
    screen.getByRole("tab", { name: "JSON", selected: true }),
  ).toHaveFocus();
  expect(screen.getByRole("tabpanel")).toHaveTextContent(raw);
  expect(document.querySelector("script")).toBeNull();
});
