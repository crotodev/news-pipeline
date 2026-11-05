import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { AppProviders } from "../../app/providers";
import { ApiClient } from "../../lib/api";
import { SavedViews } from "./SavedViews";
import { Annotations } from "./Annotations";

const filters = {
  grain: "revision" as const,
  from: "2026-10-01T00:00:00Z",
  to: "2026-10-08T00:00:00Z",
  q: "climate",
  cohort: [
    {
      kind: "quality_rule" as const,
      rule: "missing_publication" as const,
      version: 1 as const,
    },
  ],
  sort: "title",
  limit: 25,
};
const columns = [
  { id: "title" as const, width: 360, visible: true },
  { id: "source" as const, width: 170, visible: false },
];
function mount(
  mode: "normal" | "conflict" | "failure" | "paging" = "normal",
  annotation = false,
) {
  let current: Record<string, unknown> | null = null;
  const calls: { path: string; options: RequestInit }[] = [];
  const fetcher = vi.fn(
    async (input: RequestInfo | URL, options: RequestInit = {}) => {
      const path = String(input);
      calls.push({ path, options });
      let body: unknown = { request_id: "r", items: current ? [current] : [] };
      let status = 200;
      if (path.endsWith("/me"))
        body = {
          request_id: "r",
          csrf_token: "csrf",
          user: { id: "owner", email: "a@example.test", role: "analyst" },
          permissions: ["read", "analyze"],
          timezone: "UTC",
        };
      else if (mode === "failure") {
        status = 503;
        body = { request_id: "failure-r", detail: "Workspace unavailable" };
      } else if (mode === "paging") {
        const cursor = new URL(path, "http://test").searchParams.get("cursor");
        body = {
          request_id: "r",
          items: [],
          next_cursor: cursor ? null : "opaque.signed-token",
          has_more: !cursor,
          refresh_required: !!cursor,
          watermark: cursor ? "changed" : "initial",
        };
      } else if (options.method === "POST") {
        current = {
          ...JSON.parse(String(options.body)),
          id: "saved-1",
          owner_id: "owner",
          version: 1,
          created_at: "2026-11-01T00:00:00Z",
          updated_at: "2026-11-01T00:00:00Z",
        };
        body = { request_id: "r", item: current };
      } else if (options.method === "PUT") {
        status = mode === "conflict" ? 409 : 200;
        body =
          status === 409
            ? {
                detail: "Resource changed; reload before saving",
                request_id: "conflict-r",
              }
            : { request_id: "r", item: { ...current, version: 2 } };
      } else if (annotation)
        body = {
          request_id: "r",
          items: [
            {
              id: "note",
              owner_id: "owner",
              version: 1,
              target_type: "run",
              target_id: "run-1",
              time_range: null,
              body: "<img src=x onerror=alert(1)> **literal**",
              created_at: "2026-11-01T00:00:00Z",
              updated_at: "2026-11-01T00:00:00Z",
            },
          ],
        };
      return new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      });
    },
  );
  const restore = vi.fn();
  render(
    <MemoryRouter>
      <AppProviders client={new ApiClient(fetcher)}>
        {annotation ? (
          <Annotations target={{ target_type: "run", target_id: "run-1" }} />
        ) : (
          <SavedViews filters={filters} columns={columns} onRestore={restore} />
        )}
      </AppProviders>
    </MemoryRouter>,
  );
  return { restore, calls };
}
describe("persisted analyst views", () => {
  it("saves and restores exact cohorts and actual column preferences through authenticated API", async () => {
    const user = userEvent.setup();
    const { restore, calls } = mount();
    await user.type(await screen.findByLabelText("View name"), "Morning desk");
    await user.click(screen.getByRole("button", { name: "Save new view" }));
    await user.click(
      await screen.findByRole("button", { name: "Restore Morning desk" }),
    );
    expect(restore).toHaveBeenCalledWith(
      expect.objectContaining({ filter_spec: filters, column_spec: columns }),
    );
    const saved = calls.find((c) => c.options.method === "POST")!;
    expect(JSON.parse(String(saved.options.body))).toMatchObject({
      filter_spec: filters,
      column_spec: columns,
      visibility: "private",
    });
    expect(new Headers(saved.options.headers).get("X-CSRF-Token")).toBe("csrf");
    expect(
      screen
        .getByRole("link", { name: "Open saved view link" })
        .getAttribute("href"),
    ).toBe("/explore?view=saved-1");
  });
  it("keeps the selected version and offers explicit reload after a competing edit", async () => {
    const user = userEvent.setup();
    const { calls } = mount("conflict");
    await user.type(await screen.findByLabelText("View name"), "Desk");
    await user.click(screen.getByRole("button", { name: "Save new view" }));
    await user.click(
      await screen.findByRole("button", { name: "Restore Desk" }),
    );
    await user.click(
      screen.getByRole("button", { name: "Update selected view" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /changed.*reload/i,
    );
    expect(
      screen.getByRole("button", { name: "Reload selected view" }),
    ).toBeVisible();
    expect(
      new Headers(
        calls.find((c) => c.options.method === "PUT")!.options.headers,
      ).get("If-Match"),
    ).toBe('"1"');
  });
  it("shows service failure with retry and no fabricated saved views", async () => {
    mount("failure");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Workspace unavailable",
    );
    expect(screen.getByRole("button", { name: "Try again" })).toBeVisible();
  });
  it("renders annotation content as plain text and never HTML or markdown", async () => {
    mount("normal", true);
    expect(
      await screen.findByText("<img src=x onerror=alert(1)> **literal**"),
    ).toBeVisible();
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("strong")).toBeNull();
  });
});

for (const annotation of [false, true]) {
  it(
    "uses opaque signed continuations and explicit refresh for " +
      (annotation ? "notes" : "saved views"),
    async () => {
      const user = userEvent.setup();
      const { calls } = mount("paging", annotation);
      const more = annotation ? "More notes" : "More views";
      const refresh = annotation ? "Refresh notes" : "Refresh saved views";
      await user.click(await screen.findByRole("button", { name: more }));
      expect(
        await screen.findByRole("button", { name: refresh }),
      ).toBeVisible();
      expect(
        calls.some(
          (c) =>
            new URL(c.path, "http://test").searchParams.get("cursor") ===
            "opaque.signed-token",
        ),
      ).toBe(true);
      expect(
        calls.some((c) =>
          new URL(c.path, "http://test").searchParams.has("offset"),
        ),
      ).toBe(false);
      expect(screen.getByRole("button", { name: more })).toBeDisabled();
      await user.click(screen.getByRole("button", { name: refresh }));
      await waitFor(() =>
        expect(screen.queryByRole("button", { name: refresh })).toBeNull(),
      );
      expect(screen.getByRole("button", { name: more })).toBeEnabled();
    },
  );
}
