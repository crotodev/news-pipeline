import { it, expect, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { item, mountExplorer, page } from "./testFixtures";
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

it.each(["expired", "failure"] as const)(
  "rechecks freshly cached detail on reopen and withholds both analysis views while pending or %s",
  async (outcome) => {
    const user = userEvent.setup();
    const summary = "Previous retained summary";
    const raw = "Previous raw evidence marker";
    const staleDetail = {
      ...page,
      item: {
        ...item,
        llm_analysis: {
          status: "available",
          raw_analysis: raw,
          analysis: {
            summary,
            key_points: [],
            entities: [],
            sentiment: "neutral",
            caveats: [],
          },
        },
      },
    };
    let settleRefresh!: (result: Response) => void;
    const refresh = new Promise<Response>((resolve) => {
      settleRefresh = resolve;
    });
    const fetchDetail = vi
      .fn(() => refresh)
      .mockResolvedValueOnce(Response.json(staleDetail));
    mountExplorer(undefined, { fetchDetail });
    const row = await screen.findByRole("button", { name: "Climate policy" });
    await user.click(row);
    await user.click(await screen.findByRole("tab", { name: "Model output" }));
    expect(screen.getByText(summary)).toBeVisible();
    await user.click(screen.getByRole("tab", { name: "JSON" }));
    expect(screen.getByRole("tabpanel")).toHaveTextContent(raw);
    await user.keyboard("{Escape}");
    await waitFor(() => expect(row).toHaveFocus());

    await user.click(row);
    const dialog = screen.getByRole("dialog", { name: "Article inspector" });
    await waitFor(() => expect(fetchDetail).toHaveBeenCalledTimes(2));
    expect(dialog).toHaveTextContent("Loading observations");
    expect(dialog).not.toHaveTextContent(summary);
    expect(dialog).not.toHaveTextContent(raw);
    expect(screen.queryByRole("tab", { name: "Model output" })).toBeNull();
    expect(screen.queryByRole("tab", { name: "JSON" })).toBeNull();

    if (outcome === "failure") {
      settleRefresh(
        Response.json({ detail: "Evidence request failed." }, { status: 503 }),
      );
      await screen.findByText(/Evidence request failed/);
      expect(dialog).not.toHaveTextContent(summary);
      expect(dialog).not.toHaveTextContent(raw);
      return;
    }
    settleRefresh(
      Response.json({
        ...page,
        item: { ...item, llm_analysis: { status: "expired" } },
      }),
    );
    await user.click(await screen.findByRole("tab", { name: "Model output" }));
    expect(dialog).toHaveTextContent(
      "The selected analysis receipt's payload has expired.",
    );
    expect(dialog).not.toHaveTextContent(summary);
    await user.click(screen.getByRole("tab", { name: "JSON" }));
    expect(screen.getByRole("tabpanel")).toHaveTextContent(
      '"status": "expired"',
    );
    expect(dialog).not.toHaveTextContent(raw);
  },
);

it("revalidates a cached revision when selected again in the same inspector", async () => {
  const user = userEvent.setup();
  const oldRevision = {
    ...item,
    quality_flags: [],
    id: "revision:older",
    title: "Older revision",
  };
  const newRevision = {
    ...item,
    quality_flags: [],
    id: "revision:newer",
    title: "Newer revision",
  };
  let olderReads = 0;
  const fetchDetail = vi.fn((id: string) => {
    if (id === oldRevision.id) {
      const analysis =
        olderReads++ === 0
          ? {
              status: "available",
              analysis: {
                summary: "Older evidence",
                key_points: [],
                entities: [],
                sentiment: "neutral",
                caveats: [],
              },
            }
          : { status: "expired" };
      return Response.json({
        ...page,
        item: { ...oldRevision, llm_analysis: analysis },
      });
    }
    return Response.json({
      ...page,
      item: id === newRevision.id ? newRevision : item,
    });
  });
  mountExplorer(undefined, {
    history: { ...page, items: [oldRevision, newRevision], next_cursor: null },
    fetchDetail,
  });
  await user.click(
    await screen.findByRole("button", { name: "Climate policy" }),
  );
  async function viewRevision(title: string) {
    await user.click(await screen.findByRole("tab", { name: "Versions" }));
    await user.click(await screen.findByRole("button", { name: title }));
  }
  await viewRevision(oldRevision.title);
  await user.click(await screen.findByRole("tab", { name: "Model output" }));
  expect(screen.getByText("Older evidence")).toBeVisible();
  await viewRevision(newRevision.title);
  await viewRevision(oldRevision.title);
  await user.click(await screen.findByRole("tab", { name: "Model output" }));
  expect(
    await screen.findByText(/selected analysis receipt's payload has expired/),
  ).toBeVisible();
  expect(olderReads).toBe(2);
  expect(screen.queryByText("Older evidence")).toBeNull();
});

it.each(["expired", "failure"] as const)(
  "revalidates the active revision selected from Versions and withholds cached evidence on %s",
  async (outcome) => {
    const user = userEvent.setup();
    const revision = {
      ...item,
      id: "revision:active",
      title: "Active revision",
      quality_flags: [],
    };
    const summary = "Previous revision analysis";
    const raw = "Previous revision raw analysis";
    let settleRefresh!: (result: Response) => void;
    const refresh = new Promise<Response>((resolve) => {
      settleRefresh = resolve;
    });
    const fetchRevision = vi
      .fn(() => refresh)
      .mockResolvedValueOnce(
        Response.json({
          ...page,
          item: {
            ...revision,
            llm_analysis: {
              status: "available",
              raw_analysis: raw,
              analysis: {
                summary,
                key_points: [],
                entities: [],
                sentiment: "neutral",
                caveats: [],
              },
            },
          },
        }),
      );
    mountExplorer(undefined, {
      history: { ...page, items: [revision], next_cursor: null },
      fetchDetail: (id) =>
        id === revision.id ? fetchRevision() : Response.json({ ...page, item }),
    });
    async function selectActiveRevision() {
      await user.click(await screen.findByRole("tab", { name: "Versions" }));
      await user.click(
        await screen.findByRole("button", { name: revision.title }),
      );
    }
    await user.click(
      await screen.findByRole("button", { name: "Climate policy" }),
    );
    await selectActiveRevision();
    await user.click(await screen.findByRole("tab", { name: "Model output" }));
    expect(screen.getByText(summary)).toBeVisible();
    await user.click(screen.getByRole("tab", { name: "JSON" }));
    expect(screen.getByRole("tabpanel")).toHaveTextContent(raw);

    await selectActiveRevision();
    const dialog = screen.getByRole("dialog", { name: "Article inspector" });
    await waitFor(() => expect(fetchRevision).toHaveBeenCalledTimes(2));
    expect(dialog).toHaveTextContent("Loading observations");
    expect(screen.queryByRole("tab", { name: "Model output" })).toBeNull();
    expect(screen.queryByRole("tab", { name: "JSON" })).toBeNull();
    expect(dialog).not.toHaveTextContent(summary);
    expect(dialog).not.toHaveTextContent(raw);

    if (outcome === "failure") {
      settleRefresh(
        Response.json({ detail: "Revision check failed." }, { status: 503 }),
      );
      await screen.findByText(/Revision check failed/);
      expect(screen.queryByRole("tab", { name: "Model output" })).toBeNull();
      expect(screen.queryByRole("tab", { name: "JSON" })).toBeNull();
    } else {
      settleRefresh(
        Response.json({
          ...page,
          item: { ...revision, llm_analysis: { status: "expired" } },
        }),
      );
      await user.click(
        await screen.findByRole("tab", { name: "Model output" }),
      );
      expect(dialog).toHaveTextContent(
        "The selected analysis receipt's payload has expired.",
      );
      await user.click(screen.getByRole("tab", { name: "JSON" }));
      expect(screen.getByRole("tabpanel")).toHaveTextContent(
        '"status": "expired"',
      );
    }
    expect(dialog).not.toHaveTextContent(summary);
    expect(dialog).not.toHaveTextContent(raw);
  },
);
