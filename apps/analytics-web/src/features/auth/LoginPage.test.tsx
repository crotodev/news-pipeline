import { render, screen, waitFor } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { AppProviders } from "../../app/providers";
import { AppRoutes } from "../../app/router";
import { ApiClient } from "../../lib/api";
describe("local sign in", () => {
  it("handles typed bootstrap pending and submits new_password without persisting secrets", async () => {
    let authenticated = false;
    const bodies: Record<string, unknown>[] = [];
    const fetcher = vi
      .fn()
      .mockImplementation((path: string, options: RequestInit = {}) => {
        if (path.endsWith("/me"))
          return Promise.resolve(
            new Response(
              JSON.stringify(
                authenticated
                  ? {
                      request_id: "r",
                      csrf_token: "csrf",
                      permissions: ["read"],
                      timezone: "UTC",
                      user: {
                        id: "u",
                        email: "first@example.test",
                        role: "admin",
                      },
                    }
                  : { detail: "Sign in required" },
              ),
              { status: authenticated ? 200 : 401 },
            ),
          );
        if (path.endsWith("/auth/login")) {
          const body = JSON.parse(String(options.body));
          bodies.push(body);
          if (!body.new_password)
            return Promise.resolve(
              new Response(
                JSON.stringify({
                  type: "urn:news-analytics:problem:bootstrap_password_required",
                  detail: "Choose a new password",
                }),
                { status: 422 },
              ),
            );
          authenticated = true;
          return Promise.resolve(
            new Response(
              JSON.stringify({ request_id: "r", csrf_token: "new-csrf" }),
            ),
          );
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              auth_mode: "local",
              supported_fields: [],
              unavailable_features: [],
              integrations: [],
            }),
          ),
        );
      });
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/explore?range=24h"]}>
        <AppProviders client={new ApiClient(fetcher)}>
          <AppRoutes />
        </AppProviders>
      </MemoryRouter>,
    );
    await screen.findByRole("heading", { name: "Sign in to your workspace" });
    await user.type(
      screen.getByLabelText("Email address"),
      "first@example.test",
    );
    await user.type(screen.getByLabelText("Password"), "generated-secret");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    const password = await screen.findByLabelText("New password", {
      exact: false,
    });
    await waitFor(() => expect(password).toHaveFocus());
    await user.type(password, "different-password-123");
    await user.click(
      screen.getByRole("button", { name: "Set password & sign in" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Explore", level: 1 }),
    ).toBeVisible();
    expect(bodies).toEqual([
      { email: "first@example.test", password: "generated-secret" },
      {
        email: "first@example.test",
        password: "generated-secret",
        new_password: "different-password-123",
      },
    ]);
    expect(JSON.stringify(localStorage)).not.toContain("generated-secret");
    expect(JSON.stringify(localStorage)).not.toContain("csrf");
    expect(screen.getByLabelText("Time range")).toHaveValue("24h");
  });
  it("opens provider sign-in and hides ordinary local credentials in shared mode", async () => {
    const api = new ApiClient(
      vi
        .fn()
        .mockImplementation(
          async () =>
            new Response(
              JSON.stringify({ detail: "Authentication required" }),
              { status: 401, headers: { "X-Analytics-Sign-In": "oidc" } },
            ),
        ),
    );
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AppProviders client={api}>
          <AppRoutes />
        </AppProviders>
      </MemoryRouter>,
    );
    expect(
      await screen.findByRole("link", {
        name: "Sign in with your identity provider",
      }),
    ).toHaveAttribute("href", "/api/v1/auth/oidc/start");
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
  });
  it("shows unavailable local login truthfully when the server rejects OIDC mode", async () => {
    const api = new ApiClient(
      vi.fn().mockImplementation((path: string) =>
        Promise.resolve(
          new Response(
            JSON.stringify(
              path.endsWith("/auth/login")
                ? {
                    type: "urn:news-analytics:problem:local_login_unavailable",
                    detail: "Local login is unavailable",
                  }
                : { detail: "Sign in required" },
            ),
            { status: path.endsWith("/auth/login") ? 403 : 401 },
          ),
        ),
      ),
    );
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AppProviders client={api}>
          <AppRoutes />
        </AppProviders>
      </MemoryRouter>,
    );
    await user.type(
      await screen.findByLabelText("Email address"),
      "a@example.test",
    );
    await user.type(screen.getByLabelText("Password"), "some-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Local login is unavailable",
    );
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
  });
});
