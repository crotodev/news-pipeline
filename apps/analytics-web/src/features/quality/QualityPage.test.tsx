import { it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { AppProviders } from "../../app/providers";
import { ApiClient } from "../../lib/api";
import { QualityPage } from "./QualityPage";
import { ReviewPanel } from "./ReviewPanel";
import { page, item } from "../articles/testFixtures";
const filters = {
  from: "2026-10-21T00:00:00Z",
  to: "2026-10-23T00:00:00Z",
  grain: "revision" as const,
  time_basis: "received" as const,
};
function mount(
  element: React.ReactNode,
  permissions = ["read", "analyze"],
  fail = false,
) {
  const fetcher = vi.fn(
    async (url: RequestInfo | URL, options?: RequestInit) => {
      const p = String(url);
      const body = p.endsWith("/me")
        ? {
            request_id: "r",
            csrf_token: "csrf",
            user: { id: "u", email: "a@example.test", role: "analyst" },
            permissions,
            timezone: "UTC",
          }
        : p.includes("/quality?")
          ? {
              ...page,
              filters,
              rule_version: 1,
              sample_count: 1,
              sources: [],
              sources_truncated: false,
              findings: [
                {
                  rule: "missing_publication",
                  title: "Missing publication date",
                  version: 1,
                  state: "ok",
                  sample_count: 1,
                  eligible_count: 1,
                  evidence_scope: "selected_row",
                  drilldown: {
                    ...filters,
                    cohort: [
                      {
                        kind: "quality_rule",
                        rule: "missing_publication",
                        version: 1,
                      },
                    ],
                  },
                },
              ],
            }
          : p.includes("/articles?")
            ? page
            : p.includes("/reviews?")
              ? {
                  request_id: "r",
                  items: [],
                  history: [],
                  history_truncated: false,
                }
              : p.endsWith("/reviews")
                ? {
                    request_id: "r",
                    item: {
                      id: "label1",
                      version: 1,
                      label: "negative",
                      reviewer_id: "u",
                      dimension: "sentiment",
                      sample_provenance: {},
                    },
                    history: [],
                  }
                : { ...page, item };
      return new Response(
        JSON.stringify(
          fail && p.includes("/quality?")
            ? { detail: "Quality unavailable", request_id: "fail-r" }
            : body,
        ),
        { status: fail && p.includes("/quality?") ? 503 : 200 },
      );
    },
  );
  render(
    <MemoryRouter
      initialEntries={["/quality?grain=revision&time_basis=received"]}
    >
      <AppProviders client={new ApiClient(fetcher as typeof fetch)}>
        {element}
      </AppProviders>
    </MemoryRouter>,
  );
  return fetcher;
}
it("opens exact quality cohort records", async () => {
  const f = mount(<QualityPage />);
  await userEvent.click(
    await screen.findByRole("button", {
      name: "Inspect Missing publication date",
    }),
  );
  expect(await screen.findByText("Climate policy")).toBeVisible();
  expect(
    f.mock.calls.some(
      ([u]) =>
        String(u).includes("/articles?") &&
        decodeURIComponent(String(u)).includes("quality_rule"),
    ),
  ).toBe(true);
});
it("shows live failure without replacement counts", async () => {
  mount(<QualityPage />, ["read"], true);
  expect(await screen.findByText(/Quality unavailable/)).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Inspect Missing publication date" }),
  ).toBeNull();
});
it("gates review writes with analyze permission", async () => {
  mount(
    <ReviewPanel
      articleId="revision:rev"
      sample={{ filters, watermark: "w", rule_version: 1 }}
    />,
    ["read"],
  );
  expect(
    await screen.findByText(/Analyze permission is required/),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Save reviewed label" }),
  ).toBeNull();
});
it("submits exact sample context and CSRF via ApiClient", async () => {
  const f = mount(
    <ReviewPanel
      articleId="revision:rev"
      sample={{ filters, watermark: "w", rule_version: 1 }}
    />,
  );
  await userEvent.type(
    await screen.findByLabelText("Reviewed label"),
    "negative",
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Save reviewed label" }),
  );
  expect(await screen.findByText(/Saved version 1/)).toBeVisible();
  const m = f.mock.calls.find(
    ([u, o]) => String(u).endsWith("/reviews") && o?.method === "POST",
  );
  expect(JSON.parse(String(m?.[1]?.body))).toMatchObject({
    article_id: "revision:rev",
    expected_version: 0,
    expected_evidence: {
      revision_id: item.revision_id,
      result_id: item.result_id,
      model_version_ids: item.model_version_ids,
    },
    label: "negative",
    sample: { filters, rule_version: 1 },
  });
  expect(new Headers(m?.[1]?.headers).get("X-CSRF-Token")).toBe("csrf");
});

it("shows article detail as plain text for human review without executing markup", async () => {
  mount(
    <ReviewPanel
      articleId="revision:rev"
      sample={{ filters, watermark: "w", rule_version: 1 }}
    />,
  );
  expect(await screen.findByText("<script>alert(1)</script>")).toBeVisible();
  expect(document.querySelector(".quality-review script")).toBeNull();
});
