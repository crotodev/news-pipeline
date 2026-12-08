import { useEffect, useMemo, useRef, useState } from "react";
import {
  flexRender,
  getCoreRowModel,
  useReactTable,
  type RowSelectionState,
  type SortingState,
  type ColumnSizingState,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  articleColumns,
  columnLabels,
  defaultColumnPreferences,
  type ArticleRow,
} from "./columns";
import type { ColumnPreference } from "../workspace/workspaceApi";
import { ExportDialog } from "../reports/ExportDialog";
export function ArticleTable({
  rows,
  sort,
  onSort,
  open,
  timezone,
  preferences,
  onPreferencesChange,
  exportFilters,
}: {
  rows: ArticleRow[];
  exportFilters?: import("../../lib/api").ArticleQuery;
  sort: string;
  onSort: (sort: string) => void;
  open: (row: ArticleRow, element: HTMLElement) => void;
  timezone: string;
  preferences?: ColumnPreference[];
  onPreferencesChange?: (columns: ColumnPreference[]) => void;
}) {
  const [localPreferences, setLocalPreferences] = useState(
      defaultColumnPreferences,
    ),
    [selection, setSelection] = useState<RowSelectionState>({}),
    [density, setDensity] = useState("comfortable"),
    [pin, setPin] = useState(true);
  const settings = preferences ?? localPreferences;
  const complete = [
    ...settings,
    ...defaultColumnPreferences().filter(
      (c) => !settings.some((s) => s.id === c.id),
    ),
  ];
  const visibility = Object.fromEntries(complete.map((c) => [c.id, c.visible]));
  const order = complete.map((c) => c.id);
  const sizing: ColumnSizingState = Object.fromEntries(
    complete.map((c) => [c.id, c.width]),
  );
  function changeColumns(next: ColumnPreference[]) {
    if (onPreferencesChange) onPreferencesChange(next);
    else setLocalPreferences(next);
  }
  const scroll = useRef<HTMLDivElement>(null);
  const columns = useMemo(
    () => articleColumns(timezone, open),
    [timezone, open],
  );
  const sorting: SortingState = [
    { id: sort.replace(/^-/, ""), desc: sort.startsWith("-") },
  ];
  const table = useReactTable({
    data: rows,
    columns,
    getCoreRowModel: getCoreRowModel(),
    getRowId: (row) => row.id,
    manualSorting: true,
    manualPagination: true,
    enableColumnResizing: true,
    columnResizeMode: "onChange",
    state: {
      columnVisibility: visibility,
      columnOrder: order,
      columnSizing: sizing,
      rowSelection: selection,
      sorting,
    },
    onColumnVisibilityChange: (updater) => {
      const next =
        typeof updater === "function" ? updater(visibility) : updater;
      changeColumns(
        complete.map((c) => ({
          ...c,
          visible: c.id === "title" || next[c.id] !== false,
        })),
      );
    },
    onColumnSizingChange: (updater) => {
      const next = typeof updater === "function" ? updater(sizing) : updater;
      changeColumns(
        complete.map((c) => ({
          ...c,
          width: Math.min(
            650,
            Math.max(110, Math.round(next[c.id] ?? c.width)),
          ),
        })),
      );
    },
    onRowSelectionChange: setSelection,
  });
  const height = density === "compact" ? 48 : 68;
  const virtual = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scroll.current,
    estimateSize: () => height,
    overscan: 6,
    initialRect: { width: 1000, height: 480 },
  });
  useEffect(() => {
    virtual.measure();
  }, [height, virtual]);
  const virtualRows = virtual.getVirtualItems();
  const total = table
    .getVisibleLeafColumns()
    .reduce((n, c) => n + c.getSize(), 46);
  return (
    <>
      <div className="table-toolbar">
        <span aria-live="polite">
          {Object.keys(selection).filter((id) => selection[id]).length} selected
          on this page
        </span>
        {exportFilters && (
          <ExportDialog
            filters={exportFilters}
            columns={complete.filter((c) => c.visible).map((c) => c.id)}
            rowIds={Object.keys(selection).filter((id) => selection[id])}
            sort={sort}
          />
        )}
        <span className="toolbar-spacer" />
        <label>
          Density
          <select value={density} onChange={(e) => setDensity(e.target.value)}>
            <option value="comfortable">Comfortable</option>
            <option value="compact">Compact</option>
          </select>
        </label>
        <details className="column-controls">
          <summary>Columns</summary>
          <div className="column-menu">
            <label>
              <input
                type="checkbox"
                checked={pin}
                onChange={(e) => setPin(e.target.checked)}
              />
              Pin title
            </label>
            {order.map((id, index) => {
              const col = table.getColumn(id)!;
              return (
                <div key={id}>
                  <label>
                    <input
                      type="checkbox"
                      aria-label={"Show " + columnLabels[id]}
                      checked={col.getIsVisible()}
                      disabled={id === "title"}
                      onChange={col.getToggleVisibilityHandler()}
                    />
                    {columnLabels[id]}
                  </label>
                  <button
                    aria-label={"Move " + columnLabels[id] + " left"}
                    disabled={index === 0}
                    onClick={() => {
                      const copy = [...order];
                      [copy[index - 1], copy[index]] = [
                        copy[index],
                        copy[index - 1],
                      ];
                      changeColumns(
                        copy.map((id) => complete.find((c) => c.id === id)!),
                      );
                    }}
                  >
                    ←
                  </button>
                  <label className="width-control">
                    Width
                    <input
                      aria-label={columnLabels[id] + " width"}
                      type="number"
                      min={110}
                      max={650}
                      value={col.getSize()}
                      onChange={(e) => {
                        const width = Number(e.target.value);
                        if (width >= 110 && width <= 650)
                          table.setColumnSizing((old) => ({
                            ...old,
                            [id]: width,
                          }));
                      }}
                    />
                  </label>
                </div>
              );
            })}
          </div>
        </details>
      </div>
      <div
        className="article-grid-scroll"
        ref={scroll}
        style={{ maxHeight: 520 }}
      >
        <table
          className={"article-table " + density}
          style={{ width: total }}
          aria-label="Articles"
          aria-rowcount={rows.length + 1}
        >
          <thead>
            <tr>
              <th
                className={pin ? "pinned-selection" : ""}
                style={{ width: 46 }}
              >
                <input
                  aria-label="Select this page"
                  type="checkbox"
                  checked={table.getIsAllRowsSelected()}
                  onChange={table.getToggleAllRowsSelectedHandler()}
                />
              </th>
              {table.getVisibleLeafColumns().map((col) => (
                <th
                  key={col.id}
                  className={pin && col.id === "title" ? "pinned-title" : ""}
                  style={{ width: col.getSize() }}
                  aria-sort={
                    col.getCanSort()
                      ? sorting[0].id === col.id
                        ? sorting[0].desc
                          ? "descending"
                          : "ascending"
                        : "none"
                      : undefined
                  }
                >
                  {col.getCanSort() ? (
                    <button
                      aria-label={"Sort " + columnLabels[col.id]}
                      onClick={() =>
                        onSort(sort === col.id ? "-" + col.id : col.id)
                      }
                    >
                      {columnLabels[col.id]}{" "}
                      <span aria-hidden="true">
                        {sorting[0].id === col.id
                          ? sorting[0].desc
                            ? "↓"
                            : "↑"
                          : "↕"}
                      </span>
                    </button>
                  ) : (
                    columnLabels[col.id]
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {virtualRows.length > 0 && virtualRows[0].start > 0 && (
              <tr aria-hidden="true">
                <td
                  colSpan={table.getVisibleLeafColumns().length + 1}
                  style={{ height: virtualRows[0].start, padding: 0 }}
                />
              </tr>
            )}
            {virtualRows.map((v) => {
              const row = table.getRowModel().rows[v.index];
              return (
                <tr
                  key={row.id}
                  aria-rowindex={v.index + 2}
                  style={{ height }}
                  data-selected={row.getIsSelected()}
                >
                  <td className={pin ? "pinned-selection" : ""}>
                    <input
                      type="checkbox"
                      aria-label={
                        "Select " + (row.original.title || "Untitled receipt")
                      }
                      checked={row.getIsSelected()}
                      onChange={row.getToggleSelectedHandler()}
                    />
                  </td>
                  {row.getVisibleCells().map((cell) => (
                    <td
                      key={cell.id}
                      className={
                        pin && cell.column.id === "title" ? "pinned-title" : ""
                      }
                      style={{ width: cell.column.getSize() }}
                    >
                      {flexRender(
                        cell.column.columnDef.cell,
                        cell.getContext(),
                      )}
                    </td>
                  ))}
                </tr>
              );
            })}
            {virtualRows.length > 0 &&
              virtual.getTotalSize() - virtualRows[virtualRows.length - 1].end >
                0 && (
                <tr aria-hidden="true">
                  <td
                    colSpan={table.getVisibleLeafColumns().length + 1}
                    style={{
                      height:
                        virtual.getTotalSize() -
                        virtualRows[virtualRows.length - 1].end,
                      padding: 0,
                    }}
                  />
                </tr>
              )}
          </tbody>
        </table>
      </div>
      <p className="selection-note">
        Selection covers this loaded page only. Selecting all matches and frozen
        exports are unavailable.
      </p>
    </>
  );
}
