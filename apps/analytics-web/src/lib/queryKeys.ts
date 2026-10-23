import type { ArticleQuery } from "./api";
export const queryKeys = {
  identity: ["identity"] as const,
  capabilities: ["capabilities"] as const,
  articles: (filters: ArticleQuery) => ["articles", filters] as const,
  article: (id: string) => ["article", id] as const,
  history: (id: string, kind: "lineage" | "revisions", filters: ArticleQuery) =>
    ["article-history", id, kind, filters] as const,
};
