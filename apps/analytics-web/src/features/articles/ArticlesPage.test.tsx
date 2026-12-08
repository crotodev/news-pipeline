import { describe, it, expect } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mountExplorer, page } from "./testFixtures";
import { cohortIdentity, decodeFilters, patchFilters } from "./filterCodec";
describe("article explorer", () => {
  it("round trips chart-compatible canonical and shell filters without dropping a cohort", () => {
    const params = new URLSearchParams(
      "from=2026-10-01T00:00:00Z&to=2026-10-23T00:00:00Z&sources[]=alpha&category_labels[]=politics&q=climate&grain=revision&sort=title&limit=25",
    );
    const query = decodeFilters(params, new Date("2026-10-22T12:00:00Z"));
    expect(query).toMatchObject({
      sources: ["alpha"],
      category_labels: ["politics"],
      q: "climate",
      grain: "revision",
      sort: "title",
      limit: 25,
    });
    expect(decodeFilters(patchFilters(params, { q: "markets" }))).toMatchObject(
      { ...query, q: "markets" },
    );
  });
  it("rejects calendar overflow and invalid score/page specifications", () => {
    expect(() =>
      decodeFilters(
        new URLSearchParams(
          "from=2026-02-30T00:00:00Z&to=2026-03-04T00:00:00Z",
        ),
      ),
    ).toThrow();
    expect(() => decodeFilters(new URLSearchParams("limit=201"))).toThrow();
    expect(() =>
      decodeFilters(new URLSearchParams("sentiment_score_min=2")),
    ).toThrow();
  });
  it("requests server-side sorting/pagination and retains selection across column changes", async () => {
    const user = userEvent.setup(),
      fetcher = mountExplorer();
    await screen.findByRole("button", { name: "Climate policy" });
    await user.click(screen.getByLabelText("Select Climate policy"));
    await user.click(screen.getByText("Columns"));
    await user.click(screen.getByLabelText("Show Source"));
    expect(screen.getByText("1 selected on this page")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Sort Title" }));
    await waitFor(() =>
      expect(
        fetcher.mock.calls.some(([p]) => String(p).includes("sort=title")),
      ).toBe(true),
    );
    expect(screen.getByText("0 selected on this page")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Next page" }));
    await waitFor(() =>
      expect(
        fetcher.mock.calls.some(([p]) => String(p).includes("cursor=next")),
      ).toBe(true),
    );
    expect(await screen.findByText(/Total count unavailable/)).toBeVisible();
  });
  it("exports the optional row ID only after it is shown", async () => {
    const user = userEvent.setup();
    mountExplorer(page, { permissions: ["read", "analyze"] });
    await screen.findByRole("button", { name: "Climate policy" });
    expect(screen.queryByRole("columnheader", { name: "Row ID" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Export rows" }));
    expect(screen.getByRole("dialog")).not.toHaveTextContent(/\bid\b/);
    await user.click(screen.getByRole("button", { name: "Close export" }));
    await user.click(screen.getByText("Columns"));
    const identity = screen.getByLabelText("Show Row ID");
    expect(identity).not.toBeChecked();
    await user.click(identity);
    expect(screen.getByRole("columnheader", { name: "Row ID" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Sort Row ID" })).toBeNull();
    await user.click(screen.getByText("Columns"));
    await user.click(screen.getByRole("button", { name: "Export rows" }));
    expect(screen.getByRole("dialog")).toHaveTextContent(/Columns: .*\bid\./);
  });
  it("refreshes a changed dataset without discarding filters", async () => {
    const user = userEvent.setup();
    mountExplorer({ ...page, refresh_required: true });
    await user.click(
      await screen.findByRole("button", { name: "Refresh results" }),
    );
    expect(screen.getByTestId("url")).toHaveTextContent("source=alpha");
  });
  it("commits search to the URL and clears old pagination", async () => {
    const user = userEvent.setup();
    mountExplorer();
    await user.type(screen.getByLabelText("Search articles"), "markets");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(screen.getByTestId("url")).toHaveTextContent("q=markets");
  });
});

it("shows an explicit empty state without replacement rows", async () => {
  mountExplorer({ ...page, items: [], next_cursor: null });
  expect(
    await screen.findByText("No observations in this window"),
  ).toBeVisible();
});
it("shows a request-tagged API failure without replacement rows", async () => {
  mountExplorer(page, { error: 503 });
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Query unavailable (request failure-r)",
  );
  expect(screen.queryByRole("table")).toBeNull();
});

it("keeps continuation windows stable when a relative-window URL is reopened later", async () => {
  const user = userEvent.setup(),
    fetcher = mountExplorer(page, { search: "?range=7d&source=alpha" });
  await screen.findByRole("button", { name: "Climate policy" });
  const first = new URL(
    String(
      fetcher.mock.calls.find(([path]) =>
        String(path).includes("/articles?"),
      )![0],
    ),
    "http://test",
  );
  await user.click(screen.getByRole("button", { name: "Next page" }));
  const reopened = decodeFilters(
    new URLSearchParams(screen.getByTestId("url").textContent!),
    new Date("2030-01-01T00:00:00Z"),
  );
  expect(reopened.from).toBe(first.searchParams.get("from"));
  expect(reopened.to).toBe(first.searchParams.get("to"));
});

it("preserves repeated list filters when applying an unchanged chart cohort", async () => {
  const user = userEvent.setup();
  mountExplorer(page, {
    search:
      "?category_labels=politics&category_labels=science&sentiment_labels[]=positive&sentiment_labels[]=negative",
  });
  expect(screen.getByLabelText("Categories")).toHaveValue("politics, science");
  await user.click(screen.getByRole("button", { name: "Apply filters" }));
  const parsed = decodeFilters(
    new URLSearchParams(screen.getByTestId("url").textContent!),
  );
  expect(parsed.category_labels).toEqual(["politics", "science"]);
  expect(parsed.sentiment_labels).toEqual(["positive", "negative"]);
});

function mountPagedShell() {
  return mountExplorer(page, {
    shell: true,
    search: "?range=7d&source=alpha",
    list: (params) => {
      const source = params.get("sources[]") ?? "alpha",
        cursor = params.get("cursor");
      return {
        ...page,
        items: [{ ...page.items[0], title: `${source} ${cursor ?? "first"}` }],
        next_cursor: !cursor
          ? `${source}-second`
          : cursor.endsWith("second")
            ? `${source}-third`
            : null,
      };
    },
  });
}
async function advanceTwoPages(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole("button", { name: "alpha first" });
  await user.click(screen.getByRole("button", { name: "Next page" }));
  await screen.findByRole("button", { name: "alpha alpha-second" });
  await user.click(screen.getByRole("button", { name: "Next page" }));
  await screen.findByRole("button", { name: "alpha alpha-third" });
}
it.each(["source", "range", "basis"])(
  "scopes Previous to the shell %s cohort after two forward pages",
  async (control) => {
    const user = userEvent.setup();
    mountPagedShell();
    await advanceTwoPages(user);
    if (control === "source") {
      const source = screen.getByLabelText("Source filter");
      await user.clear(source);
      await user.type(source, "beta");
      await user.tab();
    } else if (control === "range")
      await user.selectOptions(screen.getByLabelText("Time range"), "30d");
    else
      await user.selectOptions(
        screen.getByLabelText("Time basis"),
        "published",
      );
    await screen.findByRole("button", {
      name: control === "source" ? "beta first" : "alpha first",
    });
    expect(
      screen.getByRole("button", { name: "Previous page" }),
    ).toBeDisabled();
  },
);
it("synchronizes Previous with browser back and forward within a cohort", async () => {
  const user = userEvent.setup();
  mountPagedShell();
  await advanceTwoPages(user);
  await user.click(screen.getByRole("button", { name: "Browser back" }));
  await screen.findByRole("button", { name: "alpha alpha-second" });
  await user.click(screen.getByRole("button", { name: "Browser back" }));
  await screen.findByRole("button", { name: "alpha first" });
  expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Browser forward" }));
  await screen.findByRole("button", { name: "alpha alpha-second" });
  await user.click(screen.getByRole("button", { name: "Previous page" }));
  await screen.findByRole("button", { name: "alpha first" });
  expect(
    new URL(
      screen.getByTestId("url").textContent!,
      "http://test",
    ).searchParams.has("cursor"),
  ).toBe(false);
});
it("restores only the cursor history belonging to a browser history entry after a shell change", async () => {
  const user = userEvent.setup(),
    fetcher = mountPagedShell();
  await advanceTwoPages(user);
  const source = screen.getByLabelText("Source filter");
  await user.clear(source);
  await user.type(source, "beta");
  await user.tab();
  await screen.findByRole("button", { name: "beta first" });
  await user.click(screen.getByRole("button", { name: "Next page" }));
  await screen.findByRole("button", { name: "beta beta-second" });
  await user.click(screen.getByRole("button", { name: "Browser back" }));
  await screen.findByRole("button", { name: "beta first" });
  expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Browser back" }));
  await screen.findByRole("button", { name: "alpha alpha-second" });
  await user.click(screen.getByRole("button", { name: "Browser forward" }));
  await screen.findByRole("button", { name: "beta first" });
  expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Browser forward" }));
  await screen.findByRole("button", { name: "beta beta-second" });
  await user.click(screen.getByRole("button", { name: "Previous page" }));
  await screen.findByRole("button", { name: "beta first" });
  const calls = fetcher.mock.calls.map(
    ([input]) => new URL(String(input), "http://test"),
  );
  expect(
    calls.some(
      (url) =>
        url.searchParams.get("sources[]") === "beta" &&
        url.searchParams.get("cursor")?.startsWith("alpha-"),
    ),
  ).toBe(false);
});

it("normalizes cursor-independent cohorts across source aliases, array order and display timezone", () => {
  const bounds = "from=2026-10-01T00:00:00Z&to=2026-10-23T00:00:00Z";
  const left = decodeFilters(
    new URLSearchParams(bounds + "&source=alpha&source=beta&cursor=first"),
  );
  const right = decodeFilters(
    new URLSearchParams(
      bounds +
        "&sources[]=beta&sources[]=alpha&cursor=second&timezone=Asia/Tokyo",
    ),
  );
  expect(cohortIdentity(left)).toBe(cohortIdentity(right));
  expect(cohortIdentity({ ...right, limit: 25 })).not.toBe(
    cohortIdentity(left),
  );
});
