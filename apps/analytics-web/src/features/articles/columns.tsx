import type { ColumnDef } from "@tanstack/react-table";
import type { ArticleList } from "../../lib/api";
import { formatInstant } from "../../lib/filters";
export type ArticleRow = ArticleList["items"][number];
export const columnLabels: Record<string, string> = {
  title: "Title",
  source: "Source",
  scraped_at: "Scraped",
  published_at: "Published",
  received_at: "Received",
  sentiment_score: "Sentiment",
  category_score: "Category",
  id: "Row ID",
};
export function defaultColumnPreferences(): import("../workspace/workspaceApi").ColumnPreference[] {
  return Object.keys(columnLabels).map((id) => ({
    id: id as import("../workspace/workspaceApi").ColumnPreference["id"],
    visible: !["published_at", "received_at", "id"].includes(id),
    width: id === "title" ? 360 : 170,
  }));
}
export function articleColumns(
  zone: string,
  open: (row: ArticleRow, element: HTMLElement) => void,
): ColumnDef<ArticleRow>[] {
  return Object.entries(columnLabels).map(([id, label]) => ({
    id,
    accessorKey: id,
    enableSorting: id !== "id",
    header: label,
    size: id === "title" ? 360 : 170,
    minSize: 110,
    maxSize: 650,
    cell: ({ row, getValue }) =>
      id === "title" ? (
        <button
          className="article-title"
          onClick={(e) => open(row.original, e.currentTarget)}
        >
          {row.original.title || "Untitled receipt"}
        </button>
      ) : id.endsWith("_at") ? (
        getValue() ? (
          formatInstant(String(getValue()), zone)
        ) : (
          "Unknown"
        )
      ) : id === "sentiment_score" ? (
        `${row.original.sentiment_label || "Unknown"}${getValue() === null ? "" : ` · ${Number(getValue()).toFixed(2)}`}`
      ) : id === "category_score" ? (
        `${row.original.category_label || "Unknown"}${getValue() === null ? "" : ` · ${Number(getValue()).toFixed(2)}`}`
      ) : (
        String(getValue() ?? "Unknown")
      ),
  }));
}
