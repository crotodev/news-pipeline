import type { ArticleQuery, OperationsQuery, AnalyticsQuery } from "./api";
export const queryKeys = {
  savedViews: (cursor: string | null = null) =>
    ["workspace-views", cursor] as const,
  savedView: (id: string) => ["workspace-view", id] as const,
  annotations: (target: unknown, cursor: string | null = null) =>
    ["workspace-annotations", target, cursor] as const,
  models: ["models"] as const,
  model: (id: string) => ["model", id] as const,
  trainingRuns: ["training-runs"] as const,
  modelDrift: (id: string, filters: ArticleQuery) =>
    ["model-drift", id, filters] as const,
  modelEvaluation: (id: string, selection: unknown) =>
    ["model-evaluation", id, selection] as const,
  analyticsCatalog: ["analytics-catalog"] as const,
  analytics: (spec: AnalyticsQuery) => ["analytics", spec] as const,
  quality: (filters: ArticleQuery) => ["quality", filters] as const,
  quarantine: (id: string) => ["quarantine", id] as const,
  reviews: (id: string) => ["reviews", id] as const,
  identity: ["identity"] as const,
  operations: (kind: string, filters: OperationsQuery) =>
    ["operations", kind, filters] as const,
  batch: (id: string) => ["operations-batch", id] as const,
  run: (id: string) => ["operations-run", id] as const,
  capabilities: ["capabilities"] as const,
  articles: (filters: ArticleQuery) => ["articles", filters] as const,
  article: (id: string) => ["article", id] as const,
  history: (id: string, kind: "lineage" | "revisions", filters: ArticleQuery) =>
    ["article-history", id, kind, filters] as const,
};
