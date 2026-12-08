import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
export default function teardown() {
  const project = process.env.ANALYTICS_INSIGHTS_PROJECT;
  if (!project || !/^analytics-test-insights-[a-f0-9]{32}$/.test(project)) {
    throw new Error("Missing invocation-specific Insights project");
  }
  const root = fileURLToPath(new URL("../../../../", import.meta.url));
  const result = spawnSync(
    "docker",
    [
      "compose",
      "-p",
      project,
      "-f",
      "compose.analytics-test.yml",
      "-f",
      "compose.analytics-insights-test.yml",
      "down",
      "--volumes",
      // Include this invocation's API container started by Compose run.
      "--remove-orphans",
    ],
    { cwd: root, stdio: "inherit", windowsHide: true },
  );
  if (result.status !== 0) throw new Error("Insights isolated cleanup failed");
}
