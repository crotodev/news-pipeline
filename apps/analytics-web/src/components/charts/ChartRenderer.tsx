import { useEffect, useId, useRef, useState } from "react";
import {
  init,
  use,
  type EChartsType,
  type EChartsCoreOption,
} from "echarts/core";
import { BarChart, LineChart, HeatmapChart } from "echarts/charts";
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  AriaComponent,
  VisualMapComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { AnalyticsPoint, AnalyticsResponse } from "../../lib/api";
import { ChartTable, pointIdentity, pointLabels } from "./ChartTable";
use([
  BarChart,
  LineChart,
  HeatmapChart,
  VisualMapComponent,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  AriaComponent,
  CanvasRenderer,
]);
import { exportContext } from "./ChartContext";

function wrap(context: CanvasRenderingContext2D, text: string, width: number) {
  const result: string[] = [];
  let line = "";
  for (const character of text) {
    if (context.measureText(line + character).width > width) {
      result.push(line);
      line = "";
    }
    line += character;
  }
  result.push(line);
  return result;
}
export function Chart({
  title,
  definition,
  data,
  onSelect,
  presentation,
  showTable = true,
}: {
  title: string;
  definition: string;
  data: AnalyticsResponse;
  onSelect: (point: AnalyticsPoint) => void;
  presentation?: "bar" | "line" | "stacked_bar" | "time_heatmap";
  showTable?: boolean;
}) {
  const host = useRef<HTMLDivElement>(null),
    chart = useRef<EChartsType | null>(null),
    id = useId();
  const [exportError, setExportError] = useState("");
  useEffect(() => {
    const element = host.current!;
    const instance = init(element, undefined, { renderer: "canvas" });
    chart.current = instance;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)"),
      scheme = window.matchMedia("(prefers-color-scheme: dark)");
    const draw = () => {
      const styles = getComputedStyle(element),
        ink = styles.getPropertyValue("--ink").trim() || "#272522",
        paper = styles.getPropertyValue("--paper").trim() || "#f7f4ee";
      const ordered = data.periods.flatMap((p) => p.points);
      if (data.spec.dimension === "time")
        ordered.sort(
          (a, b) => Date.parse(a.bucket_start!) - Date.parse(b.bucket_start!),
        );
      const identities = [...new Set(ordered.map(pointIdentity))];
      const labels = pointLabels(ordered);
      const option: EChartsCoreOption = {
        animation: !motion.matches,
        animationDuration: 250,
        backgroundColor: paper,
        textStyle: { fontFamily: "DM Sans", color: ink },
        color: ["#ae6647", "#7c969d"],
        aria: {
          enabled: true,
          description: `${title}. ${definition}. Equivalent selections are available in the data table.`,
        },
        tooltip: { trigger: "axis", renderMode: "richText" },
        legend: { top: 6, textStyle: { color: ink } },
        grid: { left: 48, right: 20, top: 46, bottom: 76, containLabel: true },
        xAxis: {
          type: "category",
          data: identities.map((identity) => labels.get(identity)),
          axisLabel: {
            color: ink,
            width: 110,
            overflow: "truncate",
            rotate: identities.length > 5 ? 30 : 0,
          },
        },
        yAxis: {
          type: "value",
          axisLabel: { color: ink },
          splitLine: { lineStyle: { color: ink, opacity: 0.12 } },
        },
        series: data.periods.map((period) => {
          const points = new Map(
            period.points.map((point) => [pointIdentity(point), point]),
          );
          return {
            name:
              period.period === "current"
                ? "Current period"
                : "Previous period",
            type:
              presentation === "stacked_bar"
                ? "bar"
                : presentation === "time_heatmap"
                  ? "heatmap"
                  : (presentation ??
                    (data.spec.dimension === "time" ? "line" : "bar")),
            stack: presentation === "stacked_bar" ? "periods" : undefined,
            barMaxWidth: 44,
            lineStyle: { type: period.period === "prior" ? "dashed" : "solid" },
            data: identities.map((identity) => {
              const point = points.get(identity);
              return {
                id: identity,
                name: labels.get(identity),
                value: point?.value ?? null,
                point,
              };
            }),
          };
        }),
      };
      if (presentation === "time_heatmap") {
        const current = data.periods.find((p) => p.period === "current");
        const points = current?.points || [];
        const days = [
          ...new Set(points.map((p) => (p.bucket_start || "").slice(0, 10))),
        ];
        const slots =
          data.spec.bucket === "hour"
            ? Array.from(
                { length: 24 },
                (_, i) => String(i).padStart(2, "0") + ":00 UTC",
              )
            : ["Day (UTC)"];
        option.xAxis = {
          type: "category",
          data: days,
          axisLabel: { color: ink },
        };
        option.yAxis = {
          type: "category",
          data: slots,
          axisLabel: { color: ink },
        };
        option.tooltip = { position: "top", renderMode: "richText" };
        option.visualMap = {
          min: 0,
          max: Math.max(1, ...points.map((p) => p.value ?? 0)),
          calculable: true,
          orient: "horizontal",
          bottom: 0,
          textStyle: { color: ink },
        };
        option.series = [
          {
            name: "Current period",
            type: "heatmap",
            data: points
              .filter((p) => p.value != null)
              .map((point) => ({
                value: [
                  days.indexOf((point.bucket_start || "").slice(0, 10)),
                  data.spec.bucket === "hour"
                    ? new Date(point.bucket_start!).getUTCHours()
                    : 0,
                  point.value,
                ],
                point,
              })),
          },
        ];
      }
      instance.setOption(option, true);
    };
    instance.on("click", (event: unknown) => {
      const point = (event as { data?: { point?: AnalyticsPoint } }).data
        ?.point;
      if (point?.drilldown_supported && point.drilldown) onSelect(point);
    });
    const resize = new ResizeObserver(() => instance.resize());
    resize.observe(element);
    const theme = new MutationObserver(draw);
    theme.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
    motion.addEventListener("change", draw);
    scheme.addEventListener("change", draw);
    draw();
    return () => {
      resize.disconnect();
      theme.disconnect();
      motion.removeEventListener("change", draw);
      scheme.removeEventListener("change", draw);
      instance.dispose();
      chart.current = null;
    };
  }, [data, title, definition, onSelect, presentation]);
  async function download() {
    try {
      setExportError("");
      await document.fonts.ready;
      const source = chart.current!.getDataURL({ type: "png", pixelRatio: 2 });
      const picture = new Image();
      picture.src = source;
      await picture.decode();
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1200, picture.width);
      const context = canvas.getContext("2d")!;
      context.font = '24px "DM Sans"';
      const lines = exportContext(title, data).flatMap((line) =>
        wrap(context, line, canvas.width - 80),
      );
      const header = 60 + lines.length * 34;
      const graphHeight = Math.round(
        (picture.height * canvas.width) / picture.width,
      );
      canvas.height = header + graphHeight + 30;
      context.fillStyle = "#f7f4ee";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.fillStyle = "#272522";
      context.font = '24px "DM Sans"';
      lines.forEach((line, index) =>
        context.fillText(line, 40, 42 + index * 34),
      );
      context.drawImage(picture, 0, header, canvas.width, graphHeight);
      const link = document.createElement("a");
      link.download = title.toLowerCase().replace(/[^a-z0-9]+/g, "-") + ".png";
      link.href = canvas.toDataURL("image/png");
      link.click();
    } catch {
      setExportError(
        "Image export failed. Try again after the chart has loaded.",
      );
    }
  }
  return (
    <>
      <p id={id} className="chart-description">
        {definition}{" "}
        {data.periods.some((period) =>
          period.points.some(
            (point) => point.drilldown_supported && point.drilldown,
          ),
        )
          ? "Select a plotted cohort or use its Open articles button below."
          : "Drilldown unavailable; this metric cannot open an exact article cohort."}{" "}
        Unknown values remain gaps.{" "}
        {data.spec.dimension === "time" &&
          (data.time_bucketing?.definition ??
            "Time bucket definition unavailable.")}
      </p>
      <div role="img" aria-label={`${title} chart`} aria-describedby={id}>
        <div ref={host} className="echart" />
      </div>
      <div className="chart-legend" aria-label="Comparison legend">
        <span>● Current period</span>
        {data.periods.some((p) => p.period === "prior") && (
          <span>◌ Previous period · same duration, immediately preceding</span>
        )}
      </div>
      <button className="chart-export" onClick={() => void download()}>
        Export {title} image
      </button>
      {exportError && <p role="alert">{exportError}</p>}
      <details>
        <summary>Full chart query and export metadata</summary>
        <pre>
          {JSON.stringify(
            {
              spec: data.spec,
              coverage: data.coverage,
              models: data.selected_model_versions,
            },
            null,
            2,
          )}
        </pre>
      </details>
      <details className="chart-data" open={showTable}>
        <summary>{title} data & keyboard selections</summary>
        <ChartTable title={title} periods={data.periods} onSelect={onSelect} />
      </details>
    </>
  );
}
