import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { AppProviders } from "../app/providers";
import { AppRoutes } from "../app/router";
import { ApiClient } from "../lib/api";
import { DataState } from "./DataState";
import { formatInstant } from "../lib/filters";
const identity = {
  request_id: "r",
  csrf_token: "csrf",
  user: { id: "u", email: "operator@example.test", role: "admin" },
  permissions: ["read"],
  timezone: "UTC",
};
function mount(auth = true, url = "/overview", mode = "local") {
  const api = new ApiClient(
    vi.fn().mockImplementation((path: string) =>
      Promise.resolve(
        new Response(
          JSON.stringify(
            path.endsWith("/me")
              ? auth
                ? identity
                : { detail: "Sign in required" }
              : /\/api\/v1\/(views|annotations)\?/.test(path)
                ? { request_id: "fixture-r", items: [], has_more: false }
                : /\/api\/v1\/(overview|streaming|sources|events)(?:[/?]|$)/.test(
                      path,
                    )
                  ? {
                      request_id: "fixture-r",
                      as_of: new Date().toISOString(),
                      observed_at: null,
                      items: [],
                      next_cursor: null,
                      failures: [],
                      stages: [],
                      incidents_available: false,
                      metrics: {
                        state: "unavailable",
                        observed_at: null,
                        reason: "prometheus_unconfigured",
                        series: [],
                      },
                      backlog: null,
                      analytics_lag: null,
                    }
                  : path.includes("/articles?")
                    ? {
                        request_id: "fixture-r",
                        as_of: "2026-10-23T00:00:00Z",
                        observed_at: null,
                        coverage: {
                          status: "unknown",
                          provenance: "partial",
                          receipt_links: "partial",
                          partitions: [],
                          truncated: false,
                        },
                        warnings: [],
                        watermark: "fixture-w",
                        watermark_scope: "database",
                        items: [],
                        next_cursor: null,
                        refresh_required: false,
                        count: { type: "unavailable", value: null },
                      }
                    : {
                        auth_mode: mode === "local" ? "local" : "oidc",
                        supported_fields: ["from", "to"],
                        unavailable_features: ["operational_events"],
                        integrations: [],
                      },
          ),
          {
            status: (path.endsWith("/me") && !auth) || path.endsWith("/expired-resource") ? 401 : 200,
            headers: path.endsWith("/me") ? { "X-Analytics-Sign-In": mode } : {},
          },
        ),
      ),
    ),
  );
  render(
    <MemoryRouter initialEntries={[url]}>
      <AppProviders client={api}>
        <AppRoutes />
        <Location />
      </AppProviders>
    </MemoryRouter>,
  );
  return api;
}
function Location() {
  return (
    <output data-testid="location">
      {useLocation().pathname + useLocation().search}
    </output>
  );
}
beforeEach(() => localStorage.clear());
describe("console shell", () => {
  it("protects workspace navigation", async () => {
    mount(false, "/sources");
    expect(
      await screen.findByRole("heading", { name: "Sign in to your workspace" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("navigation", { name: "Workspace" }),
    ).not.toBeInTheDocument();
  });
  it("offers keyboard skip and retains filters across routes", async () => {
    const user = userEvent.setup();
    mount(true, "/overview?source=Reuters&timezone=UTC");
    await screen.findByRole("navigation", { name: "Workspace" });
    await user.tab();
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveFocus();
    await user.click(screen.getByRole("link", { name: /Explore/ }));
    expect(screen.getByTestId("location")).toHaveTextContent(
      "/explore?source=Reuters&timezone=UTC",
    );
  });
  it("persists theme and shareable controls", async () => {
    const user = userEvent.setup();
    mount();
    await screen.findByLabelText("Theme");
    await user.selectOptions(screen.getByLabelText("Theme"), "dark");
    expect(localStorage.getItem("analytics-theme")).toBe("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    await user.selectOptions(screen.getByLabelText("Time basis"), "published");
    await user.selectOptions(
      screen.getByLabelText("Compare period"),
      "previous",
    );
    expect(screen.getByTestId("location")).toHaveTextContent(
      "time_basis=published",
    );
    expect(screen.getByTestId("location")).toHaveTextContent(
      "compare=previous",
    );
  });
  it("removes protected content on expiry", async () => {
    const api = mount();
    await screen.findByRole("navigation", { name: "Workspace" });
    act(() => api.onExpired?.());
    expect(
      await screen.findByText("Your session expired. Sign in again."),
    ).toBeVisible();
    expect(
      screen.queryByRole("navigation", { name: "Workspace" }),
    ).not.toBeInTheDocument();
  });
  it.each(["logout", "expiry"])("restores provider sign-in after authenticated startup and %s", async (event) => {
    const api = mount(true, "/overview", "oidc");
    await screen.findByRole("navigation", { name: "Workspace" });
    if (event === "logout") {
      await userEvent.setup().click(screen.getByRole("button", { name: "Sign out" }));
    } else {
      await act(async () => {
        await expect(api.request("/expired-resource")).rejects.toMatchObject({ problem: { status: 401 } });
      });
    }
    expect(await screen.findByRole("link", { name: "Sign in with your identity provider" }))
      .toHaveAttribute("href", "/api/v1/auth/oidc/start");
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
  });
  it("distinguishes observation states", () => {
    for (const state of [
      "loading",
      "error",
      "stale",
      "empty",
      "disconnected",
      "insufficient-history",
      "unavailable",
    ] as const) {
      const { unmount } = render(<DataState state={state} observedAt={null} />);
      expect(screen.getByTestId("data-state")).toHaveAttribute(
        "data-state",
        state,
      );
      expect(screen.getByText(/Observation time unknown/)).toBeVisible();
      unmount();
    }
  });
  it("converts UTC instants to explicit display timezone", () => {
    expect(formatInstant("2026-10-22T12:00:00Z", "America/New_York")).toContain(
      "08:00",
    );
    expect(formatInstant("2026-10-22T12:00:00Z", "UTC")).toContain("12:00");
  });
  it("focuses heading on route navigation", async () => {
    const user = userEvent.setup();
    mount();
    await screen.findByRole("navigation", { name: "Workspace" });
    await user.click(screen.getByRole("link", { name: /Sources/ }));
    await waitFor(() =>
      expect(
        screen.getByRole("heading", { name: "Sources", level: 1 }),
      ).toHaveFocus(),
    );
  });
});

it("commits comma-separated sources to shareable URLs and clears old cursors", async () => {
  const user = userEvent.setup();
  mount(true, "/overview?cursor=old");
  const source = await screen.findByLabelText("Source filter");
  await user.type(source, "Reuters, AP");
  await user.tab();
  expect(screen.getByTestId("location")).toHaveTextContent(
    "source=Reuters&source=AP",
  );
  expect(screen.getByTestId("location")).not.toHaveTextContent("cursor=");
});

it("preserves global filters when the index redirects to Overview", async () => {
  mount(true, "/?range=24h&source=Reuters");
  await screen.findByRole("heading", { name: "Overview", level: 1 });
  expect(screen.getByTestId("location")).toHaveTextContent(
    "/overview?range=24h&source=Reuters",
  );
});
it("keeps one main landmark on unknown routes", async () => {
  mount(true, "/missing");
  await screen.findByRole("heading", { name: "Page not found" });
  expect(screen.getAllByRole("main")).toHaveLength(1);
});
