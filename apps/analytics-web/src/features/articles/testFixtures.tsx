import { vi } from "vitest";
import { render } from "@testing-library/react";
import { MemoryRouter, useLocation, useNavigate } from "react-router-dom";
import { AppProviders } from "../../app/providers";
import { ApiClient, type ArticleList, type ArticleDetail } from "../../lib/api";
import { AppRoutes } from "../../app/router";
import { ArticlesPage } from "./ArticlesPage";
export const item = {
  id: "latest_article:a",
  title: "Climate policy",
  source: "alpha",
  url: "https://example.test/a",
  text: "<script>alert(1)</script>",
  author: null,
  summary: null,
  revision_id: "rev",
  url_hash: "hash",
  observation_id: null,
  receipt_id: null,
  result_id: null,
  origin: "import",
  published_at: null,
  scraped_at: "2026-10-22T12:00:00Z",
  received_at: null,
  sentiment_label: null,
  sentiment_score: null,
  category_label: null,
  category_score: null,
  model_version_ids: null,
  has_error: false,
  quality_flags: [],
  provenance: null,
  inference_provenance: null,
  transport: null,
  receipt_status: "not_applicable",
  attempt_outcome: null,
  attempt_inferred_at: null,
  result_selection: "canonical_revision_result",
} as const;
export const page: ArticleList = {
  request_id: "r",
  as_of: "2026-10-22T12:00:00Z",
  observed_at: null,
  coverage: {
    imports: [],
    imports_truncated: false,
    retention: {},
    status: "incomplete",
    provenance: "partial",
    receipt_links: "partial",
    partitions: [],
    truncated: false,
  },
  warnings: [],
  watermark: "w",
  watermark_scope: "database",
  items: [{ ...item, quality_flags: [] }],
  next_cursor: "next",
  refresh_required: false,
  count: { type: "unavailable", value: null },
};
function Location() {
  return <output data-testid="url">{useLocation().search}</output>;
}
export function mountExplorer(
  response = page,
  overrides: {
    detail?: Partial<ArticleDetail["item"]>;
    fetchDetail?: (id: string) => Response | Promise<Response>;
    history?: ArticleList;
    error?: number;
    search?: string;
    shell?: boolean;
    permissions?: string[];
    list?: (params: URLSearchParams) => ArticleList;
  } = {},
) {
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(480);
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1000);
  const fetcher = vi.fn(async (input: RequestInfo | URL) => {
    const path = String(input);
    const detailMatch = path.match(/\/articles\/([^/?]+)$/);
    if (detailMatch && overrides.fetchDetail)
      return overrides.fetchDetail(decodeURIComponent(detailMatch[1]));
    const body = path.endsWith("/me")
      ? {
          request_id: "r",
          csrf_token: "csrf",
          user: { id: "u", email: "a@example.test", role: "admin" },
          permissions: overrides.permissions ?? ["read"],
          timezone: "UTC",
        }
      : /\/(lineage|revisions)\?/.test(path)
        ? (overrides.history ?? response)
        : path.endsWith("/capabilities")
          ? {
              auth_mode: "local",
              supported_fields: ["q"],
              unavailable_features: [],
              integrations: [],
            }
          : path.includes("/articles?") && overrides.list
            ? overrides.list(new URL(path, "http://test").searchParams)
            : path.includes("/articles/")
              ? { ...response, item: { ...item, ...overrides.detail } }
              : response;
    if (overrides.error && path.includes("/articles?"))
      return new Response(
        JSON.stringify({
          detail: "Query unavailable",
          request_id: "failure-r",
        }),
        { status: overrides.error },
      );
    return new Response(JSON.stringify(body));
  });
  render(
    <MemoryRouter
      initialEntries={[
        "/explore" +
          (overrides.search ??
            "?from=2026-10-01T00:00:00Z&to=2026-10-23T00:00:00Z&source=alpha"),
      ]}
    >
      <AppProviders client={new ApiClient(fetcher)}>
        {overrides.shell ? (
          <>
            <AppRoutes />
            <HistoryNavigation />
          </>
        ) : (
          <ArticlesPage />
        )}
        <Location />
      </AppProviders>
    </MemoryRouter>,
  );
  return fetcher;
}
function HistoryNavigation() {
  const navigate = useNavigate();
  return (
    <>
      <button onClick={() => navigate(-1)}>Browser back</button>
      <button onClick={() => navigate(1)}>Browser forward</button>
    </>
  );
}
