import type { ArticleQuery } from "../../lib/api";
import { readFilters, resolveWindow } from "../../lib/filters";
const lists = [
  "sources",
  "category_labels",
  "sentiment_labels",
  "quality_flags",
  "model_version_ids",
] as const;
const scores = [
  "sentiment_score_min",
  "sentiment_score_max",
  "category_score_min",
  "category_score_max",
] as const;
export function decodeFilters(
  params: URLSearchParams,
  now = new Date(),
): ArticleQuery {
  const global = readFilters(params, "/explore");
  const grain = params.get("grain") || "latest_article";
  if (!["latest_article", "revision", "receipt"].includes(grain))
    throw new Error("Choose a supported article grain.");
  const basis =
    params.get("time_basis") || (grain === "receipt" ? "received" : "scraped");
  if (!["scraped", "published", "received"].includes(basis))
    throw new Error(
      "Article time basis must be scraped, published, or received.",
    );
  const sort = params.get("sort") || "-scraped_at";
  if (
    !/^-?(scraped_at|published_at|received_at|title|source|sentiment_score|category_score)$/.test(
      sort,
    )
  )
    throw new Error("Choose a supported sort field.");
  const limit = Number(params.get("limit") || 50);
  if (!Number.isInteger(limit) || limit < 1 || limit > 200)
    throw new Error("Page size must be between 1 and 200.");
  const query: ArticleQuery = {
    ...resolveWindow(global.range, global.from, global.to, now),
    grain: grain as ArticleQuery["grain"],
    time_basis: basis as ArticleQuery["time_basis"],
    sort,
    limit,
  };
  for (const key of lists) {
    const values =
      key === "sources" && params.has("source")
        ? params.getAll("source")
        : [...params.getAll(key + "[]"), ...params.getAll(key)];
    if (values.length > 100 || values.some((v) => !v.trim() || v.length > 128))
      throw new Error(
        "Filter lists allow up to 100 values of 1–128 characters.",
      );
    if (values.length) query[key] = [...new Set(values)];
  }
  for (const key of scores)
    if (params.has(key)) {
      const n = Number(params.get(key));
      if (params.get(key) === "" || !Number.isFinite(n) || n < 0 || n > 1)
        throw new Error("Scores must be between 0 and 1.");
      query[key] = n;
    }
  for (const prefix of ["sentiment", "category"] as const)
    if (
      (query[`${prefix}_score_min`] ?? 0) > (query[`${prefix}_score_max`] ?? 1)
    )
      throw new Error("Minimum score must not exceed maximum.");
  if (params.has("has_error")) {
    if (!["true", "false"].includes(params.get("has_error")!))
      throw new Error("Choose a valid error filter.");
    query.has_error = params.get("has_error") === "true";
  }
  const q = params.get("q")?.trim();
  if (q && q.length > 256)
    throw new Error("Search allows up to 256 characters.");
  if (q) query.q = q;
  if (params.has("cohort")) {
    if (params.getAll("cohort").length !== 1)
      throw new Error("Repeated cohort field.");
    query.cohort = parseCohort(params.get("cohort")!);
  }
  if (params.get("cursor")) query.cursor = params.get("cursor");
  return query;
}
export function patchFilters(
  params: URLSearchParams,
  patch: Record<string, string | string[] | null>,
  keepCursor = false,
) {
  const next = new URLSearchParams(params);
  if (!keepCursor) next.delete("cursor");
  for (const [key, value] of Object.entries(patch)) {
    next.delete(key);
    next.delete(key + "[]");
    if (key === "sources") next.delete("source");
    if (Array.isArray(value)) {
      for (const item of value) next.append(key + "[]", item);
    } else if (value !== null && value !== "") next.set(key, value);
  }
  return next;
}

// Cursor history belongs to the normalized server query, excluding its page cursor.
export function cohortIdentity(filters: ArticleQuery) {
  const cohort: Record<string, unknown> = {};
  for (const key of Object.keys(filters).sort()) {
    if (key === "cursor") continue;
    const value = filters[key as keyof ArticleQuery];
    if (value !== undefined && value !== null)
      cohort[key] = Array.isArray(value) ? [...value].sort() : value;
  }
  return JSON.stringify(cohort);
}

// Exact chart cohorts use the same small typed vocabulary as the API.
export function parseCohort(
  value: string,
): NonNullable<ArticleQuery["cohort"]> {
  const fail = (): never => {
    throw new Error("Choose a valid bounded analytical cohort.");
  };
  if (new TextEncoder().encode(value).length > 4096) fail();
  let data: unknown;
  try {
    data = JSON.parse(value);
  } catch {
    return fail();
  }
  if (!Array.isArray(data) || data.length > 8) return fail();
  const string = (v: unknown): v is string =>
    typeof v === "string" && v.length > 0 && [...v].length <= 128;
  for (const p of data) {
    if (!p || typeof p !== "object" || Array.isArray(p)) fail();
    let keys: string[];
    if (p.kind === "labels") {
      keys = ["kind", "field", "operator", "values", "include_null"];
      if (
        !["source", "category_label", "sentiment_label"].includes(p.field) ||
        (p.operator !== undefined && !["in", "not_in"].includes(p.operator)) ||
        (p.include_null !== undefined && typeof p.include_null !== "boolean") ||
        (p.values !== undefined &&
          (!Array.isArray(p.values) ||
            p.values.length > 50 ||
            !p.values.every(string)))
      )
        fail();
    } else if (p.kind === "confidence") {
      keys = ["kind", "field", "lower", "upper", "upper_inclusive", "missing"];
      if (
        !["sentiment_score", "category_score"].includes(p.field) ||
        (p.upper_inclusive !== undefined &&
          typeof p.upper_inclusive !== "boolean") ||
        (p.missing !== undefined && typeof p.missing !== "boolean")
      )
        fail();
      if (p.missing) {
        if (p.lower != null || p.upper != null || p.upper_inclusive) fail();
      } else if (
        typeof p.lower !== "number" ||
        typeof p.upper !== "number" ||
        !Number.isFinite(p.lower) ||
        !Number.isFinite(p.upper) ||
        p.lower < 0 ||
        p.upper > 1 ||
        p.lower >= p.upper ||
        (p.upper_inclusive && p.upper !== 1)
      )
        fail();
    } else if (p.kind === "quality_rule") {
      keys = ["kind", "rule", "version"];
      if (
        p.version !== 1 ||
        ![
          "missing_publication",
          "invalid_timestamp",
          "invalid_confidence",
          "partial_enrichment",
          "cross_url_fingerprint",
          "same_url_revisions",
          "repeated_receipt",
          "quarantined_receipt",
        ].includes(p.rule)
      )
        fail();
    } else if (p.kind === "model_version") {
      keys = ["kind", "model_kind", "version"];
      if (
        !["sentiment", "topic"].includes(p.model_kind) ||
        !(p.version === null || string(p.version))
      )
        fail();
    } else return fail();
    if (Object.keys(p).some((k) => !keys.includes(k))) fail();
  }
  return data as NonNullable<ArticleQuery["cohort"]>;
}
