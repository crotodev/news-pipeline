import { lazy, Suspense, type ComponentProps } from "react";
import { ChartTable } from "./ChartTable";
export { exportContext } from "./ChartContext";
const Renderer = lazy(() =>
  import("./ChartRenderer").then((module) => ({ default: module.Chart })),
);
type Props = ComponentProps<typeof import("./ChartRenderer").Chart>;
export function Chart(props: Props) {
  return (
    <Suspense
      fallback={
        <>
          <p role="status">Loading chart…</p>
          <ChartTable
            title={props.title}
            periods={props.data.periods}
            onSelect={props.onSelect}
          />
        </>
      }
    >
      <Renderer {...props} />
    </Suspense>
  );
}
