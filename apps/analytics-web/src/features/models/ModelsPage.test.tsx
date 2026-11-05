import { screen, fireEvent } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { mountOperations } from "../operations/testFixtures";
import { ModelsPage } from "./ModelsPage";
import { ModelDetail } from "./ModelDetail";
const envelope = {
  request_id: "r",
  as_of: new Date().toISOString(),
  observed_at: null,
  coverage: { status: "unknown" },
  warnings: [],
  watermark: "w",
  watermark_scope: "database",
};
const model = {
  id: "a".repeat(64),
  kind: "topic",
  artifact_hash: "a".repeat(64),
  labels: ["Company", "Artist"],
  version_state: "known",
  role: "serving",
  source: "local_inventory",
  training_link_state: "unknown",
  tokenizer_version: null,
  config_version: null,
  preprocessing_version: null,
};
describe("model catalog", () => {
  it("shows DBpedia vocabulary verbatim and preserves unknown linkage", async () => {
    mountOperations(<ModelsPage />, "/models", (url) =>
      url.includes("/models")
        ? Response.json({ ...envelope, items: [model], truncated: false })
        : url.includes("/training-runs")
          ? Response.json({ ...envelope, items: [], truncated: false })
          : undefined,
    );
    expect(await screen.findByText("Company")).toBeInTheDocument();
    expect(screen.getByText("Artist")).toBeInTheDocument();
    expect(screen.getByText("Training link unknown")).toBeInTheDocument();
  });
  it("failed catalog never displays fabricated models", async () => {
    mountOperations(<ModelsPage />, "/models", (url) =>
      url.includes("/models")
        ? Response.json({ detail: "offline" }, { status: 503 })
        : url.includes("/training-runs")
          ? Response.json({ ...envelope, items: [], truncated: false })
          : undefined,
    );
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByText("Company")).not.toBeInTheDocument();
  });
});

it("evaluates only manually selected immutable review versions and replaces duplicate prediction choices", async () => {
  const id = model.id;
  const choices = [1, 2].map((version) => ({
    review_id: "review-1",
    version,
    revision_id: "rev-1",
    result_id: "prediction-1",
    label: version === 1 ? "Artist" : "Company",
    dimension: "category",
    reviewed_at: "2026-11-04T00:00:00Z",
  }));
  const unavailable = {
    state: "unavailable",
    reason: "insufficient_samples",
    sample_counts: [1, 0],
    minimum_samples: 30,
    smoothing_alpha: 0.5,
    logarithm_base: 2,
    current_counts: [1, 0],
    baseline_counts: [0, 0],
    divergence: null,
  };
  const calls = mountOperations(
    <ModelDetail id={id} filters={{ grain: "revision" }} />,
    "/models",
    (url) => {
      if (url.includes("/evaluation?"))
        return Response.json({
          ...envelope,
          model_version_id: id,
          dimension: "category",
          selection: [{ review_id: "review-1", version: 2 }],
          selection_policy: "client_selected_no_probability_claim",
          evidence_policy: "immutable_review_version_exact_prediction_context",
          sample_count: 1,
          accuracy: 1,
          matrix: [{ actual: "Company", predicted: "Company", count: 1 }],
          selected: [],
          excluded: [],
        });
      if (url.includes("/drift?"))
        return Response.json({
          ...envelope,
          model_version_id: id,
          kind: "topic",
          filters: { from: "2026-11-03T00:00:00Z", to: "2026-11-04T00:00:00Z" },
          baseline_filters: {
            from: "2026-11-02T00:00:00Z",
            to: "2026-11-03T00:00:00Z",
          },
          labels: ["Company", "Artist"],
          bins: [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1],
          category: unavailable,
          confidence: {
            ...unavailable,
            current_counts: Array(10).fill(0),
            baseline_counts: Array(10).fill(0),
          },
          current_rows: 1,
          baseline_rows: 0,
          excluded_labels: [0, 0],
          excluded_confidence: [0, 0],
        });
      if (url.includes("/models/"))
        return Response.json({
          ...envelope,
          item: model,
          review_choices: choices,
          reviews_truncated: false,
        });
    },
  );
  const checkboxes = await screen.findAllByRole("checkbox");
  expect(
    screen.getByRole("button", { name: "Evaluate selected reviews (0)" }),
  ).toBeDisabled();
  expect(
    calls.mock.calls.filter((c) => String(c[0]).includes("/evaluation?")),
  ).toHaveLength(0);
  fireEvent.click(checkboxes[0]);
  fireEvent.click(checkboxes[1]);
  expect(checkboxes[0]).not.toBeChecked();
  expect(checkboxes[1]).toBeChecked();
  fireEvent.click(
    screen.getByRole("button", { name: "Evaluate selected reviews (1)" }),
  );
  expect(await screen.findByText(/sample accuracy 100.0%/)).toBeInTheDocument();
  const request = calls.mock.calls.find((c) =>
    String(c[0]).includes("/evaluation?"),
  )!;
  expect(
    JSON.parse(
      new URL(String(request[0]), "http://test").searchParams.get("selection")!,
    ),
  ).toEqual([{ review_id: "review-1", version: 2 }]);
  expect(
    screen.getByText(/hand-selected retained history sample/),
  ).toBeInTheDocument();
});
