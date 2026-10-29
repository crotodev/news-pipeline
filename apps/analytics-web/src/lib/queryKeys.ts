import type { ArticleQuery, OperationsQuery } from "./api";
export const queryKeys = {
  identity: ["identity"] as const,
  operations: (kind: string, filters: OperationsQuery) =>
    ["operations", kind, filters] as const,
  batch: (generation: string, batch: number) =>
    ["operations-batch", generation, batch] as const,
  run: (id: string) => ["operations-run", id] as const,
  capabilities: ["capabilities"] as const,
  articles: (filters: ArticleQuery) => ["articles", filters] as const,
  article: (id: string) => ["article", id] as const,
  history: (id: string, kind: "lineage" | "revisions", filters: ArticleQuery) =>
    ["article-history", id, kind, filters] as const,
};
