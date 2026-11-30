import { expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { LlmAnalysisPanel } from "./LlmAnalysisPanel";

it("renders retained structured output and metadata as text", () => {
  const html = "<img src=x onerror=alert(1)>";
  render(
    <LlmAnalysisPanel
      timezone="UTC"
      analysis={{
        status: "available",
        model: html,
        inferred_at: "2026-10-17T12:00:03Z",
        schema_version: 1,
        analysis: {
          summary: html,
          key_points: [html],
          entities: ["Example Inc."],
          sentiment: "Mixed",
          caveats: ["Limited context"],
        },
        raw_analysis: "AUTHORIZED_JSON_TAB_ONLY",
      }}
    />,
  );
  expect(
    screen.getByRole("region", { name: "Full-article analysis" }),
  ).toBeVisible();
  expect(screen.getAllByText(html)).toHaveLength(3);
  expect(screen.getByText("Example Inc.")).toBeVisible();
  expect(screen.getByText("Mixed")).toBeVisible();
  expect(screen.getByText("Limited context")).toBeVisible();
  expect(document.querySelector("time")).toHaveAttribute(
    "datetime",
    "2026-10-17T12:00:03Z",
  );
  expect(document.querySelector("img")).toBeNull();
  expect(screen.queryByText("AUTHORIZED_JSON_TAB_ONLY")).toBeNull();
});

it.each([
  ["unavailable", "No analysis evidence is available for this selection."],
  ["disabled", "Ollama analysis was disabled for this record."],
  ["expired", "The selected analysis receipt's payload has expired."],
  ["malformed", "The retained analysis is malformed or incomplete."],
  [
    "unknown_version",
    "The retained analysis uses an unsupported schema version.",
  ],
  ["too_large", "The retained analysis exceeds the display size limit."],
] as const)("explains the %s state", (status, message) => {
  render(<LlmAnalysisPanel timezone="UTC" analysis={{ status }} />);
  expect(screen.getByText(message)).toBeVisible();
  expect(screen.queryByRole("heading", { name: "Summary" })).toBeNull();
});

it("renders a recorded failure as text", () => {
  render(
    <LlmAnalysisPanel
      timezone="UTC"
      analysis={{ status: "error", error: "<script>recorded failure</script>" }}
    />,
  );
  expect(
    screen.getByText("An Ollama analysis failure was recorded."),
  ).toBeVisible();
  expect(screen.getByText("<script>recorded failure</script>")).toBeVisible();
  expect(document.querySelector("script")).toBeNull();
});

it("treats detail responses without the optional field as unavailable", () => {
  render(<LlmAnalysisPanel timezone="UTC" />);
  expect(
    screen.getByText("No analysis evidence is available for this selection."),
  ).toBeVisible();
});
