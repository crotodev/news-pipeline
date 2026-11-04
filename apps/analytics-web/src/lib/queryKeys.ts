import type { ArticleQuery, OperationsQuery, AnalyticsQuery } from "./api";
export const queryKeys = {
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
