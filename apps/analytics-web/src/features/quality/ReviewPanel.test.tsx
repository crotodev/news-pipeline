import { it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AppProviders } from "../../app/providers";
import { ApiClient } from "../../lib/api";
import { ReviewPanel } from "./ReviewPanel";
import { item, page } from "../articles/testFixtures";
const sample = {
  filters: {
    from: "2026-11-01T00:00:00Z",
    to: "2026-11-05T00:00:00Z",
    grain: "revision" as const,
    time_basis: "received" as const,
  },
  watermark: "reported",
  rule_version: 1 as const,
};
function review(
  id: string,
  model: string | null,
  version: number,
  actual: string | null = model,
) {
  return {
    id,
    dimension: "sentiment",
    revision_id: "rev",
    model_version_id: model,
    version,
    label: "neutral",
    reviewer_id: "other",
    reviewed_at: "2026-11-04T10:00:00Z",
    sample_provenance: { model_version_ids: { sentiment: actual } },
  };
}
function mountPanel(
  items: ReturnType<typeof review>[],
  model: string | null = "model-B",
  conflict = false,
) {
  const posts: Record<string, any>[] = [];
  const histories: string[] = [];
  let replaced = false;
  const evidence = {
    ...item,
    id: "latest_article:a",
    revision_id: "rev",
    result_id: "result-B",
    model_version_ids: model ? { sentiment: model, topic: null } : null,
    text: "Displayed body",
  };
  const fetcher = vi.fn(
    async (url: RequestInfo | URL, options?: RequestInit) => {
      const path = String(url);
      let body: unknown;
      let status = 200;
      if (path.endsWith("/me"))
        body = {
          request_id: "r",
          csrf_token: "csrf",
          user: { id: "u", email: "u@example.test", role: "analyst" },
          permissions: ["read", "analyze"],
          timezone: "UTC",
        };
      else if (path.includes("/articles/"))
        body = {
          ...page,
          item: replaced
            ? {
                ...evidence,
                revision_id: "new-rev",
                result_id: "new-result",
                text: "Replacement body",
              }
            : evidence,
        };
      else if (path.includes("/reviews?")) {
        histories.push(path);
        body = {
          request_id: "r",
          items,
          history: items,
          history_truncated: false,
        };
      } else {
        const spec = JSON.parse(String(options?.body));
        posts.push(spec);
        if (conflict && !replaced) {
          replaced = true;
          status = 409;
          body = {
            status: 409,
            request_id: "r",
            type: "urn:news-analytics:problem:review_evidence_changed",
            detail: "Displayed evidence changed",
          };
        } else
          body = {
            request_id: "r",
            item: {
              ...review("saved", model, spec.expected_version + 1),
              revision_id: replaced ? "new-rev" : "rev",
            },
          };
      }
      return new Response(JSON.stringify(body), { status });
    },
  );
  render(
    <AppProviders client={new ApiClient(fetcher as typeof fetch)}>
      <ReviewPanel
        articleId="latest_article:a"
        revisionId="rev"
        sample={sample}
      />
    </AppProviders>,
  );
  return { posts, histories };
}
it.each([
  {
    name: "different registered model creates",
    items: [review("model-A-review", "model-A", 9)],
    displayed: "model-B",
    id: null,
    version: 0,
  },
  {
    name: "matching registered model updates despite newer other-model row",
    items: [
      review("model-A-review", "model-A", 9),
      review("model-B-review", "model-B", 3),
    ],
    displayed: "model-B",
    id: "model-B-review",
    version: 3,
  },
  {
    name: "matching legacy null-FK actual version updates",
    items: [
      review("legacy-A", null, 8, "legacy-A"),
      review("legacy-B", null, 4, "legacy-B"),
    ],
    displayed: "legacy-B",
    id: "legacy-B",
    version: 4,
  },
  {
    name: "different legacy null-FK version creates",
    items: [review("legacy-A", null, 8, "legacy-A")],
    displayed: "legacy-B",
    id: null,
    version: 0,
  },
  {
    name: "explicit unknown model updates only unknown context",
    items: [
      review("model-A-review", "model-A", 9),
      review("unknown", null, 2, null),
    ],
    displayed: null,
    id: "unknown",
    version: 2,
  },
])("$name", async ({ items, displayed, id, version }) => {
  const { posts } = mountPanel(items, displayed);
  await userEvent.type(
    await screen.findByLabelText("Reviewed label", { exact: true }),
    "negative",
  );
  const button = screen.getByRole("button", { name: "Save reviewed label" });
  await waitFor(() => expect(button).toBeEnabled());
  await userEvent.click(button);
  await waitFor(() => expect(posts).toHaveLength(1));
  expect(posts[0]).toMatchObject({
    review_id: id,
    expected_version: version,
    expected_evidence: {
      revision_id: "rev",
      result_id: "result-B",
      model_version_ids: displayed
        ? { sentiment: displayed, topic: null }
        : null,
    },
  });
});
it("evidence conflict reloads displayed evidence and its revision history, clears the unseen label and never resubmits automatically", async () => {
  const { posts, histories } = mountPanel([], "model-B", true);
  await userEvent.type(
    await screen.findByLabelText("Reviewed label", { exact: true }),
    "negative",
  );
  const button = screen.getByRole("button", { name: "Save reviewed label" });
  await waitFor(() => expect(button).toBeEnabled());
  await userEvent.click(button);
  expect(await screen.findByText("Replacement body")).toBeVisible();
  await waitFor(() =>
    expect(histories.some((x) => x.includes("revision_id=new-rev"))).toBe(true),
  );
  expect(screen.getByLabelText("Reviewed label", { exact: true })).toHaveValue(
    "",
  );
  expect(button).toBeDisabled();
  expect(posts).toHaveLength(1);
  expect(screen.getByRole("alert")).toHaveTextContent(/evidence changed/i);
  await userEvent.type(
    screen.getByLabelText("Reviewed label", { exact: true }),
    "positive",
  );
  await userEvent.click(button);
  await waitFor(() => expect(posts).toHaveLength(2));
  expect(posts[1].expected_evidence).toMatchObject({
    revision_id: "new-rev",
    result_id: "new-result",
  });
  expect(posts[1].label).toBe("positive");
});
