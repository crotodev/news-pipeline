import { describe, it, expect } from "vitest";
import { articleParams } from "../../lib/api";
import { decodeFilters, patchFilters, cohortIdentity } from "./filterCodec";
import { navigationSearch } from "../../lib/filters";

const cohort = [
  {
    kind: "labels",
    field: "source",
    operator: "not_in",
    values: ["alpha"],
    include_null: true,
  },
  {
    kind: "confidence",
    field: "sentiment_score",
    lower: 0.5,
    upper: 1,
    upper_inclusive: true,
    missing: false,
  },
  { kind: "model_version", model_kind: "sentiment", version: null },
];
describe("exact analytical cohort URLs", () => {
  it("preserves typed predicates through table transport, URL edits and identity", () => {
    const params = new URLSearchParams({ cohort: JSON.stringify(cohort) });
    const decoded = decodeFilters(params);
    expect(decoded.cohort).toEqual(cohort);
    expect(articleParams(decoded).get("cohort")).toBe(JSON.stringify(cohort));
    expect(
      decodeFilters(patchFilters(params, { q: "Climate" })).cohort,
    ).toEqual(cohort);
    expect(
      decodeFilters(new URLSearchParams(navigationSearch(params.toString())))
        .cohort,
    ).toEqual(cohort);
    expect(cohortIdentity(decoded)).not.toBe(
      cohortIdentity({ ...decoded, cohort: [] }),
    );
  });
  it.each([
    "not-json",
    "{}",
    JSON.stringify(Array(9).fill(cohort[0])),
    JSON.stringify([{ ...cohort[0], field: "text" }]),
    JSON.stringify([{ ...cohort[0], operator: "sql" }]),
    JSON.stringify([{ ...cohort[0], arbitrary: true }]),
    JSON.stringify([{ ...cohort[0], values: Array(51).fill("a") }]),
    JSON.stringify([{ ...cohort[1], lower: 1, upper: 0 }]),
    JSON.stringify([{ ...cohort[1], upper: 0.9 }]),
    JSON.stringify([{ ...cohort[2], model_kind: "path.any" }]),
    JSON.stringify([{ ...cohort[0], values: Array(50).fill("é".repeat(80)) }]),
  ])("rejects unsupported cohort %s", (value) => {
    expect(() =>
      decodeFilters(new URLSearchParams({ cohort: value })),
    ).toThrow();
  });
});
