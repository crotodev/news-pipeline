import { it, expect } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { AppProviders } from "../../app/providers";
import { AppRoutes } from "../../app/router";
import { ApiClient } from "../../lib/api";
import { formatInstant } from "../../lib/filters";
import { mountOperations } from "../operations/testFixtures";
import { AuditPage } from "./AuditPage";
import { Annotations } from "../workspace/Annotations";
const reply = (value: unknown, status = 200) =>
  new Response(JSON.stringify(value), { status });
const me = {
  request_id: "r",
  csrf_token: "c",
  user: { id: "u", email: "a@example.test", role: "admin" },
  permissions: ["read", "analyze", "admin"],
  timezone: "America/New_York",
  theme: "light",
};
it("restarts an expired audit continuation without a successful page", async () => {
  const calls: string[] = [];
  mountOperations(<AuditPage />, "/settings", (url) => {
    if (url.endsWith("/me")) return reply(me);
    calls.push(url);
    if (url.includes("cursor="))
      return reply(
        {
          status: 422,
          title: "Expired",
          detail: "Cursor expired",
          type: "cursor_expired",
          request_id: "r",
        },
        422,
      );
    return reply({ items: [], next_cursor: "expired" });
  });
  await userEvent.click(
    await screen.findByRole("button", { name: "Next page" }),
  );
  await userEvent.click(
    await screen.findByRole("button", { name: "Restart from first page" }),
  );
  await waitFor(() => expect(calls.at(-1)).toBe("/api/v1/audit"));
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});
it("formats audit timestamps in the saved zone on the DST transition", async () => {
  const at = "2026-11-01T06:30:00Z";
  mountOperations(<AuditPage />, "/settings", (url) =>
    url.endsWith("/me")
      ? reply(me)
      : reply({
          items: [
            {
              id: 1,
              created_at: at,
              action: "read",
              target: "test",
              actor_id: "u",
            },
          ],
        }),
  );
  expect(
    await screen.findByText(formatInstant(at, "America/New_York")),
  ).toBeVisible();
});
it("reloads a conflicting note before a deliberate versioned delete", async () => {
  let version = 1;
  const deleted: string[] = [];
  let direct = 0;
  const item = () => ({
    id: "note",
    body: "Version " + version,
    version,
    updated_at: "2026-11-01T06:30:00Z",
  });
  mountOperations(
    <Annotations target={{ target_type: "article", target_id: "fixed" }} />,
    "/explore",
    (url, options) => {
      if (url.endsWith("/me")) return reply(me);
      if (options?.method === "DELETE") {
        deleted.push((options.headers as Headers).get("If-Match")!);
        if (version === 1) {
          version = 2;
          return reply(
            {
              status: 409,
              title: "Conflict",
              detail: "Changed",
              type: "conflict",
              request_id: "r",
            },
            409,
          );
        }
        return reply({ deleted: true });
      }
      if (url.endsWith("/annotations/note")) {
        direct++;
        return reply({ item: item() });
      }
      return reply({ items: [item()] });
    },
  );
  await userEvent.click(
    await screen.findByRole("button", { name: "Delete note" }),
  );
  await userEvent.click(
    await screen.findByRole("button", {
      name: "Reload latest note before deleting again",
    }),
  );
  await screen.findByText("Version 2");
  expect(direct).toBe(1);
  expect(deleted).toEqual(['"1"']);
  await userEvent.click(screen.getByRole("button", { name: "Delete note" }));
  await waitFor(() => expect(deleted).toEqual(['"1"', '"2"']));
});
it("keeps a header theme change when the open form saves only a timezone edit", async () => {
  let theme = "light";
  const writes: Record<string, string>[] = [];
  const api = new ApiClient(async (input, options) => {
    const url = String(input);
    if (url.endsWith("/me")) return reply({ ...me, theme });
    if (url.endsWith("/preferences/theme")) {
      theme = JSON.parse(String(options?.body)).theme;
      return reply({ theme });
    }
    if (url.endsWith("/preferences")) {
      if (options?.method === "PUT") {
        const body = JSON.parse(String(options.body));
        writes.push(body);
        theme = body.theme;
      }
      return reply({ theme, timezone: "UTC", density: "comfortable" });
    }
    return reply({ items: [], integrations: [], unavailable_features: [] });
  });
  render(
    <MemoryRouter initialEntries={["/settings"]}>
      <AppProviders client={api}>
        <AppRoutes />
      </AppProviders>
    </MemoryRouter>,
  );
  await screen.findByLabelText("Display timezone");
  await userEvent.clear(screen.getByLabelText("Display timezone"));
  await userEvent.type(screen.getByLabelText("Display timezone"), "Asia/Tokyo");
  await userEvent.selectOptions(
    screen.getByLabelText("Theme", { exact: true }),
    "dark",
  );
  await waitFor(() =>
    expect(screen.getByLabelText("Preferred theme")).toHaveValue("dark"),
  );
  expect(screen.getByLabelText("Display timezone")).toHaveValue("Asia/Tokyo");
  await userEvent.clear(screen.getByLabelText("Display timezone"));
  await userEvent.type(
    screen.getByLabelText("Display timezone"),
    "America/New_York",
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Save preferences" }),
  );
  await waitFor(() =>
    expect(writes).toEqual([
      { theme: "dark", timezone: "America/New_York", density: "comfortable" },
    ]),
  );
});
